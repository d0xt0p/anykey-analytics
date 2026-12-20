FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends goaccess python3 && rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY report.py .
RUN python3 report.py --self-test
ENTRYPOINT ["python3","/app/report.py"]
