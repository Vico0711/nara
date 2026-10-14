from collections.abc import Iterator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app

from uuid import UUID, uuid4

import app.main as main_module

from app.tools.runtime import (
    ToolConfirmationNotFoundError,
    ToolRunResult,
    ToolRunStatus,
)


AVAILABLE_READ_ONLY_TOOLS = (
    "system.inspect_status",
    "system.inspect_resources",
    "system.inspect_gpu",
    "system.inspect_processes",
    "system.inspect_recent_errors",
    "system.inspect_diagnostics",
    "applications.inspect_status",
    "files.list_directory",
    "files.search",
    "files.inspect_metadata",
    "files.read_text",
    "projects.list",
    "notes.list",
    "notes.get",
    "memory.list",
    "memory.inspect",
)

AVAILABLE_CONFIRMATION_TOOLS = (
    "applications.open",
    "applications.focus",
    "projects.register",
    "notes.create",
    "memory.remember",
)

AVAILABLE_TOOLS = (
    *AVAILABLE_READ_ONLY_TOOLS,
    *AVAILABLE_CONFIRMATION_TOOLS,
)

@pytest.fixture
def client(
    tmp_path,
    monkeypatch,
) -> Iterator[TestClient]:
    monkeypatch.setattr(
        database,
        "DATA_DIRECTORY",
        tmp_path,
    )
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "nara-test.db",
    )

    with TestClient(app) as test_client:
        session_token = (
            tmp_path / "session.token"
        ).read_text(encoding="utf-8")

        test_client.headers.update(
            {
                "X-NARA-Session": session_token,
            }
        )

        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    response = client.get(
        "/health",
        headers={
            "X-NARA-Session": "invalid",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "online"
    assert response.json()["version"] == "0.1.0"


def test_api_documentation_is_disabled(
    client: TestClient,
) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_lists_registered_contracts(
    client: TestClient,
) -> None:
    response = client.get("/tools/contracts")

    assert response.status_code == 200

    contracts = response.json()

    contracts_by_name = {
        contract["name"]: contract
        for contract in contracts
    }

    assert set(contracts_by_name) == set(
        AVAILABLE_TOOLS
    )

    for tool_name in AVAILABLE_READ_ONLY_TOOLS:
        contract = contracts_by_name[tool_name]

        assert contract["availability"] == "available"
        assert contract["risk_level"] == "read_only"
        assert contract["confirmation_mode"] == "never"

def test_file_read_text_contract_has_safety_limits(
    client: TestClient,
) -> None:
    response = client.get("/tools/contracts")

    assert response.status_code == 200

    contract = next(
        item
        for item in response.json()
        if item["name"] == "files.read_text"
    )

    properties = (
        contract["output_schema"]["properties"]
    )

    assert (
        properties["content"]["maxLength"]
        == 20_000
    )
    assert (
        properties["returned_characters"][
            "maximum"
        ]
        == 20_000
    )
    assert (
        properties["size_bytes"]["maximum"]
        == 512 * 1024
    )
    assert (
        properties["content_is_untrusted"][
            "enum"
        ]
        == [True]
    )
    assert (
        properties["content_sha256"]["pattern"]
        == "^[0-9a-f]{64}$"
    )

@pytest.mark.parametrize(
    "tool_name",
    AVAILABLE_READ_ONLY_TOOLS,
)
def test_supervisor_prepares_available_read_only_tool(
    client: TestClient,
    tool_name: str,
) -> None:
    arguments_by_tool_name = {
        "files.list_directory": {
            "root_id": "desktop",
            "relative_path": ".",
        },
        "files.search": {
            "root_id": "desktop",
            "query": "informe",
        },
        "files.inspect_metadata": {
            "root_id": "desktop",
            "relative_path": ".",
        },
        "files.read_text": {
            "root_id": "desktop",
            "relative_path": "notas.txt",
        },
        "memory.list": {
            "limit": 20,
        },
        "memory.inspect": {
            "memory_id": "memoria-inexistente",
        },
        "notes.list": {
            "limit": 20,
        },
        "notes.get": {
            "note_id": "nota-inexistente",
        },
    }

    arguments = arguments_by_tool_name.get(
        tool_name,
        {},
    )

    response = client.post(
        "/tools/supervise",
        json={
            "tool_name": tool_name,
            "arguments": arguments,
            "requested_by": "user",
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["tool_name"] == tool_name
    assert result["status"] == "ready"
    assert (
        result["permission_decision"]["status"]
        == "allowed"
    )

def test_cors_accepts_only_known_origins(
    client: TestClient,
) -> None:
    allowed_origin = "http://localhost:1420"

    allowed_response = client.options(
        "/health",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "GET",
        },
    )

    assert allowed_response.status_code == 200
    assert (
        allowed_response.headers[
            "access-control-allow-origin"
        ]
        == allowed_origin
    )

    denied_response = client.options(
        "/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert denied_response.status_code == 400
    assert (
        "access-control-allow-origin"
        not in denied_response.headers
    )

def test_rejects_invalid_session_token(
    client: TestClient,
) -> None:
    response = client.get(
        "/database/status",
        headers={
            "X-NARA-Session": "invalid",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "La credencial de sesión no es válida."
    )

def test_reports_active_lifecycle_status(
    client: TestClient,
) -> None:
    response = client.get("/lifecycle/status")

    assert response.status_code == 200
    assert response.json() == {
        "state": "active",
        "active_operation_count": 0,
        "active_tool_run_count": 0,
        "pending_confirmation_count": 0,
        "is_busy": False,
        "can_rest": True,
        "can_shutdown": True,
    }


def test_rest_blocks_operations_until_wake(
    client: TestClient,
) -> None:
    rest_response = client.post(
        "/lifecycle/rest"
    )

    assert rest_response.status_code == 200
    assert rest_response.json()["state"] == "resting"
    assert rest_response.json()["can_rest"] is False
    assert rest_response.json()["can_shutdown"] is True

    chat_response = client.post(
        "/chat",
        json={
            "messages": [
                {
                    "role": "user",
                    "content": "Hola, NARA.",
                }
            ]
        },
    )

    assert chat_response.status_code == 409
    assert chat_response.json()["detail"] == (
        "NARA está en reposo y no acepta "
        "nuevas operaciones."
    )

    supervise_response = client.post(
        "/tools/supervise",
        json={
            "tool_name": "system.inspect_status",
            "arguments": {},
            "requested_by": "user",
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
        },
    )

    assert supervise_response.status_code == 409

    contracts_response = client.get(
        "/tools/contracts"
    )

    assert contracts_response.status_code == 200

    wake_response = client.post(
        "/lifecycle/wake"
    )

    assert wake_response.status_code == 200
    assert wake_response.json()["state"] == "active"
    assert wake_response.json()["can_rest"] is True


def test_rejects_rest_while_operation_is_active(
    client: TestClient,
) -> None:
    main_module.lifecycle_manager.begin_operation()

    try:
        response = client.post(
            "/lifecycle/rest"
        )
    finally:
        main_module.lifecycle_manager.end_operation()

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "NARA no puede entrar en reposo mientras "
        "existan operaciones o confirmaciones "
        "pendientes."
    )


def test_audits_rest_and_wake(
    client: TestClient,
) -> None:
    before = client.get(
        "/database/status"
    ).json()["audit_event_count"]

    rest_response = client.post(
        "/lifecycle/rest"
    )
    wake_response = client.post(
        "/lifecycle/wake"
    )

    after = client.get(
        "/database/status"
    ).json()["audit_event_count"]

    assert rest_response.status_code == 200
    assert wake_response.status_code == 200
    assert after - before == 2

def test_prepares_shutdown_and_audits_it(
    client: TestClient,
) -> None:
    before = client.get(
        "/database/status"
    ).json()["audit_event_count"]

    response = client.post(
        "/lifecycle/prepare-shutdown"
    )

    after = client.get(
        "/database/status"
    ).json()["audit_event_count"]

    assert response.status_code == 200
    assert response.json()["state"] == "active"
    assert response.json()["is_busy"] is False
    assert response.json()["can_shutdown"] is True
    assert after - before == 1


def test_rejects_shutdown_while_operation_is_active(
    client: TestClient,
) -> None:
    main_module.lifecycle_manager.begin_operation()

    try:
        response = client.post(
            "/lifecycle/prepare-shutdown"
        )
    finally:
        main_module.lifecycle_manager.end_operation()

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "NARA no puede prepararse para el cierre "
        "mientras existan operaciones o "
        "confirmaciones pendientes."
    )

@pytest.mark.parametrize(
    (
        "method",
        "path",
    ),
    [
        ("get", "/lifecycle/status"),
        ("post", "/lifecycle/rest"),
        ("post", "/lifecycle/wake"),
        (
            "post",
            "/lifecycle/prepare-shutdown",
        ),
    ],
)
def test_lifecycle_endpoints_require_session(
    client: TestClient,
    method: str,
    path: str,
) -> None:
    response = client.request(
        method,
        path,
        headers={
            "X-NARA-Session": "invalid",
        },
    )

    assert response.status_code == 401

class FakeConfirmationRuntime:
    def __init__(
        self,
        *,
        missing: bool = False,
    ) -> None:
        self.missing = missing
        self.calls: list[tuple[UUID, bool]] = []

    async def resolve_confirmation(
        self,
        request_id: UUID,
        *,
        approved: bool,
    ) -> ToolRunResult:
        self.calls.append(
            (
                request_id,
                approved,
            )
        )

        if self.missing:
            raise ToolConfirmationNotFoundError(
                "La confirmación no existe, ya fue utilizada "
                "o ha caducado."
            )

        now = datetime.now(timezone.utc)

        return ToolRunResult(
            request_id=request_id,
            tool_name="applications.open",
            status=(
                ToolRunStatus.SUCCESS
                if approved
                else ToolRunStatus.CANCELLED
            ),
            summary=(
                "La operación fue aprobada."
                if approved
                else "La operación fue rechazada."
            ),
            started_at=now,
            completed_at=now,
        )


@pytest.mark.parametrize(
    (
        "approved",
        "expected_status",
    ),
    [
        (
            True,
            "success",
        ),
        (
            False,
            "cancelled",
        ),
    ],
)
def test_resolves_tool_confirmation(
    client: TestClient,
    monkeypatch,
    approved: bool,
    expected_status: str,
) -> None:
    fake_runtime = FakeConfirmationRuntime()

    monkeypatch.setattr(
        main_module,
        "tool_runtime",
        fake_runtime,
    )

    request_id = uuid4()

    response = client.post(
        f"/tools/confirmations/{request_id}",
        json={
            "approved": approved,
        },
    )

    assert response.status_code == 200
    assert response.json()["request_id"] == str(
        request_id
    )
    assert response.json()["status"] == expected_status
    assert fake_runtime.calls == [
        (
            request_id,
            approved,
        )
    ]


def test_rejects_unknown_or_expired_confirmation(
    client: TestClient,
    monkeypatch,
) -> None:
    fake_runtime = FakeConfirmationRuntime(
        missing=True
    )

    monkeypatch.setattr(
        main_module,
        "tool_runtime",
        fake_runtime,
    )

    request_id = uuid4()

    response = client.post(
        f"/tools/confirmations/{request_id}",
        json={
            "approved": True,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "La confirmación no existe, ya fue utilizada "
        "o ha caducado."
    )


@pytest.mark.parametrize(
    "body",
    [
        {
            "approved": "yes",
        },
        {
            "approved": 1,
        },
        {
            "approved": True,
            "unexpected": "value",
        },
    ],
)
def test_rejects_invalid_confirmation_body(
    client: TestClient,
    body: dict,
) -> None:
    response = client.post(
        f"/tools/confirmations/{uuid4()}",
        json=body,
    )

    assert response.status_code == 422


def test_confirmation_endpoint_requires_session(
    client: TestClient,
) -> None:
    response = client.post(
        f"/tools/confirmations/{uuid4()}",
        headers={
            "X-NARA-Session": "invalid",
        },
        json={
            "approved": True,
        },
    )

    assert response.status_code == 401

@pytest.mark.parametrize(
    "tool_name",
    AVAILABLE_CONFIRMATION_TOOLS,
)
def test_low_risk_action_requires_confirmation(
    client: TestClient,
    tool_name: str,
) -> None:
    contracts = client.get(
        "/tools/contracts"
    ).json()

    contract = next(
        contract
        for contract in contracts
        if contract["name"] == tool_name
    )

    assert contract["availability"] == "available"
    assert contract["risk_level"] == "low"
    assert (
        contract["confirmation_mode"]
        == "always"
    )

    arguments_by_tool_name = {
        "applications.open": {
            "application_id": "notepad",
        },
        "applications.focus": {
            "application_id": "notepad",
        },
        "projects.register": {
            "name": "NARA",
            "root_id": "desktop",
            "relative_path": "nara",
        },
        "notes.create": {
            "title": "Próximo paso",
            "content": (
                "Continuar la integración de notas."
            ),
        },
        "memory.remember": {
            "memory_type": "semantic",
            "summary": "Preferencia visual",
            "content": (
                "Adrián prefiere interfaces oscuras."
            ),
            "sensitivity": "standard",
            "topic": "Interfaz",
        },
    }

    response = client.post(
        "/tools/supervise",
        json={
            "tool_name": tool_name,
            "arguments": (
                arguments_by_tool_name[
                    tool_name
                ]
            ),
            "requested_by": "user",
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["tool_name"] == tool_name
    assert (
        result["status"]
        == "confirmation_required"
    )

def test_project_register_contract_exposes_idempotent_output(
    client: TestClient,
) -> None:
    response = client.get("/tools/contracts")

    assert response.status_code == 200

    contract = next(
        item
        for item in response.json()
        if item["name"] == "projects.register"
    )

    assert contract["version"] == "0.1.1"

    output_schema = contract["output_schema"]
    properties = output_schema["properties"]
    required = output_schema["required"]

    assert properties["already_registered"] == {
        "type": "boolean",
    }
    assert properties["checked_at"] == {
        "type": "string",
        "minLength": 1,
    }
    assert "already_registered" in required
    assert "checked_at" in required
    assert output_schema["additionalProperties"] is False