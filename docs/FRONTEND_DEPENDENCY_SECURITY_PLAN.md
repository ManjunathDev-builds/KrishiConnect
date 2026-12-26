# KrishiConnect Frontend Dependency Security Remediation Plan

- **Audit Date**: 2026-12-26
- **Command**: `npm audit --omit=dev --json` (in `frontend/`)
- **Total Advisories**: `23` (`3` high, `20` moderate, `0` critical, `0` low)
- **Status**: **Plan Ready — Awaiting Approval** (`package.json` and `package-lock.json` NOT modified yet; do NOT run `npm audit fix --force`).
- **Follow-Up Status**: Step 1 (`npm uninstall query-string`) was subsequently approved and committed (`f70cd79`), reducing advisories to `21` (`1` high `zod`, `20` moderate tooling); see [DEPENDENCY_SECURITY_STATUS.md](./DEPENDENCY_SECURITY_STATUS.md).

---

## 1. Root-Cause Breakdown (23 Advisories -> 4 Root Causes)

| Priority | Root Package | Direct / Transitive | Severity | Advisories & Fixed Version | Runtime Exploitability & Expo SDK 58 Compatibility |
| --- | --- | --- | --- | --- | --- |
| **P1 (Safest Immediate Win)** | `query-string` (`^7.1.3`) -> `decode-uri-component` (`<=0.5.0`) | **Direct** (`dependencies`) -> Transitive | **High** (2 entries: `query-string`, `decode-uri-component`) | `GHSA-qr28-fpjm-wq7f` (high), `GHSA-vcc3-ghjq-m6fr` (moderate). Fix: `query-string@10.0.1` (major) | **Not imported anywhere** in `frontend/app`, `components`, `lib`, or `__tests__`. Removing unused `query-string` (or upgrading to `^10.0.1` if needed by a peer) has **zero** Expo SDK 58 / React Native compatibility risk. |
| **P2 (Evaluate Carefully)** | `zod` (`^3.24.1`) | **Direct** (`dependencies`) | **High** (1 entry) | `GHSA-mrhx-c7xc-m3w5` (memory exhaustion on oversized constrained collections, `<4.6.6`). Fix: `zod@4.6.7` (major) | Used client-side across 11 form screens via `@hookform/resolvers/zod` (`^3.9.1`). **High compatibility risk**: `@hookform/resolvers@3.x` targets Zod v3; upgrading `zod` to `4.x` is a breaking major change requiring `@hookform/resolvers` upgrade and full form/typecheck/Jest regression testing. Low real-world exploitability in client-side form inputs. |
| **P3 (Do Not Downgrade Expo)** | `expo` (`~58.1.5`) -> `@expo/fingerprint` -> `minimatch` | **Direct** (`expo`) -> Transitive | **Moderate** (3 entries: `expo`, `@expo/fingerprint`, `minimatch`) | `GHSA-g3hv-75wg-m249`, `GHSA-c859-jr93-m5j4`. `npm audit` suggests `expo@52.0.49` (major downgrade!) | **Build-time CLI tooling only** (not bundled into Android/Web runtime). Downgrading to `expo@52.0.49` would **break Expo SDK 58 / Expo Go compatibility**. Wait for Expo SDK 58 patch or use scoped `overrides` only if verified by `expo-doctor`. |
| **P3 (Test Tooling Only)** | `jest` (`~30.5.2`) -> `@jest/*`, `babel-jest`, `glob`, `minimatch`, `test-exclude`, etc. | **Direct** (`devDependencies`, flagged in lockfile tree) -> Transitive | **Moderate** (17 entries) | `GHSA-3g3m-2fjr-6pw4`, `GHSA-qxr8-q827-836c`, `minimatch` advisories. `npm audit` suggests `jest@30.4.2` (downgrade) | **Test runner only** — never shipped in production web or Android APK/AAB bundles. Zero runtime risk; `jest-expo@~58.0.18` expects `jest@~30.5.x`. |

---

## 2. Smallest Safe Remediation Plan (Upon Approval)

1. **Step 1 (Zero-Risk High-Severity Fix)**:
   - Remove unused direct dependency `query-string` (`npm uninstall query-string`), or upgrade to `query-string@^10.0.1` if any transitive dependency requires it.
   - Expected impact: eliminates `2` of the `3` high advisories (`query-string` + `decode-uri-component`) with zero code changes.
2. **Step 2 (Controlled `zod` v4 Evaluation — Optional / Separate PR)**:
   - Only if required by security policy: test upgrading `zod@^4.6.7` + compatible `@hookform/resolvers` in an isolated branch, then run `npm run typecheck`, `npm test -- --watchAll=false --ci`, `npx expo-doctor`, and `npx expo export --platform web`.
3. **Step 3 (Do NOT Touch `expo@~58.1.5` or `jest@~30.5.2`)**:
   - Keep Expo SDK 58 pinned (`npx expo install --check` / `expo-doctor` `20/20` clean); neither `@expo/fingerprint` nor `jest` executes in production user runtime.

---

## 3. Verification Commands After Any Approved Change
```powershell
cd frontend
npm audit --omit=dev
npm run typecheck
npm test -- --watchAll=false --ci
npx --yes expo-doctor
npx --yes expo install --check
```
