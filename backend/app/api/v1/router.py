from fastapi import APIRouter

from app.api.v1.routes import (
    ai,
    analytics,
    auth,
    business,
    categories,
    consumer,
    farmer,
    farmtrust,
    logistics,
    marketplace,
    matching,
    monitoring,
    notifications,
    orders,
    owner,
    premium,
    privacy,
    reviews,
    support,
    uploads,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(categories.router)
api_router.include_router(farmer.router)
api_router.include_router(marketplace.router)
api_router.include_router(consumer.router)
api_router.include_router(business.router)
api_router.include_router(matching.router)
api_router.include_router(orders.router)
api_router.include_router(logistics.router)
api_router.include_router(farmtrust.router)
api_router.include_router(ai.router)
api_router.include_router(premium.router)
api_router.include_router(reviews.router)
api_router.include_router(support.router)
api_router.include_router(uploads.router)
api_router.include_router(users.router)
api_router.include_router(owner.router)
api_router.include_router(analytics.router)
api_router.include_router(notifications.router)
api_router.include_router(privacy.router)
api_router.include_router(monitoring.router)
