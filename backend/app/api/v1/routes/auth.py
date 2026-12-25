import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.rate_limit import enforce_auth_rate_limit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.user import (
    AccountStatus,
    BusinessProfile,
    ConsumerProfile,
    FarmerProfile,
    LogisticsPartnerProfile,
    PUBLIC_REGISTRATION_ROLES,
    User,
    UserRole,
)
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _create_role_profile(db: Session, user: User) -> None:
    if user.role == UserRole.FARMER.value:
        db.add(FarmerProfile(user_id=user.id, district=user.district))
    elif user.role == UserRole.CONSUMER.value:
        db.add(ConsumerProfile(user_id=user.id))
    elif user.role == UserRole.BUSINESS.value:
        db.add(BusinessProfile(user_id=user.id))
    elif user.role == UserRole.LOGISTICS.value:
        db.add(LogisticsPartnerProfile(user_id=user.id, service_area_district=user.district))


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    role_enum = UserRole(payload.role)
    if role_enum not in PUBLIC_REGISTRATION_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Selected role cannot be self-registered.",
        )

    normalized_email = payload.email.lower().strip() if payload.email else None
    normalized_phone = payload.phone.strip() if payload.phone else None

    if normalized_email:
        existing_email = db.query(User).filter(User.email == normalized_email).first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

    if normalized_phone:
        existing_phone = db.query(User).filter(User.phone == normalized_phone).first()
        if existing_phone:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this phone number already exists.",
            )

    user = User(
        full_name=payload.full_name.strip(),
        email=normalized_email,
        phone=normalized_phone,
        password_hash=hash_password(payload.password),
        role=role_enum.value,
        status=AccountStatus.ACTIVE.value,
        preferred_language=payload.preferred_language,
        district=payload.district.strip() if payload.district else None,
        state=payload.state.strip(),
        is_verified=False,
    )
    db.add(user)
    db.flush()
    _create_role_profile(db, user)
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=create_access_token(user.id, user.role),
        refresh_token=create_refresh_token(user.id, user.role),
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    identifier = payload.identifier.strip()
    user = (
        db.query(User)
        .filter(or_(User.email == identifier.lower(), User.phone == identifier))
        .first()
    )

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/phone or password.",
        )

    if user.status == AccountStatus.SUSPENDED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been suspended. Contact support.",
        )

    return TokenResponse(
        access_token=create_access_token(user.id, user.role),
        refresh_token=create_refresh_token(user.id, user.role),
        user=UserPublic.model_validate(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        decoded = decode_token(payload.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        )

    if decoded.get("type") != "refresh" or not decoded.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    user = db.get(User, decoded["sub"])
    if not user or user.status == AccountStatus.SUSPENDED.value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable.",
        )

    return TokenResponse(
        access_token=create_access_token(user.id, user.role),
        refresh_token=create_refresh_token(user.id, user.role),
        user=UserPublic.model_validate(user),
    )
