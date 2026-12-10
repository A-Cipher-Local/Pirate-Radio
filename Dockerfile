FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    flite \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

ENV PYTHONUNBUFFERED=1
CMD ["python3", "-u", "pirate_radio.py"]
