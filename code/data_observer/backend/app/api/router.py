from fastapi import APIRouter

from app.api.routes import analysis, health, map_data, tiles

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router, tags=["health"])
api_router.include_router(tiles.router, tags=["tiles"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(map_data.router, tags=["map-data"])
