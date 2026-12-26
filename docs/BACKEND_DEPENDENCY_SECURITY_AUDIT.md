# KrishiConnect Backend Dependency Security Audit

- **Audit Date**: 2026-12-26
- **Tool**: `pip-audit 2.10.1` (installed in development `backend/.venv` only; `backend/requirements.txt` unchanged)
- **Scope**: `64` installed packages in `backend/.venv` (covering all dependencies in `backend/requirements.txt`)
- **Result**: **PASS (Runtime Stack)** — `0` vulnerabilities in runtime application packages (`fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `pydantic`, `pydantic-settings`, `email-validator`, `pyjwt`, `python-multipart`, `psycopg`, `pytest`, `httpx`). `1` build-tool package (`pip 26.0.1`) has `8` OSV entries (`4` distinct advisories).
- **Follow-Up Status**: Dev `backend/.venv` `pip` was subsequently upgraded to `26.3.1` (`0` `pip-audit` vulnerabilities); see [DEPENDENCY_SECURITY_STATUS.md](./DEPENDENCY_SECURITY_STATUS.md).

---

## 1. Summary of Findings

- **Total Packages Scanned**: `64`
- **Vulnerable Packages**: `1` (`pip 26.0.1`)
- **Total Vulnerability Entries Reported**: `8` (`4` distinct PYSEC/CVE advisories, each duplicated across PyPI/OSV records)
- **Severity Breakdown**: `pip-audit` JSON output does not include CVSS severity ratings. All `4` advisories affect `pip` during package installation/wheel handling from untrusted indexes, not runtime HTTP request handling.

---

## 2. Affected Package & Advisories

| Package | Installed Version | Advisory ID | Aliases | Fix Version(s) |
| --- | --- | --- | --- | --- |
| `pip` | `26.0.1` | `PYSEC-2026-2875` | `CVE-2026-3219`, `GHSA-58qw-9mgm-455v` | `26.1` |
| `pip` | `26.0.1` | `PYSEC-2026-2876` | `CVE-2026-6357`, `GHSA-jp4c-xjxw-mgf9` | `26.1` |
| `pip` | `26.0.1` | `PYSEC-2026-196` | `CVE-2026-8643`, `GHSA-wf93-45jw-7689` | `26.1.2` |
| `pip` | `26.0.1` | `PYSEC-2026-3721` | `CVE-2026-13346`, `GHSA-qwm4-qh6w-59xr` | `26.2`, `26.2.0` |

*(Each advisory appeared twice in `pip-audit --format json` output, totaling `8` entries.)*

---

## 3. Recommended Safe Updates & Compatibility Risk

- **Recommended Update**: Upgrade `pip` to `>=26.2.0` in local dev, CI, and Render build commands (`python -m pip install --upgrade "pip>=26.2.0"`).
- **Compatibility Risk with Expo / FastAPI Stack**: **None** — `pip` is an installer/build tool only and does not alter runtime APIs, FastAPI/SQLAlchemy/Pydantic behavior, or Expo frontend compatibility.
- **No Automatic Upgrades Applied**: Per audit rules, no packages in `backend/.venv` or `backend/requirements.txt` were upgraded.
