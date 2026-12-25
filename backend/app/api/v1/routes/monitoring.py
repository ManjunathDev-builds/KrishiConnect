from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field

from app.services.monitoring import record_frontend_error

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


class ClientErrorReportIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    screen: str = Field(default="unknown", max_length=120)
    platform: str = Field(default="unknown", max_length=40)
    app_version: str = Field(default="1.0.0", max_length=40)


@router.post("/client-error", status_code=status.HTTP_202_ACCEPTED)
def report_client_error(payload: ClientErrorReportIn, request: Request):
    """Capture sanitized frontend/Android crash reports without storing PII or tokens."""
    req_id = getattr(request.state, "request_id", None)
    entry = record_frontend_error(
        message=payload.message,
        screen=payload.screen,
        platform=payload.platform,
        app_version=payload.app_version,
        request_id=req_id,
    )
    return {"accepted": True, "report_id": entry["id"]}
