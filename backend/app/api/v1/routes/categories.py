from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.seed import seed_default_categories
from app.db.session import get_db
from app.models.product import ProductCategory
from app.schemas.farmer import ProductCategoryOut

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=List[ProductCategoryOut])
def list_categories(db: Session = Depends(get_db)) -> List[ProductCategoryOut]:
    seed_default_categories(db)
    categories = (
        db.query(ProductCategory)
        .filter(ProductCategory.is_active.is_(True))
        .order_by(ProductCategory.name_en.asc())
        .all()
    )
    return [ProductCategoryOut.model_validate(c) for c in categories]
