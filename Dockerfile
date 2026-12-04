FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 WELLNEXA_STATE=/var/lib/wellnexa
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tzdata && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 render-secrets && groupadd --gid 10001 wellnexa \
    && useradd --system --uid 10001 --gid wellnexa --groups render-secrets wellnexa && install -d -o 10001 -g 10001 -m 0700 /var/lib/wellnexa
WORKDIR /app
COPY requirements.lock .
RUN --mount=type=secret,id=wellnexa_ca \
    if [ -f /run/secrets/wellnexa_ca ]; then export PIP_CERT=/run/secrets/wellnexa_ca; fi; pip install --no-cache-dir -r requirements.lock
COPY --chown=10001:10001 backend backend
COPY --chown=10001:10001 data data
COPY --chown=10001:10001 alembic.ini alembic.ini
COPY --chown=10001:10001 migrations migrations
USER wellnexa
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
