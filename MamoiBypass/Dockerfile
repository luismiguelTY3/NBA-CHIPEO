FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NOX_MODE=production PORT=5085 NOX_FFMPEG=/usr/bin/ffmpeg
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 nox
WORKDIR /opt/nox
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY app.py engine.py ./
COPY static/ ./static/
COPY templates/ ./templates/
USER nox
EXPOSE 5085
CMD ["python","app.py"]
