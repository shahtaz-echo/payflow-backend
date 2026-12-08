FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid 1000 --no-create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8021

# Only reachable via 127.0.0.1 on the host (nginx), so trusting forwarded headers is safe.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8021", "--proxy-headers", "--forwarded-allow-ips", "*"]
