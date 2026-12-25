# KrishiConnect

An intelligent, demand-driven agricultural marketplace connecting **Farmers**, **Consumers**, **Business Buyers**, and **Logistics Partners** — starting with a Karnataka pilot and designed to scale across India.

## Architecture

```
krishiconnect/
├── backend/                 # FastAPI + SQLAlchemy + Alembic + Pytest
│   ├── alembic/             # Database migrations
│   ├── app/
│   │   ├── api/v1/          # Versioned REST API routes & dependencies
│   │   ├── core/            # Config, security (JWT, PBKDF2), logging
│   │   ├── db/              # SQLAlchemy engine, session, base
│   │   ├── models/          # Relational ORM models (Users, Roles, Profiles, AuditLogs, Settings)
│   │   ├── schemas/         # Pydantic v2 request/response contracts
│   │   └── services/        # Business logic & provider abstractions
│   └── tests/               # Pytest automated test suite
└── frontend/                # Expo + React Native + React Native Web + TypeScript
    ├── app/                 # Expo Router file-based navigation & role dashboards
    ├── components/          # Reusable UI components & agriculture-themed design system
    ├── lib/                 # API client, auth context, i18n (en, kn, hi), offline draft storage
    └── theme/               # Design tokens (colors, typography, spacing)
```

## Development Phases & Progress

- [x] **Phase 1 — Foundation**: Project architecture, design system, database & Alembic migrations, JWT authentication, role selection, RBAC, Owner bootstrap workflow, i18n (English/Kannada/Hindi), and Phase 1 tests.
- [x] **Phase 2 — Farmer System**: Farmer onboarding, dashboard, product listing, inventory management.
- [x] **Phase 3 — Consumer System**: Consumer onboarding, browsing, search & filters, demand submission, cart.
- [x] **Phase 4 — Matching Engine**: Demand-supply matching, eligibility, price/quality/distance comparison, 3 purchasing modes.
- [x] **Phase 5 — Order Management**: Checkout, parent orders, farmer suborders, acceptance, cancellation, tracking.
- [x] **Phase 6 — Logistics**: Logistics dashboard, route/cost estimates, collection centres, regional hubs, consolidated delivery.
- [x] **Phase 7 — FarmTrust**: Product-lot verification requests, inspection workflow, transparent verification badges.
- [x] **Phase 8 — AI Agriculture**: AI Crop Doctor, image analysis, voice & multilingual support.
- [x] **Phase 9 — Business & Revenue**: B2B procurement, bulk quotations, Consumer Premium, revenue config, payment abstraction.
- [x] **Phase 10 — Owner & Production Readiness**: Super Admin analytics, user management, security review, deployment prep.

## Setup & Run Instructions

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# Run database migrations
alembic upgrade head

# Bootstrap the initial Platform Owner (Super Admin) account
python -m app.cli create-owner --email owner@krishiconnect.in --name "KrishiConnect Admin" --password "<your-strong-password>"

# Start the API server
uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```powershell
cd backend
.\.venv\Scripts\pytest
```

### 2. Frontend (Expo / React Native Web)

```powershell
cd frontend
npm install
copy .env.example .env
npx expo start --web
```

## External Services & API Keys

Phase 1 runs completely locally with zero external API keys required (using SQLite by default or PostgreSQL via `DATABASE_URL`). Future phases will introduce optional provider-abstracted keys for:
- PostgreSQL / Supabase (`DATABASE_URL`)
- AI Crop Doctor (`AI_PROVIDER`, `GEMINI_API_KEY` / `OPENAI_API_KEY`)
- Maps & Distance (`MAPS_PROVIDER`, `GOOGLE_MAPS_API_KEY`)
- Payments (`PAYMENT_PROVIDER`, `RAZORPAY_KEY_ID` — sandbox first)
- Notifications (`NOTIFICATION_PROVIDER`)
