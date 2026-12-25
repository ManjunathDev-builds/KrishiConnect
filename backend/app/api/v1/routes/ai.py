from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.user import User
from app.services.ai_crop_doctor import CropDoctorQuery, CropDoctorResponse, get_ai_provider

router = APIRouter(prefix="/ai", tags=["AI Crop Doctor"])


@router.post("/crop-doctor", response_model=CropDoctorResponse)
def ask_crop_doctor(
    payload: CropDoctorQuery,
    _: User = Depends(get_current_user),
) -> CropDoctorResponse:
    provider = get_ai_provider()
    return provider.analyze(payload)
