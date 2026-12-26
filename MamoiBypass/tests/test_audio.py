"""Pruebas de extremo a extremo con el cliente de Flask y el motor FFmpeg real."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from werkzeug.formparser import parse_form_data
from werkzeug.test import EnvironBuilder
from mutagen.oggvorbis import OggVorbis
import wave

import numpy as np
from app import app
import engine


def sample(seconds=4.6, hz=440, amplitude=.32):
    sr = 48000
    t = np.arange(round(seconds * sr)) / sr
    v = (np.sin(2 * np.pi * hz * t) * amplitude * 32767).astype("<i2")
    buf = BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((2, 2, sr, len(v), "NONE", "NONE"))
        wav.writeframes(np.repeat(v, 2).tobytes())
    return buf.getvalue()


def pcm(data):
    with wave.open(BytesIO(data), "rb") as stream:
        assert stream.getparams()[:3] == (2, 3, 48000)
        b = np.frombuffer(stream.readframes(stream.getnframes()), dtype="u1").reshape(-1, 3)
        return (b[:,2].view("i1").astype(float)*65536 + b[:,1]*256.0 + b[:,0])[::2] / (2**23)


class Tests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.c = app.test_client()
        self.page = self.c.get("/").text
        with self.c.session_transaction() as s:
            self.auth = {"X-Nox-CSRF": s["csrf"]}

    def post(self, data, name="x.wav", **fields):
        r = self.c.post("/api/convert", headers=self.auth,
                           data=dict(audio=(BytesIO(data),name),**fields))

        r.request.environ["wsgi.input"].close()
        if r.status_code == 200:
            env = EnvironBuilder(method="POST", data=r.data, content_type=r.content_type).get_environ()
            files = parse_form_data(env)[2]
            self.assertEqual(set(files), {"wav","ogg"})
            for ext in files:
                self.assertEqual(files[ext].filename, r.headers["X-Audio-Stem"]+"."+ext)
            r.wav = files["wav"].read()
            r.ogg = files["ogg"].read()
            self.assertEqual(files["wav"].mimetype, "audio/wav")
            self.assertEqual(files["ogg"].mimetype, "audio/ogg")
            self.assertEqual(r.ogg[:4],b"OggS")
            for f in files.values():
                f.close()
        return r

    def test_ogg_vorbis(self):
        r=self.post(sample())
        self.assertEqual(r.status_code,200)
        track=OggVorbis(BytesIO(r.ogg))
        self.assertAlmostEqual(track.info.length,2,delta=.002)
        self.assertEqual(track.info.sample_rate,48000)
        self.assertEqual(track.info.channels,2)
        self.assertEqual(track.info.bitrate,256000)

    def test_upload_only(self):
        self.assertIn("Personalizado",self.page)
        self.assertNotIn('type="range"',self.page)
        self.assertNotIn('type="password"',self.page)
        self.assertIn('type="file"',self.page)
        self.assertEqual(self.c.get("/health").status_code,200)

    def test_tempo_and_pitch(self):
        r = self.post(sample())
        self.assertEqual(r.status_code,200,r.get_json(silent=True))
        self.assertEqual(r.mimetype,"multipart/form-data")
        self.assertEqual(r.headers["X-Tempo"],"2.3")
        self.assertEqual(r.headers["X-Gain"],"-5")
        self.assertEqual(r.headers["X-Limiter"],"on")
        x = pcm(r.wav)
        self.assertEqual(len(x),96000)
        y = x[12000:-12000]
        hz = np.argmax(np.abs(np.fft.rfft(y * np.hanning(len(y))))) * 48000/len(y)
        print(f"4.60 s -> {len(x)/48000:.3f} s. Frecuencia medida {hz:.2f} Hz")
        self.assertAlmostEqual(hz,1012,delta=2)
        self.assertEqual(r.headers["X-Pitch"], "+14.42")
        gain_db=20*np.log10(np.sqrt(2*np.mean(y*y))/.32)
        self.assertAlmostEqual(gain_db,-5,delta=.08)
        self.assertGreater(np.max(np.abs(x)),.05)

    def test_random_filename_only(self):
        audio = sample(1.15)
        a,b = self.post(audio),self.post(audio)
        for r in [a,b]:
            self.assertEqual(r.status_code,200)
            self.assertRegex(r.headers["X-Audio-Stem"],r"^bypass_[0-9]{10,}_[a-z0-9]{6}$")
            self.assertEqual(len(pcm(r.wav)),24000)
        self.assertNotEqual(a.headers["X-Audio-Stem"],b.headers["X-Audio-Stem"])
        np.testing.assert_allclose(pcm(a.wav),pcm(b.wav),atol=.00001,rtol=0)

    def test_modes(self):
        original=sample()
        normal=self.post(original,mode="normal")
        self.assertEqual(len(pcm(normal.wav)),220800)
        fast=self.post(original,mode="fast")
        for ext,content in [("ogg",fast.ogg),("wav",fast.wav)]:
            result=self.post(content,"track."+ext,mode="restore")
            x=pcm(result.wav)
            self.assertAlmostEqual(len(x)/48000,4.6,delta=.001)
            hz=np.argmax(abs(np.fft.rfft(x*np.hanning(len(x)))))*48000/len(x)
            print(ext,hz,len(x)/48000)
            self.assertAlmostEqual(hz,440,delta=1)

    def test_ogg_same_effect(self):
        r=self.post(sample())
        with TemporaryDirectory() as tmp:
            ogg=Path(tmp)/"result.ogg"
            ogg.write_bytes(r.ogg)
            raw=Path(tmp)/"decoded.f32"
            engine.run_ffmpeg("-i",str(ogg),"-f","f32le","-ac","1","-ar","48000",str(raw))
            signal = np.fromfile(raw,dtype="<f4")
            self.assertAlmostEqual(len(signal)/48000,2,delta=.008)
            y=signal[12000:-12000]
            hz=np.argmax(np.abs(np.fft.rfft(y*np.hanning(len(y))))) * 48000 / len(y)
            self.assertAlmostEqual(hz,1012,delta=2)
            print(f"Tono del OGG tras decodificarlo: {hz:.2f} Hz")

    def test_mp3_and_credits(self):
        with TemporaryDirectory() as tmp:
            wav=Path(tmp)/"audio.wav"
            wav.write_bytes(sample())
            mp3=Path(tmp)/"audio.mp3"
            engine.run_ffmpeg("-i",str(wav),"-metadata","artist=Mamoi Bypass",
                              "-metadata","title=Pulso de prueba","-c:a","libmp3lame",str(mp3))
            r=self.post(mp3.read_bytes(),"t.MP3")
            self.assertEqual(r.status_code,200)
            self.assertIn(b"Mamoi Bypass",r.wav)
            self.assertEqual(OggVorbis(BytesIO(r.ogg))["artist"][0],"Mamoi Bypass")
            self.assertIn(b"Pulso de prueba",r.wav)
            self.assertAlmostEqual(len(pcm(r.wav))/48000,2,delta=.004)

    def test_invalid_and_manual_parameters(self):
        self.assertEqual(self.post(b"bad").status_code,422)
        self.assertEqual(self.post(b"RIFF....WAVEinvalid").status_code,422)
        self.assertEqual(self.post(b"no audio","bad.png").status_code,422)
        self.assertEqual(self.post(sample(1),speed="80").status_code,422)
        self.assertEqual(self.post(sample(1),"wrong.mp3").status_code,200)
        self.assertEqual(self.c.post("/api/convert").status_code,403)

    def test_formats_and_modes(self):
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/"source.wav"
            src.write_bytes(sample(1))
            for i,(suffix,codec) in enumerate([("m4a","aac"),("aac","aac"),("flac","flac"),("aiff","pcm_s16be"),("opus","libopus"),("webm","libopus"),("wma","wmav2"),("au","pcm_s16be"),("caf","pcm_s16le"),("mp4","aac")]):
                with self.subTest(suffix=suffix):
                    f=Path(tmp)/("test."+suffix)
                    engine.run_ffmpeg("-i",str(src),"-c:a",codec,str(f))
                    r=self.post(f.read_bytes(),f.name,mode=["fast","normal","restore"][i%3])
                    self.assertEqual(r.status_code,200,r.get_json(silent=True))
                    self.assertTrue(r.wav.startswith(b"RIFF"))
                    self.assertTrue(r.ogg.startswith(b"OggS"))
        self.assertEqual(self.post(b"#EXTM3U\nfile:///not-a-track.wav","bad.m3u").status_code,422)

    def test_custom(self):
        for speed,pitch,expected in [(2,0,440),(1,12,880)]:
            r=self.post(sample(),mode="custom",speed=str(speed),pitch=str(pitch),quality="192")
            self.assertEqual(r.status_code,200,r.get_json(silent=True))
            x=pcm(r.wav)
            self.assertAlmostEqual(len(x)/48000,4.6/speed,delta=.001)
            hz=np.argmax(abs(np.fft.rfft(x*np.hanning(len(x)))))*48000/len(x)
            self.assertAlmostEqual(hz,expected,delta=3)
        self.assertEqual(self.post(sample(1),mode="custom",pitch="nan").status_code,422)

    def test_silent_audio(self):
        r=self.post(sample(1.15,amplitude=0))
        self.assertEqual(r.status_code,200)
        self.assertEqual(np.abs(pcm(r.wav)).max(),0)

    def test_short_audio(self):
        r=self.post(sample(.15))
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(pcm(r.wav)),round(7200/2.3))
        self.assertGreater(np.max(np.abs(pcm(r.wav))),.01)


if __name__=="__main__":
    unittest.main()
