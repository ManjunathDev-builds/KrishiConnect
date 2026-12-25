# KrishiConnect Database Backup & Recovery Guide

## 1. Automated Backups (Neon PostgreSQL)
- Neon provides continuous **Point-in-Time Recovery (PITR)** via copy-on-write branching.
- Before any schema migration (`alembic upgrade head`) or bulk administrative operation:
  1. Create a Neon branch snapshot in the Neon Console (e.g., `pre-release-YYYY-MM-DD`).
  2. Verify `alembic current` matches the expected revision before migrating.

## 2. Logical Backup (`pg_dump`)
Run from a secure admin machine with `DATABASE_URL` set in your environment (never commit connection strings):

```bash
pg_dump "$DATABASE_URL" \
  --format=custom \
  --no-owner \
  --no-privileges \
  --file="krishiconnect_backup_$(date +%Y%m%d_%H%M%S).dump"
```

## 3. Restore Procedure (`pg_restore`)
Restore into a **new** or **staging** database first to verify integrity before switching production traffic:

```bash
pg_restore \
  --dbname="$TARGET_DATABASE_URL" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  krishiconnect_backup_YYYYMMDD_HHMMSS.dump
```

## 4. Post-Restore Verification Checklist
1. Confirm Alembic head: `python -m alembic current`
2. Verify row counts on `users`, `orders`, `farmer_suborders`, `financial_ledger_entries`, `business_subscriptions`, and `product_images`.
3. Verify exactly the expected `owner` account(s) exist (`SELECT id, email, status FROM users WHERE role = 'owner';`).
4. Run `GET /health` and verify `200 OK`.
