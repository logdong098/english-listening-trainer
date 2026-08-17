FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# yt-dlp needs ffmpeg to extract audio and normalize it to mp3.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY config config
COPY src src
COPY run.py fetch_voa.py ./

RUN mkdir -p /app/data/audio /app/data/transcripts /app/data/lessons \
    && addgroup --system app \
    && adduser --system --ingroup app app \
    && chown -R app:app /app

USER app

ENTRYPOINT ["python", "run.py"]
CMD ["bot"]
