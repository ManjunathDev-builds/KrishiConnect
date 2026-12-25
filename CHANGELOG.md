# Changelog

## [0.1.1] - 2026-12-25
### Added
- **Data Privacy & Governance**: Privacy notice, versioned user consent recording, `/privacy/my-data` JSON export, account deactivation/deletion requests, and Owner anonymization workflow preserving legally required financial ledger records.
- **Production Monitoring & Incident Recovery**: PII/token scrubbing, `POST /api/v1/monitoring/client-error`, root React `ErrorBoundary`, Owner Operations & Health dashboard (`/(owner)/operations`), `SandboxAlertProvider`/`WebhookAlertProvider`, and `docs/INCIDENT_RECOVERY_RUNBOOK.md`.
- **Owner Management Completeness**: Added Collection Centres/Regional Hubs & Categories management (`/(owner)/centres`) and Trust & Safety / Privacy Deletion review (`/(owner)/trust`).
- **CI/CD & Verification Docs**: Added `.github/workflows/ci.yml`, `docs/FINAL_VERIFICATION_PLAN.md`, and `docs/FINAL_SECURITY_DEPLOYMENT_CHECKLIST.md`.

### Fixed
- Removed duplicate `/business/subscription/renew-sandbox` route handler in `backend/app/api/v1/routes/business.py` and wired subscription renewal in `frontend/app/(business)/index.tsx`.
- Wired Logistics Partner availability toggle and `Release Job` action in `frontend/app/(logistics)/index.tsx`.

## [0.1.0] - 2026-12-25
### Added
- **Initial Business Model & Financial Engine**: Configurable 3% farmer commission (settled on delivery, excluded from delivery/tax charges), proportional commission reversals on refunds, immutable Decimal financial ledger with idempotency keys, and Platform Owner P&L dashboard with CSV export and setting change history.
- **Hybrid Delivery & Logistics**: Direct, Shared/Consolidated, Village Collection Centre, and Regional Hub delivery comparison, fair shared cost allocation, vehicle capacity & availability checks, forward-only delivery stage state machine, failed-delivery notifications, and Owner reassignment.
- **B2B & Consumer Subscriptions**: Calendar-month (`₹499/mo`) and calendar-year B2B Pro subscription activation, renewal, cancellation, expiry tracking, and missing-date review flagging in Owner Business Subscriptions.
- **Trust & Safety**: Lot-level FarmTrust inspection (`verified`, `correction_requested`, `verification_rejected`), verified-purchase reviews with reporting & Owner moderation, and non-punitive Marketplace Protection flags.
- **Reliability & Persistence**: Auth rate limiting, production `SECRET_KEY` startup guard, `X-Request-ID` logging & consistent error envelopes, `/ready` DB probe, checkout `idempotency_key`, DB-persisted product image uploads (`product_images`), and offline marketplace cache + network retry.
- **Role-Scoped Analytics & Multilingual/Voice UX**: Farmer, Consumer, Business, and Logistics analytics dashboards with charts, date filters, Farmer CSV export, Kannada/English/Hindi translations, voice input/TTS with text fallbacks, and screen-reader accessibility props.
- **Android & Release Packaging**: Configured `com.krishiconnect.app`, `eas.json` profiles for `staging`, `production` (APK), and `production-aab` (Play Console AAB), plus deployment and backup documentation.
