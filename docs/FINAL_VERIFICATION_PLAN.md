# KrishiConnect Final Verification Plan

> **Status**: Ready for Execution (Do not mark passed until each scenario is executed against the target staging/production environment).

## 1. Pre-Verification Environment Checks
1. Confirm backend health: `GET /health` returns `200 {"status": "ok"}` and `GET /ready` returns `200 {"status": "ready", "database": "connected"}`.
2. Confirm Alembic migration head on staging/production DB matches `e5f6a7b8c9d0 (head)`.
3. Confirm `APP_ENV=production`, `DEBUG=false`, strong `SECRET_KEY`, and `CORS_ORIGINS` restricted to approved domains.

## 2. Role-by-Role End-to-End Verification Scenarios

| Role | Workflow | Verification Steps | Expected Outcome |
| --- | --- | --- | --- |
| **Farmer** | Registration, Listing & Image Upload | Register as Farmer; complete profile; create listing with uploaded photo (`POST /uploads/product-image`); request FarmTrust verification | Listing visible in marketplace; image persists across backend restarts; FarmTrust status = `verification_requested` |
| **Farmer** | Order Fulfillment & Earnings | Accept incoming suborder; advance stage; inspect Farmer Orders & Analytics | Stock decrements atomically; 3% commission (`items_subtotal * 0.03`) and net payable (`97%`) match ledger |
| **Farmer** | AI Crop Doctor & Multilingual | Switch language (`en` / `kn`); submit crop query in Crop Doctor | Translated UI renders; Crop Doctor returns guidance with uncertainty & expert-consultation disclaimer |
| **Consumer** | Marketplace, Matching & 3 Modes | Browse/filter listings; create demand; test Smart Match, Choose Your Farmer, and Custom Combination | No silent farmer/grade/price/split changes; full cost breakdown shown before checkout |
| **Consumer** | Multi-Farmer Cart, Checkout & Tracking | Add items from 2+ farmers; approve split delivery; checkout; retry with same `idempotency_key` | 1 `ParentOrder` + N `FarmerSuborder`s created; idempotent retry does not duplicate order |
| **Consumer** | Reviews & Premium | Submit 1–5 star review on completed order; verify duplicate review blocked; view Farmer Profile | Review appears on Farmer Profile with updated average rating; duplicate submission rejected (`409`) |
| **Business Buyer** | Bulk Sourcing & Subscription | Submit bulk demand; run supplier match; place PO; activate/cancel/renew B2B Pro subscription | PO creates split suborders; subscription expiry calculates +1 calendar month / +1 calendar year |
| **Logistics Partner** | Fleet, Availability & Delivery | Register vehicle; toggle availability; claim job; advance forward stages; test `Release Job` / `Mark Failed` | Backward stage transitions rejected; failed/released job triggers notification & Owner reassignment |
| **Platform Owner** | Admin, FarmTrust, Financials & Ops | Verify non-owner gets `403` on `/owner/*`; inspect FarmTrust lot; review P&L + CSV export; open Operations, Centres & Trust screens | Only Owner accesses admin routes; ledger matches suborder commissions; CSV downloads cleanly |
| **Privacy & Support** | Consent, Deletion & Tickets | Record privacy consent; export `/privacy/my-data`; submit deletion request; Owner reviews; submit & resolve support ticket | Anonymization preserves financial ledger records (`retained_financial_records_count > 0`); ticket statuses transition cleanly |
