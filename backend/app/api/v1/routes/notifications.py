from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.support import DevicePushToken, NotificationPreference
from app.models.user import User

router = APIRouter(prefix="/notifications", tags=["Notifications & Preferences"])


class NotificationPreferencesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    orders_enabled: bool = True
    payments_enabled: bool = True
    delivery_enabled: bool = True
    farmtrust_enabled: bool = True
    subscriptions_enabled: bool = True
    support_enabled: bool = True
    push_enabled: bool = True
    email_enabled: bool = False
    sms_enabled: bool = False


class NotificationPreferencesUpdate(NotificationPreferencesOut):
    pass


class PushTokenRegisterRequest(BaseModel):
    expo_push_token: str = Field(min_length=10, max_length=200)
    platform: Literal["android", "ios", "web"] = "android"


@router.get("/preferences", response_model=NotificationPreferencesOut)
def get_my_notification_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesOut:
    prefs = db.get(NotificationPreference, current_user.id)
    if not prefs:
        return NotificationPreferencesOut()
    return NotificationPreferencesOut.model_validate(prefs)


@router.put("/preferences", response_model=NotificationPreferencesOut)
def update_my_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesOut:
    prefs = db.get(NotificationPreference, current_user.id)
    if not prefs:
        prefs = NotificationPreference(user_id=current_user.id, **payload.model_dump())
    else:
        for k, v in payload.model_dump().items():
            setattr(prefs, k, v)
    db.add(prefs)
    db.commit()
    db.refresh(prefs)
    return NotificationPreferencesOut.model_validate(prefs)


@router.post("/push-tokens", status_code=status.HTTP_201_CREATED)
def register_push_token(
    payload: PushTokenRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tok_str = payload.expo_push_token.strip()
    if not tok_str.startswith("ExponentPushToken["):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Expo push token format.",
        )
    existing = db.query(DevicePushToken).filter(DevicePushToken.expo_push_token == tok_str).first()
    if existing:
        existing.user_id = current_user.id
        existing.platform = payload.platform
        existing.is_active = True
        db.add(existing)
        db.commit()
        return {"id": existing.id, "is_active": True}

    row = DevicePushToken(
        user_id=current_user.id,
        expo_push_token=tok_str,
        platform=payload.platform,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "is_active": True}


@router.delete("/push-tokens")
def deactivate_push_tokens(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(DevicePushToken).filter(DevicePushToken.user_id == current_user.id).update({"is_active": False})
    db.commit()
    return {"deactivated": True}
