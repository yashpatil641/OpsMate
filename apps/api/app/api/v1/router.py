from fastapi import APIRouter

from app.api.v1 import (
    auth,
    conversations,
    credentials,
    documents,
    logs,
    orgs,
    overview,
    services,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(orgs.router)
api_router.include_router(services.router)
api_router.include_router(logs.router)
api_router.include_router(documents.router)
api_router.include_router(conversations.router)
api_router.include_router(credentials.router)
api_router.include_router(overview.router)
