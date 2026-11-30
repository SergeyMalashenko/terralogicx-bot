# syntax=docker/dockerfile:1
# TerraLogicX Telegram-бот. Сборка на Jetson (arm64) или x86_64:
# базовый образ мультиархитектурный. Контекст — корень репозитория бота.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY assets ./assets
RUN pip install --no-cache-dir .

# data/ (quota.sqlite3) монтируется volume'ом из compose;
# ROBOKASSA_WEBHOOK_HOST=0.0.0.0 задаётся в compose (публикация порта).
EXPOSE 8088
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import http.client,sys; c=http.client.HTTPConnection('127.0.0.1',8088,timeout=4); c.request('GET','/robokassa/result'); sys.exit(0 if c.getresponse().status in (400,405) else 1)"]

CMD ["terralogicx-bot"]
