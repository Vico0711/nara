from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .ollama_client import (
    OllamaError,
    OllamaTimeoutError,
    ollama_client,
)
from .schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    OllamaStatusResponse,
)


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
    allow_methods=["GET", "POST"],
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


@app.get("/ollama/status", response_model=OllamaStatusResponse)
async def ollama_status() -> OllamaStatusResponse:
    return await ollama_client.get_status()


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        return await ollama_client.chat(request.messages)
    except OllamaTimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OllamaError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error