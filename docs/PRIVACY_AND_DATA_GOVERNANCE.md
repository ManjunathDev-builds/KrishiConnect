# KrishiConnect Data Privacy, Retention & Legal Readiness (DRAFT)

> **STATUS: DRAFT — REQUIRES QUALIFIED LEGAL REVIEW BEFORE PUBLIC COMMERCIAL LAUNCH.**
> This document describes the technical controls implemented in KrishiConnect and outlines Indian legal/regulatory areas for counsel review. It does not constitute legal advice or a claim of legal compliance.

## 1. Draft Privacy Policy Summary
- **Data Minimization**: KrishiConnect collects only information required for marketplace operation (name, email or phone, district/state, role profile, order/delivery details, and optional FarmTrust evidence).
- **Personal Contact Protection**: Personal email and phone numbers are never exposed in public marketplace listings, farmer reputation views, or order-messaging (`OrderMessageOut`).
- **Consent & Preferences**: Users can record versioned policy consents (`POST /api/v1/privacy/consent`) and opt in/out of optional notification categories (`orders`, `payments`, `delivery`, `farmtrust`, `subscriptions`, `support`) and channels (`push`, `email`, `sms`).

## 2. Draft Terms of Service Key Principles
- **Consumer Control**: No silent substitution, price increase, farmer change, or unapproved split delivery.
- **FarmTrust Transparency**: Verification applies to a specific product lot; payment of a lab check fee does not guarantee approval.
- **AI Crop Doctor Disclaimer**: Crop Doctor outputs are advisory only and never replace a qualified agronomist or KVK inspection.

## 3. Data Retention Schedule
| Data Category | Retention Policy | Auto-Delete? |
| :--- | :--- | :--- |
| Financial Ledger & Tax Records | 8 years (statutory accounting/audit retention) | No |
| Orders & Suborders | 8 years (transaction, refund, and dispute traceability) | No |
| Audit & Security Logs | 5 years | No |
| Account Profile & Contact Info | Active lifetime; anonymized (`Deactivated User ...`, email/phone cleared) upon Owner-approved deletion | Manual Owner review |
| Notifications & Support Tickets | 3 years after resolution | No |

## 4. Security Controls
- **In Transit**: HTTPS/TLS enforced on Render (`https://krishiconnect-api-cgks.onrender.com`) and Neon PostgreSQL (`sslmode=require`).
- **At Rest**: Neon PostgreSQL encrypted storage; passwords hashed using secure salt/PBKDF2/bcrypt; JWT signing `SECRET_KEY` validated at startup in production.
- **Uploads & Downloads**: Magic-byte verification, 5 MB limit, regex filename validation, and DB persistence (`product_images`).
- **Auditability**: Administrative actions, privacy consents, deletion reviews, financial settings changes, and order messages are logged in `audit_logs`.

## 5. Indian Regulatory Checklist (For Qualified Legal Review)
- **Digital Personal Data Protection (DPDP) Act, 2023**: Consent notice clarity, grievance redressal officer details, data principal rights (access, correction, erasure subject to statutory retention).
- **Consumer Protection (E-Commerce) Rules, 2020**: Seller identity display, grievance officer, transparent pricing & refund timelines.
- **Payment & Tax Compliance**: RBI payment aggregator rules (currently sandbox only; do not enable live payments until certified gateway + KYC are complete) and GST invoicing rules.
