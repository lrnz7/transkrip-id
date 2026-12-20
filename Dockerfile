FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/tmp/transkrip-id

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && ffprobe -version >/dev/null \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app

WORKDIR /app
COPY requirements.txt requirements-api.txt ./
# Optional CA bundle for builds behind a TLS proxy. Never copied into the image.
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    python -m pip install --no-cache-dir -r requirements.txt -r requirements-api.txt

COPY --chmod=0644 api.py core.py jobs.py kamus_slang.txt render_app.py ./
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn render_app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
