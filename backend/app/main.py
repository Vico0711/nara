from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .tools.contracts import ToolCallProposal, ToolContract
from .tools.registry import tool_registry
from .tools.builtin import register_builtin_tools
from .tools.runtime import (
    ToolConfirmationNotFoundError,
    ToolRunResult,
    tool_runtime,
)
from .supervisor import ToolSupervisionResult, tool_supervisor
from .conversation_orchestrator import conversation_orchestrator

from uuid import UUID

from .config import ALLOWED_ORIGINS, APP_VERSION

from .auth import (
    require_session_token,
    session_token_manager,
)

from .database import (
    get_database_status,
    initialize_database,
    record_audit_event,
)
from .ollama_client import (
    OllamaError,
    OllamaTimeoutError,
    ollama_client,
)
from .schemas import (
    ChatRequest,
    ChatResponse,
    DatabaseStatusResponse,
    HealthResponse,
    OllamaStatusResponse,
    ToolConfirmationRequest,
)

register_builtin_tools()

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    session_token_manager.start_session()

    try:
        record_audit_event(
            event_type="core.started",
            outcome="success",
            source="nara-core",
            details={"version": APP_VERSION},
        )

        yield
    finally:
        try:
            record_audit_event(
                event_type="core.stopped",
                outcome="success",
                source="nara-core",
                details={"version": APP_VERSION},
            )
        finally:
            session_token_manager.stop_session()


app = FastAPI(
    title="NARA Core",
    description="Núcleo local del asistente personal NARA.",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(ALLOWED_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Accept",
        "Content-Type",
        "X-NARA-Session",
    ],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        service="nara-core",
        display_name="NARA",
        version=APP_VERSION,
        status="online",
        timestamp=datetime.now(timezone.utc),
    )


@app.get(
    "/database/status",
    response_model=DatabaseStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def database_status() -> DatabaseStatusResponse:
    schema_version, audit_event_count = get_database_status()

    return DatabaseStatusResponse(
        service="sqlite",
        online=True,
        schema_version=schema_version,
        audit_event_count=audit_event_count,
        location="local_app_data",
    )


@app.get(
    "/ollama/status",
    response_model=OllamaStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def ollama_status() -> OllamaStatusResponse:
    return await ollama_client.get_status()

@app.get(
    "/tools/contracts",
    response_model=list[ToolContract],
    dependencies=[Depends(require_session_token)],
)
async def list_tool_contracts() -> list[ToolContract]:
    return tool_registry.list_contracts()

@app.post(
    "/tools/supervise",
    response_model=ToolSupervisionResult,
    dependencies=[Depends(require_session_token)],
)
async def supervise_tool(
    proposal: ToolCallProposal,
) -> ToolSupervisionResult:
    return tool_supervisor.supervise(proposal)

@app.post(
    "/tools/run",
    response_model=ToolRunResult,
    dependencies=[Depends(require_session_token)],
)
async def run_tool(
    proposal: ToolCallProposal,
) -> ToolRunResult:
    return await tool_runtime.run(proposal)

@app.post(
    "/tools/confirmations/{request_id}",
    response_model=ToolRunResult,
    dependencies=[Depends(require_session_token)],
)
async def resolve_tool_confirmation(
    request_id: UUID,
    confirmation: ToolConfirmationRequest,
) -> ToolRunResult:
    try:
        return await tool_runtime.resolve_confirmation(
            request_id,
            approved=confirmation.approved,
        )
    except ToolConfirmationNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error

@app.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(require_session_token)],
)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        return await conversation_orchestrator.chat(request.messages)
    except OllamaTimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OllamaError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error