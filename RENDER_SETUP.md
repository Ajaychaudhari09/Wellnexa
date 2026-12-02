# WellNexa AI — Render & Vercel Deployment Guide

## 1. Push Code to GitHub
Commit and push your updated code (`Dockerfile`, `render.yaml`, `vercel.json`, `backend/`, `frontend/`, `requirements.txt`, `requirements.lock`) to `Ajaychaudhari09/Wellnexa` (`main` branch).
> **Note:** Never commit `.env` or `frontend/.env` (they are gitignored).

---

## 2. Create Render Web Service
1. Go to [dashboard.render.com](https://dashboard.render.com) → **New +** → **Web Service** (or **Blueprint** to use `render.yaml`).
2. Connect repository: **`Ajaychaudhari09/Wellnexa`** (`main` branch).
3. Service settings:
   - **Name:** `wellnexa-api`
   - **Region:** `Singapore` (closest to `ap-southeast-1` Supabase)
   - **Language / Runtime:** `Docker`
   - **Dockerfile Path:** `./Dockerfile`
   - **Instance Type:** `Free`
   - **Health Check Path:** `/health`

---

## 3. Render Environment Variables (Copy & Paste)
In **Render → Environment → Add Environment Variable** (or **Add from .env**):

```env
PORT=8000
ENVIRONMENT=production
WELLNEXA_ENV=production
WELLNEXA_DEMO=0
WELLNEXA_STATE=/var/lib/wellnexa
WELLNEXA_OCR_LANG=eng

# Replace with your actual Render service URL after creation:
WELLNEXA_PUBLIC_URL=https://wellnexa.onrender.com

# Vercel Frontend & CORS:
FRONTEND_URL=https://wellnexa-health.vercel.app
ALLOWED_ORIGINS=https://wellnexa-health.vercel.app,http://localhost:3000
ALLOW_VERCEL_PREVIEWS=1

# Security Keys (copy exact values from your local .env):
WELLNEXA_JWT_KEY=<COPY_FROM_LOCAL_.env>
WELLNEXA_DATA_KEY=<COPY_FROM_LOCAL_.env>
WELLNEXA_KEY_ID=v1
WELLNEXA_OLD_KEYS={}

# Supabase PostgreSQL (copy exact URL-encoded IPv4 pooler URIs from your local .env):
DATABASE_URL=<COPY_FROM_LOCAL_.env>
DIRECT_URL=<COPY_FROM_LOCAL_.env>

# Supabase Private Storage:
SUPABASE_URL=https://tmrqsvzxtojdbjmfbkop.supabase.co
SUPABASE_BUCKET_NAME=wellnexa-documents
SUPABASE_SERVICE_ROLE_KEY=<COPY_FROM_LOCAL_.env>

# Email / OTP SMTP (copy exact values from your local .env):
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_SECURE=false
EMAIL_USER=<COPY_FROM_LOCAL_.env>
EMAIL_PASS=<COPY_FROM_LOCAL_.env>
EMAIL_FROM_NAME=WellNexa AI
EMAIL_FROM_ADDRESS=<COPY_FROM_LOCAL_.env>
SUPPORT_EMAIL=<COPY_FROM_LOCAL_.env>
```

---

## 4. Verify Render Deployment
Once Render shows **Live**, test the health endpoint:
```bash
curl -i https://wellnexa-api.onrender.com/health
```
Expected: `200 OK` with `{"ok":true}`.

---

## 5. Connect Render to Vercel (`wellnexa-health.vercel.app`)
1. Go to [vercel.com](https://vercel.com) → **`morefusion`** → **`wellnexa`** → **Settings → Environment Variables**.
2. Add:
   ```env
   NEXT_PUBLIC_API_URL=https://wellnexa.onrender.com
   NEXT_PUBLIC_SUPABASE_URL=https://tmrqsvzxtojdbjmfbkop.supabase.co
   NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_3D0NZiqufrlcG0uLZFkg8g_dRa0Vn_T
   ```
3. Click **Redeploy** in Vercel, then open `https://wellnexa-health.vercel.app/`.
