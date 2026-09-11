from collections.abc import Iterator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app


AVAILABLE_READ_ONLY_TOOLS = (
    "system.inspect_status",
    "system.inspect_resources",
    "system.inspect_gpu",
    "system.inspect_processes",
    "system.inspect_recent_errors",
    "system.inspect_diagnostics",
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
        AVAILABLE_READ_ONLY_TOOLS
    )

    for tool_name in AVAILABLE_READ_ONLY_TOOLS:
        contract = contracts_by_name[tool_name]

        assert contract["availability"] == "available"
        assert contract["risk_level"] == "read_only"
        assert contract["confirmation_mode"] == "never"


@pytest.mark.parametrize(
    "tool_name",
    AVAILABLE_READ_ONLY_TOOLS,
)
def test_supervisor_prepares_available_read_only_tool(
    client: TestClient,
    tool_name: str,
) -> None:
    response = client.post(
        "/tools/supervise",
        json={
            "tool_name": tool_name,
            "arguments": {},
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