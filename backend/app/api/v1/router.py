from fastapi import APIRouter, Depends
from app.api.v1.access_dependency import require_access
from app.api.v1.endpoints import apps, contracts, sync, dashboard, settings, integrations, connectors, reclamation, app_activity, app_details, payments, app_icons, analytics, assistant, categories, zylo, discovery, health, access

api_router = APIRouter(dependencies=[Depends(require_access)])        # who is asking, and may they: runs before every route below
api_router.include_router(apps.router)
api_router.include_router(contracts.router)
api_router.include_router(sync.router)
api_router.include_router(dashboard.router)
api_router.include_router(settings.router)
api_router.include_router(integrations.router)
api_router.include_router(connectors.router)
api_router.include_router(reclamation.router)
api_router.include_router(app_activity.router)
api_router.include_router(app_details.router)
api_router.include_router(app_details.roster_router)
api_router.include_router(payments.router)
api_router.include_router(app_icons.router)
api_router.include_router(analytics.router)
api_router.include_router(assistant.router)
api_router.include_router(categories.router)
api_router.include_router(zylo.router)
api_router.include_router(discovery.router)
api_router.include_router(health.router)
api_router.include_router(access.router)
