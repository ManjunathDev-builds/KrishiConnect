# KrishiConnect Dependency Security Status Report

- **Report Date**: 2026-12-26
- **Branch**: `dev/final-verification-prep` (local `frontend/package.json` and `frontend/package-lock.json` updated with `query-string` removal; not yet committed/deployed to staging or production)
- **Overall Status**: **Accept with Documented Conditions** *(Not vulnerability-free: `1` high runtime advisory in `zod` and `20` moderate build/test tooling advisories remain on the frontend.)*

---

## 1. Frontend Dependency Status (`npm audit --omit=dev`)

- **Current Audit Totals**: `21` advisories (`0` critical, `1` high, `20` moderate, `0` low) — reduced from `23` (`3` high, `20` moderate) after removing the unused `query-string` direct dependency.
- **Expo SDK**: `~58.1.5` unchanged.
- **Verification**: `npx tsc --noEmit` (`0` errors), `npm test -- --runInBand` (`16/16` passed), `npx expo export --platform web` (passed, `1029` modules).

### A. Runtime Dependencies (`1` High, `0` Moderate, `0` Critical)
- **Package**: `zod` (installed `3.25.76`, range `<4.6.6`)
- **Advisory ID**: `GHSA-mrhx-c7xc-m3w5` (CWE-770, CVSS `7.5`) — *"Zod can exhaust memory while validating oversized constrained collections"*
- **Disposition**: **Temporarily Accepted for Current Expo SDK 58 Release**
- **Rationale**:
  1. `zod` is used **client-side only** across 11 React Hook Form screens for small scalar/enum form inputs, not untrusted server payloads or oversized constrained collections.
  2. No `3.x` patch exists (`fixAvailable` is `zod@4.6.7`, `isSemVerMajor: true`), and `@hookform/resolvers@3.10.0` targets Zod v3.
- **Future Remediation Plan**: Schedule a dedicated PR to upgrade `zod` (`>=4.6.7`) together with a compatible `@hookform/resolvers` release and re-test all 11 forms (`tsc`, Jest, Expo web export, and Android build).

### B. Development, Build & Test Tooling (`20` Moderate — Not Shipped in Production Runtime)
- **Expo Build-Time CLI (`3` moderate entries)**: `expo` (`~58.1.5`) -> `@expo/fingerprint` -> `minimatch` (`GHSA-g3hv-75wg-m249`, `GHSA-c859-jr93-m5j4`). Runs during CLI/EAS fingerprinting only. Do **not** apply `npm audit`'s suggested downgrade to `expo@52.0.49` (breaks Expo SDK 58).
- **Jest Test Runner (`17` moderate entries)**: `jest` (`~30.5.2`) -> `@jest/*`, `babel-jest`, `babel-plugin-istanbul`, `glob` (`GHSA-3g3m-2fjr-6pw4`, `GHSA-qxr8-q827-836c`), `minimatch`, `test-exclude`. Test runner only; never bundled into web or Android APK/AAB artifacts. Do **not** downgrade `jest` to `30.4.2` (`jest-expo@~58.0.18` expects `jest@~30.5.x`).

---

## 2. Backend Dependency Status (`pip-audit 2.10.1`)

- **Current Audit Totals**: **`0` known vulnerabilities** across `64` installed packages in `backend/.venv` after upgrading development `pip` from `26.0.1` to `26.3.1` (resolving all `4` distinct `pip` advisories: `PYSEC-2026-2875`, `PYSEC-2026-2876`, `PYSEC-2026-196`, `PYSEC-2026-3721`).
- **Runtime Application Packages (`backend/requirements.txt`)**: `0` vulnerabilities across `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `pydantic`, `pydantic-settings`, `email-validator`, `pyjwt`, `python-multipart`, `psycopg`, `pytest`, and `httpx` (`requirements.txt` unchanged).
- **Audit Scope & Limitations**:
  - Reflects the local `backend/.venv` environment and OSV/PyPI advisory database at scan time (`2026-12-26`).
  - Render/CI build images use their own Python/pip base image; ensure CI/Render build environments use `pip>=26.2.0` (e.g., `python -m pip install --upgrade "pip>=26.2.0"`).

---

## 3. Recommended Release Conditions

1. Commit and test the `query-string` removal (`frontend/package.json`, `frontend/package-lock.json`) through GitHub Actions CI before merging.
2. Track the `zod` v4 + `@hookform/resolvers` upgrade as a post-release security task.
3. Monitor Expo SDK 58 patch releases and Jest/upstream advisories without forcing incompatible downgrades.
4. Keep `pip>=26.2.0` in CI/Render build environments.
