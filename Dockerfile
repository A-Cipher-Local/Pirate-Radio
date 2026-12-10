FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    flite \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pirate_radio.py .

EXPOSE 8765
CMD ["python3", "pirate_radio.py"]
