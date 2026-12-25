import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.product import ProductImage
from app.models.user import User, UserRole

router = APIRouter(prefix="/uploads", tags=["Uploads"])

UPLOAD_DIR = Path(__file__).resolve().parents[4] / "uploads" / "products"
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
SAFE_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp)$")

ALLOWED_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _detect_image_ext(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class ImageUploadOut(BaseModel):
    filename: str
    url: str
    size_bytes: int


@router.post("/product-image", response_model=ImageUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_product_image(
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(UserRole.FARMER.value, UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> ImageUploadOut:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_MIME_TO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed: JPEG, PNG, WebP.",
        )

    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Image exceeds maximum allowed size of 5 MB.",
        )

    detected_ext = _detect_image_ext(data)
    if not detected_ext:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content is not a valid JPEG, PNG, or WebP image.",
        )

    ext_to_mime = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    filename = f"{uuid.uuid4().hex}.{detected_ext}"
    db_image = ProductImage(
        filename=filename,
        content_type=ext_to_mime[detected_ext],
        data=data,
        size_bytes=len(data),
        uploader_id=current_user.id,
    )
    db.add(db_image)
    db.commit()

    return ImageUploadOut(
        filename=filename,
        url=f"/api/v1/uploads/products/{filename}",
        size_bytes=len(data),
    )


@router.get("/products/{filename}")
def get_product_image(filename: str, db: Session = Depends(get_db)):
    if not SAFE_FILENAME_RE.match(filename):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")
    db_image = db.query(ProductImage).filter(ProductImage.filename == filename).first()
    if db_image:
        return Response(content=db_image.data, media_type=db_image.content_type)
    path = UPLOAD_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    return FileResponse(path)
