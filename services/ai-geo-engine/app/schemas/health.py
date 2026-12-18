from pydantic import BaseModel


class RootResponse(BaseModel):
    name: str
    version: str
    description: str
    environment: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
