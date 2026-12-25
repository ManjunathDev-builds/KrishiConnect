from sqlalchemy.orm import Session

from app.models.logistics import CollectionCentre
from app.models.product import ProductCategory

DEFAULT_CATEGORIES = [
    {"slug": "vegetables", "name_en": "Vegetables", "name_kn": "ತರಕಾರಿಗಳು", "name_hi": "सब्ज़ियाँ"},
    {"slug": "fruits", "name_en": "Fruits", "name_kn": "ಹಣ್ಣುಗಳು", "name_hi": "फल"},
    {"slug": "grains", "name_en": "Grains & Cereals", "name_kn": "ಧಾನ್ಯಗಳು", "name_hi": "अनाज"},
    {"slug": "pulses", "name_en": "Pulses & Lentils", "name_kn": "ಬೇಳೆಕಾಳುಗಳು", "name_hi": "दालें"},
    {"slug": "dairy", "name_en": "Dairy", "name_kn": "ಹಾಲಿನ ಉತ್ಪನ್ನಗಳು", "name_hi": "डेयरी"},
    {"slug": "spices", "name_en": "Spices & Herbs", "name_kn": "ಮಸಾಲೆ ಪದಾರ್ಥಗಳು", "name_hi": "मसाले"},
    {"slug": "other", "name_en": "Other Produce", "name_kn": "ಇತರ ಕೃಷಿ ಉತ್ಪನ್ನಗಳು", "name_hi": "अन्य उत्पाद"},
]

DEFAULT_COLLECTION_CENTRES = [
    {
        "name": "Mandya Village Collection Centre",
        "village_or_town": "Srirangapatna",
        "district": "Mandya",
        "storage_capacity_kg": 8000.0,
        "is_regional_hub": False,
    },
    {
        "name": "Hassan Collection Point",
        "village_or_town": "Hassan",
        "district": "Hassan",
        "storage_capacity_kg": 6000.0,
        "is_regional_hub": False,
    },
    {
        "name": "Mysuru Regional Distribution Hub",
        "village_or_town": "Mysuru",
        "district": "Mysuru",
        "storage_capacity_kg": 25000.0,
        "is_regional_hub": True,
    },
    {
        "name": "Bengaluru Central Hub",
        "village_or_town": "Yeshwanthpur",
        "district": "Bengaluru",
        "storage_capacity_kg": 50000.0,
        "is_regional_hub": True,
    },
]


def seed_default_categories(db: Session) -> None:
    existing_slugs = {row[0] for row in db.query(ProductCategory.slug).all()}
    added = False
    for cat in DEFAULT_CATEGORIES:
        if cat["slug"] not in existing_slugs:
            db.add(ProductCategory(**cat))
            added = True
    if added:
        db.commit()


def seed_default_centres(db: Session) -> None:
    existing_names = {row[0] for row in db.query(CollectionCentre.name).all()}
    added = False
    for centre in DEFAULT_COLLECTION_CENTRES:
        if centre["name"] not in existing_names:
            db.add(CollectionCentre(**centre))
            added = True
    if added:
        db.commit()
