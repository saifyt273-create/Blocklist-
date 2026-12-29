RUN apt-get update && apt-get install -y --no-install-recommends \
    tor \
    openssl \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*
    

