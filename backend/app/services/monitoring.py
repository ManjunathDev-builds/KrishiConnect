from __future__ import annotations

import logging
import os
import re
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.finance import FinancialLedgerEntry, LedgerEntryType
from app.models.logistics import Delivery
from app.models.order import FarmerSuborder, ParentOrder, ParentOrderStatus, SuborderStatus
from app.models.revenue import PaymentRecord

logger = logging.getLogger("krishiconnect.monitoring")

_CLIENT_ERROR_BUFFER: deque[Dict[str, Any]] = deque(maxlen=50)
_ALERT_HISTORY: deque[Dict[str, Any]] = deque(maxlen=50)

_KEY_VALUE_SECRET_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|token|authorization|api[_-]?key|database_url)\s*([:=])\s*([^\s,;\"']+)"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+91[\-\s]?)?[6-9]\d{9}\b")


def scrub_sensitive_data(text: Optional[str]) -> str:
    """Redact credentials, tokens, emails, and Indian phone numbers from logs/errors."""
    if not text:
        return ""
    scrubbed = _BEARER_RE.sub("Bearer [REDACTED]", text)
    scrubbed = _KEY_VALUE_SECRET_RE.sub(r"\1\2[REDACTED]", scrubbed)
    scrubbed = _EMAIL_RE.sub("[REDACTED_EMAIL]", scrubbed)
    scrubbed = _PHONE_RE.sub("[REDACTED_PHONE]", scrubbed)
    return scrubbed[:1000]


def record_frontend_error(
    *,
    message: str,
    screen: str = "unknown",
    platform: str = "unknown",
    app_version: str = "unknown",
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Store a sanitized frontend/Android crash or error-boundary report."""
    entry = {
        "id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "screen": scrub_sensitive_data(screen)[:120],
        "platform": scrub_sensitive_data(platform)[:40],
        "app_version": scrub_sensitive_data(app_version)[:40],
        "message": scrub_sensitive_data(message),
        "request_id": request_id,
    }
    _CLIENT_ERROR_BUFFER.appendleft(entry)
    logger.error(
        "frontend_error_reported screen=%s platform=%s message=%s",
        entry["screen"],
        entry["platform"],
        entry["message"],
    )
    return entry


def list_recent_frontend_errors(limit: int = 20) -> List[Dict[str, Any]]:
    return list(_CLIENT_ERROR_BUFFER)[: max(1, min(limit, 50))]


def clear_monitoring_buffers_for_test() -> None:
    _CLIENT_ERROR_BUFFER.clear()
    _ALERT_HISTORY.clear()


@dataclass
class AlertDispatchResult:
    id: str
    severity: str
    title: str
    message: str
    provider: str
    delivered: bool
    created_at: str


class BaseAlertProvider:
    name: str = "base"

    def send_alert(self, severity: str, title: str, message: str) -> AlertDispatchResult:
        raise NotImplementedError


class SandboxAlertProvider(BaseAlertProvider):
    name: str = "sandbox"

    def send_alert(self, severity: str, title: str, message: str) -> AlertDispatchResult:
        safe_title = scrub_sensitive_data(title)[:150]
        safe_msg = scrub_sensitive_data(message)[:500]
        result = AlertDispatchResult(
            id=str(uuid4()),
            severity=severity,
            title=safe_title,
            message=safe_msg,
            provider=self.name,
            delivered=True,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        _ALERT_HISTORY.appendleft(result.__dict__)
        logger.warning("sandbox_alert severity=%s title=%s message=%s", severity, safe_title, safe_msg)
        return result


class WebhookAlertProvider(BaseAlertProvider):
    name: str = "webhook"

    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    def send_alert(self, severity: str, title: str, message: str) -> AlertDispatchResult:
        import json
        import urllib.request

        safe_title = scrub_sensitive_data(title)[:150]
        safe_msg = scrub_sensitive_data(message)[:500]
        payload = json.dumps(
            {
                "service": "krishiconnect-api",
                "severity": severity,
                "title": safe_title,
                "message": safe_msg,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ).encode("utf-8")
        delivered = False
        try:
            req = urllib.request.Request(
                self.webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                delivered = 200 <= resp.status < 300
        except Exception as exc:
            logger.error("webhook_alert_failed err=%s", scrub_sensitive_data(str(exc)))
            delivered = False

        result = AlertDispatchResult(
            id=str(uuid4()),
            severity=severity,
            title=safe_title,
            message=safe_msg,
            provider=self.name,
            delivered=delivered,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        _ALERT_HISTORY.appendleft(result.__dict__)
        return result


def get_alert_provider() -> BaseAlertProvider:
    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if webhook_url:
        return WebhookAlertProvider(webhook_url)
    return SandboxAlertProvider()


def list_recent_alerts(limit: int = 20) -> List[Dict[str, Any]]:
    return list(_ALERT_HISTORY)[: max(1, min(limit, 50))]


def collect_business_health_signals(db: Session) -> Dict[str, Any]:
    """Inspect real database records for failed/stuck orders, payments, deliveries, and ledger drift."""
    now = datetime.now(timezone.utc)
    stuck_cutoff = now - timedelta(hours=48)

    failed_deliveries = int(
        db.query(func.count(Delivery.id)).filter(Delivery.stage == "failed").scalar() or 0
    )
    stuck_deliveries = int(
        db.query(func.count(Delivery.id))
        .filter(
            Delivery.stage.notin_(["delivered", "failed"]),
            Delivery.updated_at < stuck_cutoff,
        )
        .scalar()
        or 0
    )
    failed_payments = int(
        db.query(func.count(PaymentRecord.id)).filter(PaymentRecord.status == "failed").scalar() or 0
    )
    cancelled_or_rejected_orders = int(
        db.query(func.count(ParentOrder.id))
        .filter(ParentOrder.status.in_([ParentOrderStatus.CANCELLED.value, ParentOrderStatus.REJECTED.value]))
        .scalar()
        or 0
    )
    refunded_orders = int(
        db.query(func.count(ParentOrder.id)).filter(ParentOrder.refunded_amount > 0).scalar() or 0
    )

    suborder_comm_sum = Decimal(
        str(
            db.query(func.coalesce(func.sum(FarmerSuborder.commission_amount), 0.0))
            .filter(FarmerSuborder.status == SuborderStatus.DELIVERED.value)
            .scalar()
            or 0.0
        )
    )
    ledger_comm_gross = Decimal(
        str(
            db.query(func.coalesce(func.sum(FinancialLedgerEntry.amount_inr), 0))
            .filter(FinancialLedgerEntry.entry_type == LedgerEntryType.FARMER_COMMISSION.value)
            .scalar()
            or 0
        )
    )
    ledger_comm_rev = Decimal(
        str(
            db.query(func.coalesce(func.sum(FinancialLedgerEntry.amount_inr), 0))
            .filter(FinancialLedgerEntry.entry_type == LedgerEntryType.COMMISSION_REVERSAL.value)
            .scalar()
            or 0
        )
    )
    net_ledger_comm = max(Decimal("0.00"), ledger_comm_gross - ledger_comm_rev)
    ledger_discrepancy = abs(suborder_comm_sum - net_ledger_comm)
    has_ledger_discrepancy = ledger_discrepancy > Decimal("1.00")

    anomalies: List[str] = []
    if failed_deliveries > 0:
        anomalies.append(f"{failed_deliveries} failed delivery(ies) require reassignment or refund review.")
    if stuck_deliveries > 0:
        anomalies.append(f"{stuck_deliveries} delivery(ies) have not updated in over 48 hours.")
    if failed_payments > 0:
        anomalies.append(f"{failed_payments} failed payment attempt(s) recorded.")
    if has_ledger_discrepancy:
        anomalies.append(
            f"Ledger commission discrepancy of INR {ledger_discrepancy:.2f} detected; manual audit advised."
        )

    return {
        "failed_deliveries": failed_deliveries,
        "stuck_deliveries": stuck_deliveries,
        "failed_payments": failed_payments,
        "cancelled_or_rejected_orders": cancelled_or_rejected_orders,
        "refunded_orders": refunded_orders,
        "ledger_discrepancy_inr": float(round(ledger_discrepancy, 2)),
        "has_ledger_discrepancy": has_ledger_discrepancy,
        "anomalies": anomalies,
    }


def get_integration_status() -> List[Dict[str, str]]:
    """Report honest configuration status of external services without exposing credentials."""
    settings = get_settings()
    ai_configured = bool(settings.AI_API_KEY) and settings.AI_PROVIDER != "local"
    payment_configured = bool(os.getenv("RAZORPAY_KEY_ID") and os.getenv("RAZORPAY_KEY_SECRET"))
    sms_configured = bool(os.getenv("TWILIO_ACCOUNT_SID") or os.getenv("MSG91_AUTH_KEY"))
    email_configured = bool(os.getenv("SMTP_HOST") or os.getenv("SENDGRID_API_KEY"))
    maps_configured = bool(os.getenv("GOOGLE_MAPS_API_KEY") or os.getenv("OSRM_BASE_URL"))
    alert_webhook_configured = bool(os.getenv("ALERT_WEBHOOK_URL"))

    return [
        {
            "service": "database",
            "status": "configured",
            "detail": "PostgreSQL/SQLAlchemy active",
        },
        {
            "service": "payments",
            "status": "configured" if payment_configured else "sandbox",
            "detail": "Live gateway configured" if payment_configured else "Sandbox payment provider active",
        },
        {
            "service": "ai_crop_doctor",
            "status": "configured" if ai_configured else "sandbox",
            "detail": f"Provider: {settings.AI_PROVIDER}" if ai_configured else "Local heuristic fallback (no external AI key)",
        },
        {
            "service": "routing_maps",
            "status": "configured" if maps_configured else "sandbox",
            "detail": "External routing configured" if maps_configured else "Road-estimate fallback (no Maps API key)",
        },
        {
            "service": "email_sms_notifications",
            "status": "configured" if (sms_configured or email_configured) else "sandbox",
            "detail": "External messaging configured" if (sms_configured or email_configured) else "In-app + sandbox adapter only",
        },
        {
            "service": "alert_delivery",
            "status": "configured" if alert_webhook_configured else "sandbox",
            "detail": "Webhook alert provider active" if alert_webhook_configured else "Sandbox alert log (ALERT_WEBHOOK_URL unset)",
        },
    ]
