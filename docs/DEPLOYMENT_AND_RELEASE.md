# KrishiConnect Deployment, Release & Troubleshooting Guide

## 1. Environment Separation
| Environment | Backend URL | `APP_ENV` | `DEBUG` | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Development** | `http://localhost:8000/api/v1` | `development` | `true` | Local SQLite/Postgres, Swagger `/docs` enabled |
| **Staging** | Staging Render service | `staging` | `false` | Separate Neon branch DB, sandbox payments |
| **Production** | `https://krishiconnect-api-cgks.onrender.com/api/v1` | `production` | `false` | Neon PostgreSQL, strict `SECRET_KEY` & `CORS_ORIGINS` |

## 2. Database Migrations & Rollback (Alembic + Neon)
1. **Snapshot first**: Create a Neon branch snapshot before running migrations.
2. **Apply migrations** (non-destructive):
   ```powershell
   cd backend
   alembic current
   alembic upgrade head
   ```
3. **Rollback one revision** (if needed):
   ```powershell
   alembic downgrade -1
   ```
4. See [BACKUP_AND_RECOVERY.md](../backend/docs/BACKUP_AND_RECOVERY.md) for `pg_dump` / `pg_restore` and PITR recovery steps.

## 3. Backend Deployment (Render)
Configured via [render.yaml](../render.yaml):
- **Build Command**: `pip install -r requirements.txt && alembic upgrade head`
- **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check**: `/health` (and `/ready` for DB connectivity)
- **Required Render Env Vars**: `APP_ENV=production`, `DEBUG=false`, `DATABASE_URL`, `SECRET_KEY` (32+ random chars), `CORS_ORIGINS` (comma-separated HTTPS web origins).

## 4. Production Web Export & HTTPS Hosting
1. Export static SPA bundle:
   ```powershell
   cd frontend
   npx expo export --platform web
   ```
2. **Page Refresh Handling**: `app.json` uses `"web": { "output": "single" }`. Configure your static host (Render Static Site / Vercel / Cloudflare Pages) to rewrite all unknown routes (`/*`) to `/index.html` (`200`).
3. **HTTPS & Custom Domain**: Terminate TLS at your hosting provider and add the final `https://` domain to `CORS_ORIGINS` on Render.

## 5. Android Builds (APK & Play Console AAB)
- **Internal / Direct Testing APK** (`production` profile):
  ```powershell
  cd frontend
  eas build --platform android --profile production
  ```
- **Google Play Console Signed AAB** (`production-aab` profile):
  ```powershell
  cd frontend
  eas build --platform android --profile production-aab
  ```
- **Staging APK** (`staging` profile):
  ```powershell
  eas build --platform android --profile staging
  ```

## 6. Privacy, Data Handling & Support Requirements
- Personal phone/email addresses are never exposed in order-messaging (`OrderMessageOut`) or public listing responses.
- Payment card/UPI PINs are never stored; payments remain in sandbox until a certified gateway is configured.
- Users can submit disputes/tickets via `/support` and manage notification preferences via `/notifications`.

## 7. External Services & Credentials Checklist (Remaining)
- **Payments**: Razorpay / Stripe / UPI merchant credentials & legal/KYC approval (currently sandbox).
- **Maps & Live Routing**: Google Maps Directions / OSRM API key (currently district-based road estimate).
- **AI Vision / LLM**: `AI_PROVIDER` + `AI_API_KEY` (currently local symptom advisory).
- **Email / SMS / Native Push**: SMTP/SendGrid, Twilio/MSG91, and Expo Push / `expo-notifications` credentials.

## 8. Troubleshooting
- **500 on startup in production**: Check Render logs for `Insecure SECRET_KEY configured for production` and ensure `SECRET_KEY` is 32+ characters.
- **CORS error on Web**: Add the exact `https://...` web origin to `CORS_ORIGINS` in Render.
- **Missing columns after deploy**: Confirm `alembic upgrade head` ran against the target `DATABASE_URL`.
