FROM python:3.13-slim

WORKDIR /app
COPY . /app

ENV PYTHONUNBUFFERED=1
CMD ["python3", "-u", "pirate_radio.py"]
