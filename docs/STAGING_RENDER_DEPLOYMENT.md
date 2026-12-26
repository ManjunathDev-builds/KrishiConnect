# KrishiConnect Staging Backend Deployment Checklist (Render)

Target Service: `krishiconnect-api-staging` (separate from production `krishiconnect-api`).

## 1. Pre-Deployment Verification
- [x] `render.staging.yaml` configured with `rootDir: backend`, `branch: dev/final-verification-prep`, `healthCheckPath: /health`.
- [x] Staging Neon branch (`ep-winter-fire-bsiwwz87-pooler.c-7.ap-southeast-1.aws.neon.tech`) migrated to `e5f6a7b8c9d0 (head)` and isolated from production.
- [x] Local `backend/.env.staging` `SECRET_KEY` rotated (never reuse or commit secrets).
- [x] No `.env` or `.env.staging` files tracked in Git (`git ls-files` shows only `.env*.example`).

## 2. Manual Render Dashboard Steps (When Authorized)
1. Push `dev/final-verification-prep` to GitHub (`git push -u origin dev/final-verification-prep`).
2. In Render Dashboard, create a **New Web Service** connected to `ManjunathDev-builds/KrishiConnect` on branch `dev/final-verification-prep` (or apply `render.staging.yaml`).
3. Set Service Name: `krishiconnect-api-staging`, Root Directory: `backend`.
4. Set Build Command: `pip install -r requirements.txt && alembic upgrade head`
5. Set Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
6. Set Health Check Path: `/health`
7. Configure Environment Variables (do NOT copy production `DATABASE_URL` or `SECRET_KEY`):
   - `APP_ENV=staging`
   - `DEBUG=false`
   - `DATABASE_URL=<Neon staging branch pooler URL with sslmode=require>`
   - `SECRET_KEY=<Fresh 48+ char random secret generated for Render staging>`
   - `CORS_ORIGINS=https://staging.krishiconnect.in,http://localhost:8081`
   - `AI_PROVIDER=local`
   - Leave `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `GOOGLE_MAPS_API_KEY`, `OSRM_BASE_URL`, `TWILIO_ACCOUNT_SID`, `MSG91_AUTH_KEY`, `SMTP_HOST`, `SENDGRID_API_KEY`, and `ALERT_WEBHOOK_URL` unset to keep sandbox/fallback providers active.

## 3. Post-Deploy Verification
1. `GET https://krishiconnect-api-staging.onrender.com/health` -> `200 {"status":"ok","environment":"staging"}`
2. `GET https://krishiconnect-api-staging.onrender.com/ready` -> `200 {"status":"ready","database":"connected"}`
3. Run `backend/app/cli.py create-owner` against the staging DB only if a staging Owner account is needed.
