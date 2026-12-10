FROM python:3.11-slim

RUN apt-get update && apt-get install -y tor && rm -rf /var/lib/apt/lists/*

# Enable Tor ControlPort on 9051 so the bot can automatically rotate IPs
RUN echo "ControlPort 9051" >> /etc/tor/torrc && \
    echo "CookieAuthentication 0" >> /etc/tor/torrc

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD service tor start && sleep 3 && python bot.py
