# KrishiConnect Incident Response & Recovery Runbook

## 1. Severity Levels & Escalation

| Severity | Definition | Initial Response Target | Escalation |
| --- | --- | --- | --- |
| **SEV-1 (Critical)** | Complete API outage (`/health` or `/ready` returning 503), database unreachable, or confirmed ledger corruption | 15 minutes | Platform Owner + Backend On-Call + Neon Support |
| **SEV-2 (High)** | Elevated 5xx error rate (>2%), payment gateway errors, stuck deliveries (>48h), or Expo crash spike | 1 hour | Platform Owner + Engineering |
| **SEV-3 (Medium)** | External integration degraded (AI Crop Doctor fallback, SMS/Email retry queue, sandbox alert fallback) | Next business day | Engineering triage |

## 2. Health & Monitoring Endpoints

- `GET /health` — Lightweight liveness probe (`{"status": "ok"}`).
- `GET /ready` — Database connectivity check (`SELECT 1`) + runtime request/error/latency metrics. Returns `503` when PostgreSQL is unavailable.
- `POST /api/v1/monitoring/client-error` — Accepts sanitized frontend/Android `ErrorBoundary` reports (`X-Request-ID` correlated, PII/tokens scrubbed).
- `GET /api/v1/owner/operations/overview` (Owner-only) — Returns service health, business anomalies (failed deliveries, stuck deliveries, failed payments, ledger commission drift), integration configuration status, and recent sanitized client errors/alerts.
- `POST /api/v1/owner/operations/test-alert` (Owner-only) — Dispatches a sanitized test alert through `WebhookAlertProvider` (when `ALERT_WEBHOOK_URL` is configured) or `SandboxAlertProvider`.

## 3. Safe Recovery Procedures for Interrupted Workflows

### A. Interrupted Checkout / Order Creation
- `ParentOrder.idempotency_key` enforces uniqueness at the database level.
- If a mobile client times out after submitting checkout, retrying with the **same** `idempotency_key` returns the existing `ParentOrder` and linked `FarmerSuborder`s without creating duplicate orders or double-deducting inventory.

### B. Interrupted Payment or Refund
- `PaymentRecord.provider_reference` is unique, and `FinancialLedgerEntry.idempotency_key` is unique.
- Never overwrite or delete completed `FinancialLedgerEntry` rows.
- To correct an overcharge or refund, issue a reversal/refund entry (`COMMISSION_REVERSAL` / `REFUND`) referencing the original entry (`reversed_entry_id`).

### C. Stuck or Failed Deliveries
1. Inspect `GET /api/v1/owner/operations/overview` -> `business_signals.failed_deliveries` / `stuck_deliveries`.
2. Reassign the suborder to an available logistics partner or transition the order to cancellation/refund via the Owner/Logistics workflow.
3. Verify no duplicate `LOGISTICS_PAYOUT` ledger entries exist for the suborder.

### D. Database Backup & Restore
- Follow [BACKUP_AND_RECOVERY.md](../backend/docs/BACKUP_AND_RECOVERY.md) for Neon Point-in-Time Recovery (PITR) and `pg_dump` / `pg_restore` verification against an isolated staging branch before touching production.

## 4. Unconfigured External Monitoring Dependencies
- **ALERT_WEBHOOK_URL**: Optional Slack/Discord/PagerDuty webhook URL. When unset, alerts fall back to `SandboxAlertProvider` (logged + stored in memory without external delivery).
- **Sentry / External APM**: Not yet configured; structured backend logs + `ErrorBoundary` -> `/monitoring/client-error` provide baseline crash capture.
