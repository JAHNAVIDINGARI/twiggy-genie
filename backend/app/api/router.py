"""The one place where API routers are registered."""

from fastapi import APIRouter

from app.api.accounts import router as accounts_router
from app.api.admin import router as admin_router
from app.api.chat import router as chat_router
from app.api.commerce import router as commerce_router
from app.api.extras import router as extras_router
from app.api.health import router as health_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(accounts_router)
api_router.include_router(commerce_router)
api_router.include_router(chat_router)
api_router.include_router(extras_router)
api_router.include_router(admin_router)
