# KrishiConnect Final Security & Deployment Checklist

## 1. Security & Access Control
- [x] `SECRET_KEY` startup guard rejects default dev key when `APP_ENV` is `production` or `staging`.
- [x] Public registration (`POST /auth/register`) rejects `owner` role escalation.
- [x] All `/owner/*` routes enforce `require_roles("owner")` server-side (`403` for non-owners).
- [x] Auth endpoints (`/auth/register`, `/auth/login`, `/auth/refresh`) enforce in-memory rate limiting.
- [x] Upload endpoint validates MIME type, file signature, and max size before persisting to `product_images`.
- [x] Monitoring & `ErrorBoundary` scrub passwords, bearer tokens, emails, and Indian phone numbers.
- [ ] Verify production `CORS_ORIGINS` on Render contains only approved web origins (no `*` wildcard).

## 2. Database & Migrations
- [x] Single Alembic head (`e5f6a7b8c9d0`) verified in `test_phase26_migrations_and_ci.py` on clean SQLite upgrade.
- [x] Financial ledger entries use `Decimal` and unique `idempotency_key` (no destructive overwrites).
- [ ] Confirm `alembic upgrade head` has been applied on staging/production Neon branch before promoting release.
- [ ] Confirm Neon Point-in-Time Recovery (PITR) / manual `pg_dump` snapshot taken prior to production migration.

## 3. Environment Separation & External Services
- [x] Development (`backend/.env.example`), Staging (`eas.json` `staging`), and Production (`eas.json` `production` / `production-aab`, `render.yaml`) separated.
- [x] Payments remain in **sandbox mode** (`RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` unset).
- [ ] Configure external credentials only when authorized:
  - Payment Gateway: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`
  - AI Crop Doctor: `AI_PROVIDER`, `AI_API_KEY`
  - Live Routing/Maps: `GOOGLE_MAPS_API_KEY` or `OSRM_BASE_URL`
  - SMS / Email / Push: `TWILIO_ACCOUNT_SID` / `MSG91_AUTH_KEY`, `SMTP_HOST` / `SENDGRID_API_KEY`, Expo Push credentials
  - Alerting: `ALERT_WEBHOOK_URL`

## 4. Release & Build Readiness
- [x] Existing production website and Android APK (`com.krishiconnect.app`) preserved untouched.
- [x] Automated checks passing: Backend `pytest` (`61 passed`), Frontend `tsc --noEmit` (`0` errors), Jest (`15 passed`).
- [ ] Run `npx expo-doctor` and `npx expo export --platform web` in CI / release environment before tagging release.
