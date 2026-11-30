FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN --mount=type=secret,id=wellnexa_ca \
    if [ -f /run/secrets/wellnexa_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/wellnexa_ca; fi; npm ci
COPY frontend ./frontend
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 WELLNEXA_STATE=/var/lib/wellnexa
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tzdata && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 wellnexa && install -d -o 10001 -g 10001 -m 0700 /var/lib/wellnexa
WORKDIR /app
COPY requirements.lock .
RUN --mount=type=secret,id=wellnexa_ca \
    if [ -f /run/secrets/wellnexa_ca ]; then export PIP_CERT=/run/secrets/wellnexa_ca; fi; pip install --no-cache-dir -r requirements.lock
COPY --chown=10001:10001 backend backend
COPY --chown=10001:10001 data data
COPY --from=frontend --chown=10001:10001 /build/frontend/dist frontend/dist
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
