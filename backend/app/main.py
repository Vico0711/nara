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

from .lifecycle import (
    LifecycleBusyError,
    LifecycleRestingError,
    LifecycleSnapshot,
    lifecycle_manager,
)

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
    LifecycleStatusResponse,
    OllamaStatusResponse,
    ToolConfirmationRequest,
)

register_builtin_tools()

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    session_token_manager.start_session()
    lifecycle_manager.reset()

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

async def require_active_lifecycle() -> AsyncIterator[None]:
    try:
        lifecycle_manager.begin_operation()
    except LifecycleRestingError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    try:
        yield
    finally:
        lifecycle_manager.end_operation()


def build_lifecycle_response(
    snapshot: LifecycleSnapshot,
) -> LifecycleStatusResponse:
    return LifecycleStatusResponse(
        state=snapshot.state.value,
        active_operation_count=(
            snapshot.active_operation_count
        ),
        active_tool_run_count=(
            snapshot.active_tool_run_count
        ),
        pending_confirmation_count=(
            snapshot.pending_confirmation_count
        ),
        is_busy=snapshot.is_busy,
        can_rest=snapshot.can_rest,
        can_shutdown=snapshot.can_shutdown,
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
    "/lifecycle/status",
    response_model=LifecycleStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def lifecycle_status() -> LifecycleStatusResponse:
    return build_lifecycle_response(
        lifecycle_manager.get_snapshot()
    )


@app.post(
    "/lifecycle/rest",
    response_model=LifecycleStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def enter_rest() -> LifecycleStatusResponse:
    try:
        snapshot = lifecycle_manager.enter_rest()
    except LifecycleBusyError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return build_lifecycle_response(snapshot)


@app.post(
    "/lifecycle/wake",
    response_model=LifecycleStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def wake() -> LifecycleStatusResponse:
    return build_lifecycle_response(
        lifecycle_manager.wake()
    )

@app.post(
    "/lifecycle/prepare-shutdown",
    response_model=LifecycleStatusResponse,
    dependencies=[Depends(require_session_token)],
)
async def prepare_shutdown() -> LifecycleStatusResponse:
    try:
        snapshot = (
            lifecycle_manager.prepare_shutdown()
        )
    except LifecycleBusyError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    return build_lifecycle_response(snapshot)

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
    dependencies=[
        Depends(require_session_token),
        Depends(require_active_lifecycle),
    ],
)
async def supervise_tool(
    proposal: ToolCallProposal,
) -> ToolSupervisionResult:
    return tool_supervisor.supervise(proposal)

@app.post(
    "/tools/run",
    response_model=ToolRunResult,
    dependencies=[
        Depends(require_session_token),
        Depends(require_active_lifecycle),
    ],
)
async def run_tool(
    proposal: ToolCallProposal,
) -> ToolRunResult:
    return await tool_runtime.run(proposal)

@app.post(
    "/tools/confirmations/{request_id}",
    response_model=ToolRunResult,
    dependencies=[
        Depends(require_session_token),
        Depends(require_active_lifecycle),
    ],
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
    dependencies=[
        Depends(require_session_token),
        Depends(require_active_lifecycle),
    ],
)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        return await conversation_orchestrator.chat(request.messages)
    except OllamaTimeoutError as error:
        raise HTTPException(status_code=504, detail=str(error)) from error
    except OllamaError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error