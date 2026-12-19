from fastapi import APIRouter

from app.api.v1 import assessment, health, indicators, narrative, risk

# Aggregate router for all v1 endpoints.
v1_router = APIRouter()
v1_router.include_router(health.router)
v1_router.include_router(risk.model_router)  # GET /api/v1/model/info
v1_router.include_router(risk.risk_router)  # /api/v1/risk/health, /predict, /predict/batch
v1_router.include_router(indicators.router)  # /api/v1/indicators/...
v1_router.include_router(assessment.router)  # /api/v1/assessment/health, /farm, /farm/batch, /{id}
v1_router.include_router(narrative.router)  # /api/v1/narrative/health, /brief, /draft-comment, ...
