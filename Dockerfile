FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TERM=xterm-256color \
    TOR_SOCKS_HOST=127.0.0.1 \
    TOR_SOCKS_PORT=9050 \
    TOR_CONTROL_HOST=127.0.0.1 \
    TOR_CONTROL_PORT=9051

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    tor \
    openssl \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/requirements.txt \
    && pip install --no-cache-dir "httpx[socks]"

RUN mkdir -p /etc/tor /var/lib/tor \
    && printf "SocksPort 127.0.0.1:9050\nControlPort 127.0.0.1:9051\nCookieAuthentication 0\nDataDirectory /var/lib/tor\n" > /etc/tor/torrc \
    && chown -R debian-tor:debian-tor /var/lib/tor /etc/tor

COPY . /app

RUN chmod +x /app/start.sh 2>/dev/null || true

CMD ["sh", "-c", "tor -f /etc/tor/torrc & sleep 3 && python /app/bot.py"]
