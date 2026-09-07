from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


class HealthResponse(BaseModel):
    service: str
    display_name: str
    version: str
    status: Literal["online"]
    timestamp: datetime


app = FastAPI(
    title="NARA Core",
    description="Núcleo local del asistente personal NARA.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "tauri://localhost",
        "http://tauri.localhost",
    ],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        service="nara-core",
        display_name="NARA",
        version="0.1.0",
        status="online",
        timestamp=datetime.now(timezone.utc),
    )