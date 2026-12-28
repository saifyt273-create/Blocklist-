FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    USE_TOR=1 \
    TOR_PROXY=socks5h://127.0.0.1:9050

RUN apt-get update && apt-get install -y --no-install-recommends \
    tor \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["sh", "-c", "tor -f /etc/tor/torrc --RunAsDaemon 1 && sleep 2 && python bot.py"]
