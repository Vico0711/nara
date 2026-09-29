from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from app.confirmations import ToolConfirmationStore
from app.tools.contracts import ToolCallProposal


def build_proposal(
    *,
    request_id: UUID | None = None,
) -> ToolCallProposal:
    return ToolCallProposal(
        request_id=request_id or uuid4(),
        tool_name="applications.open",
        arguments={
            "application_id": "visual_studio_code",
        },
        requested_by="user",
        created_at=datetime.now(timezone.utc),
    )


def test_stores_an_independent_proposal_snapshot() -> None:
    now = datetime.now(timezone.utc)
    store = ToolConfirmationStore(
        ttl_seconds=120,
        clock=lambda: now,
    )
    proposal = build_proposal()

    pending = store.add(proposal)

    proposal.arguments["application_id"] = "modified"

    consumed = store.consume(proposal.request_id)

    assert pending.expires_at == now + timedelta(seconds=120)
    assert consumed is not None
    assert consumed.proposal.arguments == {
        "application_id": "visual_studio_code",
    }


def test_confirmation_can_only_be_consumed_once() -> None:
    store = ToolConfirmationStore()
    proposal = build_proposal()

    store.add(proposal)

    assert store.pending_count() == 1

    assert store.consume(proposal.request_id) is not None
    assert store.pending_count() == 0
    assert store.consume(proposal.request_id) is None

def test_pending_count_removes_expired_confirmations() -> None:
    current_time = [
        datetime.now(timezone.utc)
    ]
    store = ToolConfirmationStore(
        ttl_seconds=120,
        clock=lambda: current_time[0],
    )
    proposal = build_proposal()

    store.add(proposal)

    assert store.pending_count() == 1

    current_time[0] += timedelta(seconds=121)

    assert store.pending_count() == 0

def test_rejects_duplicate_pending_request() -> None:
    store = ToolConfirmationStore()
    proposal = build_proposal()

    store.add(proposal)

    with pytest.raises(
        ValueError,
        match="confirmación pendiente",
    ):
        store.add(proposal)


def test_expired_confirmation_cannot_be_consumed() -> None:
    current_time = [
        datetime.now(timezone.utc)
    ]
    store = ToolConfirmationStore(
        ttl_seconds=120,
        clock=lambda: current_time[0],
    )
    proposal = build_proposal()

    store.add(proposal)

    current_time[0] += timedelta(seconds=121)

    assert store.consume(proposal.request_id) is None

    # Una solicitud caducada ya no bloquea el mismo identificador.
    store.add(proposal)


def test_discards_pending_confirmation() -> None:
    store = ToolConfirmationStore()
    proposal = build_proposal()

    store.add(proposal)

    assert store.discard(proposal.request_id) is True
    assert store.discard(proposal.request_id) is False
    assert store.consume(proposal.request_id) is None


def test_rejects_invalid_configuration() -> None:
    with pytest.raises(
        ValueError,
        match="debe ser positiva",
    ):
        ToolConfirmationStore(ttl_seconds=0)

    store = ToolConfirmationStore(
        clock=lambda: datetime.now(),
    )

    with pytest.raises(
        ValueError,
        match="zona horaria",
    ):
        store.add(build_proposal())