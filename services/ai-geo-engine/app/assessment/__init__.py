"""Integrated farm risk assessment (Phase 5).

``service.FarmAssessmentService`` chains the Phase 4 indicator engine and the Phase 3 risk model
service: parcel -> indicators -> model-input compatibility checks -> prediction -> SHAP explanation.
It calls both components' existing public methods and never re-implements their calculations.
"""
