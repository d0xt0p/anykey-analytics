FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends goaccess python3 ca-certificates python3-maxminddb python3-pil fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY report.py .
RUN python3 report.py --self-test
ENTRYPOINT ["python3","/app/report.py"]
COPY publisher_v3.py quality.py technical.py insights.py filters.py traffic.py any.webp dashboard.py dashboard.html bridge.py bot.py metrics.py titles.py ./
RUN python3 -c "import maxminddb, dashboard, titles, ssl, bot, PIL; assert ssl.create_default_context().cert_store_stats()['x509_ca'] > 0"
