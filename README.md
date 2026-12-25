# KrishiConnect

KrishiConnect is a demand-driven agricultural marketplace connecting **Farmers**, **Consumers**, **Business Buyers (B2B)**, **Logistics Partners**, and **Platform Owners** across Karnataka, with a clean path to pan-India expansion.

## Architecture

- **Frontend (`frontend/`)**: Expo SDK 58, React Native, React Native Web, TypeScript, Expo Router, TanStack Query, React Hook Form, Zod, i18next (`en`, `kn`, `hi`).
- **Backend (`backend/`)**: Python, FastAPI, Pydantic, SQLAlchemy, Alembic, Pytest.
- **Database**: PostgreSQL (Neon in production; SQLite in-memory for automated tests).
- **Production Backend**: `https://krishiconnect-api-cgks.onrender.com/api/v1`

## User Roles & Key Workflows

| Role | Route | Core Capabilities |
| :--- | :--- | :--- |
| **Farmer** | `/(farmer)` | Profile, product listings with DB-persisted images, inventory, order accept/reject, 3% commission & net payout tracking, FarmTrust verification requests, AI Crop Doctor, voice input, sales analytics & CSV export |
| **Consumer** | `/(consumer)` | Marketplace search & voice search, offline catalog cache, demand submission, Smart Match / Choose Your Farmer / Custom Combination, multi-farmer cart with hybrid delivery quotes & split approval, order tracking, verified-purchase reviews, Consumer Premium |
| **Business Buyer** | `/(business)` | Bulk procurement requests, multi-farmer B2B quotations & PO checkout, B2B Pro monthly/annual subscription management, supplier analytics |
| **Logistics Partner** | `/(logistics)` | Vehicle registration & capacity, availability toggle, job claiming, forward-only delivery stage updates, failed-delivery reporting, earnings & completion analytics |
| **Platform Owner** | `/(owner)` | Platform overview, user status, Trust & Safety flags, Privacy deletion review, Collection Centres & Hubs, FarmTrust lot inspection, Business Subscriptions expiry tracking, Financial P&L & immutable ledger + CSV export, Operations & Health monitoring, prospective revenue settings, support tickets |

## Local Setup

### Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```

Create the initial Platform Owner account via CLI (never via public registration):
```powershell
python -m app.cli create-owner --email "<owner-email>" --name "<Owner Name>"
```

### Frontend
```powershell
cd frontend
npm install
npx expo start
```

## Environment Variables (No Secrets Included)

### Backend (`backend/.env`)
- `APP_ENV`: `development` | `staging` | `production`
- `DEBUG`: `true` in development, `false` in production (disables `/docs` and `/redoc`)
- `DATABASE_URL`: PostgreSQL connection string
- `SECRET_KEY`: Strong 32+ character random JWT signing key (enforced at startup in production)
- `CORS_ORIGINS`: Comma-separated allowed web origins (e.g. `https://app.krishiconnect.in`)
- `AI_PROVIDER`: `local` (default) or external provider name
- `AI_API_KEY`: Optional backend-only external AI key

### Frontend (`frontend/.env` / `frontend/eas.json`)
- `EXPO_PUBLIC_API_URL`: `https://krishiconnect-api-cgks.onrender.com/api/v1`

## API Overview
- `GET /health` & `GET /ready` — Service health and DB readiness probes
- `/api/v1/auth/*` — Registration (public roles only), login, token refresh (rate-limited)
- `/api/v1/farmer/*`, `/api/v1/marketplace/*`, `/api/v1/consumer/*`, `/api/v1/matching/*`
- `/api/v1/orders/*` — Idempotent checkout, parent/suborder tracking, notifications & retry, Owner refunds
- `/api/v1/logistics/*` — Hybrid delivery quotes, vehicle capacity checks, stage transitions, reassignment
- `/api/v1/farmtrust/*` — Lot-level verification requests & Owner inspections
- `/api/v1/business/*` — B2B demands, matching, monthly/annual subscription lifecycle
- `/api/v1/analytics/*` — Role-scoped Farmer, Consumer, Business, and Logistics analytics
- `/api/v1/owner/*` — Super Admin analytics, financial ledger, CSV export, settings history, Trust & Safety flags

## Further Documentation
- [Deployment & Release Guide](docs/DEPLOYMENT_AND_RELEASE.md)
- [Database Backup & Recovery Guide](backend/docs/BACKUP_AND_RECOVERY.md)
- [Incident Response & Recovery Runbook](docs/INCIDENT_RECOVERY_RUNBOOK.md)
- [Final Verification Plan](docs/FINAL_VERIFICATION_PLAN.md)
- [Final Security & Deployment Checklist](docs/FINAL_SECURITY_DEPLOYMENT_CHECKLIST.md)
- [Changelog](CHANGELOG.md)
