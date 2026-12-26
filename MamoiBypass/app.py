"""Mamoi Bypass. Servidor local de un solo proceso con varios hilos de Waitress."""
import hmac
import os
from pathlib import Path
import secrets
import string
import time
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Timer
import webbrowser

from flask import Flask, jsonify, render_template, request, session, Response
from werkzeug.exceptions import HTTPException

import engine

LOCAL = os.getenv("NOX_MODE", "local") == "local"
SECRET = os.getenv("NOX_SECRET", "") or (secrets.token_hex(32) if LOCAL else "")
HOSTS = [v.strip() for v in os.getenv("NOX_HOSTS", "localhost,127.0.0.1" if LOCAL else "").split(",") if v.strip()]
if not LOCAL and (len(SECRET) < 32 or not HOSTS):
    raise RuntimeError("Define NOX_SECRET (32 caracteres o más) y NOX_HOSTS para el despliegue.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET,
    SESSION_COOKIE_NAME="nox_auto_session",
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=not LOCAL,
    TRUSTED_HOSTS=HOSTS,
    MAX_CONTENT_LENGTH=(engine.LIMIT_MB + 1) * 1024**2,
    MAX_FORM_PARTS=16,
    MAX_FORM_MEMORY_SIZE=512 * 1024,
)
slots = BoundedSemaphore(2)


@app.before_request
def protect():
    if request.method == "POST":
        token = session.get("csrf", "")
        supplied = request.headers.get("X-Nox-CSRF", "")
        if not token or not hmac.compare_digest(token.encode(), supplied.encode()):
            return jsonify(error="Sesión vencida. Recarga la página."), 403


@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; "
        "media-src 'self' blob:; img-src 'self' data:; frame-ancestors 'none'; "
        "form-action 'self'; base-uri 'none'"
    )
    if request.endpoint != "static":
        r.headers["Cache-Control"] = "no-store"
    return r


@app.get("/")
def index():
    token = session.setdefault("csrf", secrets.token_urlsafe(32))
    return render_template("index.html", csrf=token, local=LOCAL, speed=engine.TEMPO, gain=engine.GAIN_DB, pitch=engine.PITCH_ST)


@app.get("/health")
def health():
    engine.motor()
    return jsonify(ok=True)


@app.post("/api/convert")
def convert():
    if not slots.acquire(blocking=False):
        return jsonify(error="Motor ocupado. Vuelve a subir la pista en unos segundos."), 429
    try:
        source = request.files.get("audio")
        if not source or not source.filename:
            raise engine.InvalidAudio("Falta el archivo de audio.")
        mode = request.form.get("mode","fast")
        if mode not in ("normal","fast","restore","custom") or len(request.form.getlist("mode"))>1:
            raise engine.InvalidAudio("Modo desconocido.")
        opts = engine.custom_options(request.form) if mode=="custom" else None
        tempo = opts["speed"] if opts else {"normal":1,"restore":1/engine.TEMPO,"fast":engine.TEMPO}[mode]
        if (not opts and set(request.form)-{"mode"}) or list(request.files) != ["audio"] or len(request.files.getlist("audio")) != 1:
            raise engine.InvalidAudio("Solo se admite una pista por solicitud, sin parámetros manuales.")
        with TemporaryDirectory(prefix="nox-auto-") as tmp:
            raw, count, tags = engine.decode(source, Path(tmp))
            wav, ogg, frames, peaks = engine.render(raw, count, tags, mode, opts)
            alphabet = string.ascii_lowercase + string.digits
            suffix = "".join(secrets.choice(alphabet) for _ in range(6))
            stem = f"bypass_{int(time.time())}_{suffix}"
            boundary = "nox-" + secrets.token_hex(24)
            parts = []
            for kind, path, mime in (("wav", wav, "audio/wav"), ("ogg", ogg, "audio/ogg")):
                header = (f'--{boundary}\r\nContent-Disposition: form-data; name="{kind}"; '
                          f'filename="{stem}.{kind}"\r\nContent-Type: {mime}\r\n\r\n')
                parts.extend((header.encode("ascii"), path.read_bytes(), b"\r\n"))
            parts.append(f"--{boundary}--\r\n".encode("ascii"))
            return Response(parts, content_type=f"multipart/form-data; boundary={boundary}", headers={
                "X-Audio-Stem": stem,
                "X-Seconds-In": f"{count/engine.RATE:.5f}",
                "X-Seconds-Out": f"{frames/engine.RATE:.5f}",
                "X-Tempo": str(round(tempo,4)),
                "X-Pitch": f"{opts['pitch']:+.2f}" if opts else {"fast":"+14.42","restore":"-14.42","normal":"0"}[mode],
                "X-Gain": str(opts["gain"]) if opts else str(engine.GAIN_DB if mode=="fast" else 0),
                "X-Limiter": "on" if mode=="fast" or (opts and opts["limit"]) else "off",
                "X-Quality": str(int(opts["quality"]) if opts else 256),
                "X-Wave": peaks,
            })
    except OSError:
        return jsonify(error="El servidor no pudo usar el espacio temporal."), 503
    finally:
        slots.release()


@app.errorhandler(engine.InvalidAudio)
def invalid(exc):
    return jsonify(error=str(exc)), 422


@app.errorhandler(engine.MotorError)
def unavailable(exc):
    return jsonify(error=str(exc)), 503


@app.errorhandler(HTTPException)
def http_error(exc):
    return jsonify(error="El máximo es 50 MiB." if exc.code == 413 else "Solicitud no válida."), exc.code


if __name__ == "__main__":
    from waitress import create_server
    engine.motor()
    port = int(os.getenv("PORT", "5085"))
    server = create_server(
        app, host="127.0.0.1" if LOCAL else "0.0.0.0", port=port, threads=5,
        max_request_body_size=app.config["MAX_CONTENT_LENGTH"], channel_timeout=450,
        expose_tracebacks=False, ident="Mamoi"
    )
    if LOCAL:
        url = f"http://127.0.0.1:{port}/"
        print(f"Mamoi Bypass | {url} | Ctrl+C para salir.", flush=True)
        if os.environ.get("NOX_OPEN") == "1":
            Timer(0.6, lambda: webbrowser.open(url)).start()
    server.run()
