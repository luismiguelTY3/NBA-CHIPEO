"""Conversión local a 48 kHz estéreo. Todos los tiempos se calculan en muestras."""
import base64
import math
import wave
import os
from pathlib import Path
import shutil
import subprocess
import sys
from functools import lru_cache

import numpy as np
import imageio_ffmpeg
from mutagen import File as read_tags

RATE = 48000
LIMIT_SEC = 480
LIMIT_MB = 50
TEMPO = 2.3
PLAY_RATE = round(RATE * TEMPO)
PITCH_ST = round(12 * math.log2(PLAY_RATE / RATE), 2)
GAIN_DB = -5


class InvalidAudio(ValueError):
    pass


class MotorError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def motor():
    if sys.version_info < (3, 12):
        raise MotorError("Mamoi Bypass necesita Python 3.12 o posterior.")
    candidates = [os.environ.get("NOX_FFMPEG")]
    if not candidates[0]:
        candidates = [shutil.which("ffmpeg")]
        try:
            candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
        except RuntimeError:
            pass
    for program in filter(None, candidates):
        try:
            def supports(mode, names):
                out = subprocess.check_output(
                    [program, "-hide_banner", mode], stderr=subprocess.STDOUT,
                    timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                return all(word in out for word in names)
            if supports("-filters", [b"asetrate", b"aresample", b"alimiter"]) and supports("-encoders", [b"pcm_s24le", b"libvorbis"]):
                return program
        except (OSError, subprocess.SubprocessError):
            continue
    raise MotorError("Instala FFmpeg con asetrate, aresample, alimiter y libvorbis. Revisa la guía.")


def run_ffmpeg(*args, decoding=False):
    try:
        result = subprocess.run(
            [motor(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-filter_threads", "2", "-threads", "2", "-protocol_whitelist", "file", *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    except subprocess.TimeoutExpired:
        raise MotorError("Se agotó el tiempo de procesamiento. Prueba una pista más corta.") from None
    except OSError:
        raise MotorError("No se pudo iniciar FFmpeg.") from None
    if result.returncode:
        if decoding:
            raise InvalidAudio("No se pudo leer el audio. Comprueba que tenga una pista de audio compatible, sin cifrado ni daños.")
        raise MotorError("Falló la conversión. Revisa el espacio disponible y los códecs de FFmpeg.")


def decode(upload, folder):
    # El nombre enviado nunca se usa como ruta ni fuerza el decodificador.
    src = folder / "input.bin"
    upload.save(src)
    if not 0 < src.stat().st_size <= LIMIT_MB * 1024**2:
        raise InvalidAudio("Elige un archivo con audio de hasta 50 MiB.")
    # Contenedores autocontenidos. No admitir listas de reproducción o referencias externas.
    formats = ("wav,w64,mp3,ogg,flac,aac,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,"
               "aiff,asf,amr,amrnb,amrwb,ac3,eac3,dts,dtshd,truehd,mlp,ape,wv,tta,"
               "mpc,mpc8,caf,au,loas,dsf,iff,voc,sox,rm,ra,oma,avi,mpeg,mpegts,"
               "flv,adts,ac4,acm,adx,aea,alaw,aptx,aptx_hd,ast,binka,bink,bonk,"
               "brstm,bcstm,bfstm,dss,ea,evc,fsb,g722,g723_1,g726,gsm,ircam,laf,"
               "mka,mmf,mpc7,musx,nistsphere,ofr,opus,paf,pvf,qcp,rso,sbc,shn,"
               "smacker,snd,spdif,tak,vag,vivo,vqf,wsaud,xa,xwma,xvag,xma")
    raw = folder / "samples.f32"
    run_ffmpeg("-format_whitelist", formats, "-i", str(src), "-map", "0:a:0", "-vn", "-sn", "-dn",
               "-t", str(LIMIT_SEC + 1), "-ac", "2", "-ar", str(RATE), "-f", "f32le", str(raw),
               decoding=True)
    n = raw.stat().st_size // 8
    if n > LIMIT_SEC * RATE:
        raise InvalidAudio("La duración máxima es de 8 minutos.")
    if n < RATE // 10:
        raise InvalidAudio("La pista debe durar al menos 0,1 segundos.")
    return raw, n, credits(src)


def credits(src):
    """Conserva únicamente créditos existentes, sin inventar etiquetas."""
    try:
        song = read_tags(src, easy=True)
        tags = song.tags if song else None
        result = {}
        for label, frame in (("artist", "TPE1"), ("album", "TALB"), ("title", "TIT2")):
            value = (tags.get(label) or tags.get(frame)) if tags else None
            if value:
                text = str(value[0]).replace("\0", "").strip()[:180]
                if text:
                    result[label] = text
        return result
    except Exception:
        return {}


def waveform(output):
    """Calcula una miniatura del WAV real en bloques de memoria acotada."""
    with wave.open(str(output), "rb") as wav:
        frames = wav.getnframes()
        if not frames or wav.getsampwidth() != 3 or wav.getnchannels() != 2:
            raise MotorError("El resultado no contiene PCM estéreo de 24 bits.")
        peaks = []
        for i in range(160):
            stop = (i + 1) * frames // 160
            data = np.frombuffer(wav.readframes(stop - wav.tell()), dtype=np.uint8).reshape(-1, 3)
            # Para la vista de 8 bits basta con los dos bytes más significativos.
            sample = data[:, 2].view(np.int8).astype(np.int32) * 256 + data[:, 1]
            peaks.append(int(np.abs(sample).max(initial=0)))
        normal = max(max(peaks), 1)
        envelope = bytes(round(255 * (p / normal) ** .72) for p in peaks)
        return frames, base64.b64encode(envelope).decode("ascii")


def custom_options(form):
    specs = {"speed":(.4,3,1),"pitch":(-24,24,0),"gain":(-30,12,0),
             "bass":(-12,12,0),"mid":(-12,12,0),"treble":(-12,12,0),
             "ceiling":(-12,0,-1),"limit":(0,1,1),"link":(0,1,0),"quality":(96,320,256)}
    opt={}
    if set(form)-set(specs)-{"mode"}:
        raise InvalidAudio("Parámetro desconocido.")
    for k,(lo,hi,default) in specs.items():
        try:
            v=float(form.get(k,default))
        except (ValueError,TypeError):
            raise InvalidAudio("Ajuste inválido.") from None
        if not lo<=v<=hi or len(form.getlist(k))>1 or (k in ("link","limit") and v not in (0,1)):
            raise InvalidAudio("Ajuste fuera de rango.")
        opt[k]=v
    if opt["quality"] not in (96,128,160,192,224,256,320):
        raise InvalidAudio("Calidad OGG inválida.")
    if opt["link"]:
        opt["pitch"]=12*math.log2(opt["speed"])
    return opt


def render(raw, count, tags, mode="fast", opt=None):
    """Aplica el modo elegido al cargar la pista."""
    with raw.open("rb") as stream:
        while buf := stream.read(1024 * 1024):
            samples = np.frombuffer(buf, dtype="<f4")
            if not np.isfinite(samples).all() or np.abs(samples).max() > 32:
                raise InvalidAudio("La pista contiene muestras fuera de rango.")
    total = round(count / TEMPO) if mode=="fast" else round(count*TEMPO) if mode=="restore" else count
    output = raw.parent / "audio.wav"
    effects = [
        # Al acelerar la reproducción también sube el tono, como en la muestra.
        f"asetrate={PLAY_RATE}",
        f"aresample={RATE}:filter_size=64:cutoff=0.96",
        f"volume={GAIN_DB}dB",
        "alimiter=limit=0.891251:attack=5:release=70:level=0:latency=1",
        f"apad=whole_len={total}", f"atrim=end_sample={total}",
    ]
    if mode == "restore":
        # 20000 / 46000 es exactamente 1 / 2.3.
        effects = ["aresample=46000:filter_size=64", "asetrate=20000",
                   "aresample=48000:filter_size=64", *effects[-2:]]
    elif mode == "normal":
        effects = ["anull"]
    if mode=="custom":
        speed=opt["speed"]
        total=round(count/speed)
        effects=[]
        if opt["link"] and speed!=1:
            if abs(speed-1/2.3)<1e-7:
                effects.extend(["aresample=46000:filter_size=64","asetrate=20000"])
            else:
                effects.append(f"asetrate={round(RATE*speed)}")
            effects.append("aresample=48000:filter_size=64")
        elif speed!=1 or opt["pitch"]:
            ratio=2**(opt["pitch"]/12)
            effects.append(f"rubberband=tempo={speed}:pitch={ratio}:channels=together")
        for k,freq in (("bass",90),("mid",1000),("treble",8500)):
            if opt[k]:
                effects.append(f"equalizer=f={freq}:t=q:w=0.8:g={opt[k]}")
        effects.append(f"volume={opt['gain']}dB")
        if opt["limit"]:
            threshold=10**(opt["ceiling"]/20)
            effects.append(f"alimiter=limit={threshold}:attack=5:release=70:level=0:latency=1")
        effects.extend([f"apad=whole_len={total}",f"atrim=end_sample={total}"])
    keep = []
    for key, val in tags.items():
        keep.extend(["-metadata", f"{key}={val}"])
    run_ffmpeg("-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(raw),
               "-map", "0:a:0", "-af", ",".join(effects), "-map_metadata", "-1",
               *keep, "-c:a", "pcm_s24le", str(output))
    try:
        frames, peaks = waveform(output)
    except (wave.Error, EOFError):
        raise MotorError("El WAV generado no se pudo verificar.") from None
    if frames != total:
        raise MotorError("No se pudo completar el WAV.")
    # Crear ambas descargas desde la misma mezcla; nunca acelerar dos veces.
    ogg = raw.parent / "audio.ogg"
    run_ffmpeg("-i", str(output), "-map", "0:a:0", "-map_metadata", "-1", *keep,
               "-c:a", "libvorbis", "-b:a", str(int(opt["quality"]) if opt else 256)+"k", "-f", "ogg", str(ogg))
    return output, ogg, frames, peaks
