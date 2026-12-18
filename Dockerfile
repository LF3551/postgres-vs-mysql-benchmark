FROM debian:13-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends sysbench python3 postgresql-client mariadb-client >/dev/null && rm -rf /var/lib/apt/lists/*
