"""Top-level API v1 router."""

from fastapi import APIRouter

from app.api.routes.clean import router as clean_router
from app.api.routes.compare import router as compare_router
from app.api.routes.forensics import router as forensics_router
from app.api.routes.health import router as health_router
from app.api.routes.inspect import router as inspect_router
from app.api.routes.provenance import router as provenance_router
from app.api.routes.reports import router as reports_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(inspect_router)
api_router.include_router(clean_router)
api_router.include_router(compare_router)
api_router.include_router(provenance_router)
api_router.include_router(forensics_router)
api_router.include_router(reports_router)
