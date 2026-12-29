FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    USE_TOR=1 \
    TOR_PROXY=socks5h://127.0.0.1:9050

RUN apt-get update && apt-get install -y --no-install-recommends \
    tor \
    openssl \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN printf "SocksPort 127.0.0.1:9050\nControlPort 127.0.0.1:9051\nCookieAuthentication 0\n" >> /etc/tor/torrc

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt

COPY . .

CMD ["sh", "-c", "tor -f /etc/tor/torrc --RunAsDaemon 1 && for i in $(seq 1 15); do (echo > /dev/tcp/127.0.0.1/9050) >/dev/null 2>&1 && break; sleep 1; done && exec python bot.py"]
