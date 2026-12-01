# Cloud Deployment Guide (Render Blueprint)

WellNexa bundles its React 19/Vite frontend (`frontend/dist`) and FastAPI/Tesseract OCR backend (`backend/main.py`) into a single container (`Dockerfile`) with a pre-configured `render.yaml` Blueprint.

## 1. Deploy to Render (HTTPS, Runs Without Laptop)
1. Push `main` (including `Dockerfile` and `render.yaml`) to `https://github.com/Ajaychaudhari09/Wellnexa`.
2. In the [Render Dashboard](https://dashboard.render.com/), choose **New -> Blueprint** and select `Ajaychaudhari09/Wellnexa`.
3. Render builds the multi-stage Docker image (Node 24 frontend build + Python 3.12 + `tesseract-ocr` + `tzdata`) and exposes `/api/status` as the health check.

## 2. Environment Modes
- **Academic Demo Mode (default in `render.yaml`):** `WELLNEXA_DEMO=1`, `WELLNEXA_STATE=/var/lib/wellnexa`, `PORT=8000`. Seeds synthetic patient/doctor/admin accounts without requiring SMTP.
- **Production Mode:** Set `WELLNEXA_ENV=production`, `WELLNEXA_DEMO=0`, `WELLNEXA_PUBLIC_URL=https://<your-service>.onrender.com`, SMTP credentials (`WELLNEXA_SMTP_HOST`, `WELLNEXA_SMTP_PORT=465`, `WELLNEXA_SMTP_FROM`, `WELLNEXA_SMTP_USER`, `WELLNEXA_SMTP_PASSWORD`), and two distinct 32-byte base64url keys (`WELLNEXA_JWT_KEY`, `WELLNEXA_DATA_KEY`).
