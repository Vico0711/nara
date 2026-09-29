import pytest

from app.lifecycle import (
    LifecycleBusyError,
    LifecycleManager,
    LifecycleRestingError,
    LifecycleState,
)
from app.tools.runtime import ToolRuntimeActivity


def build_manager(
    *,
    active_run_count: int = 0,
    pending_confirmation_count: int = 0,
    audit_writer=None,
) -> LifecycleManager:
    return LifecycleManager(
        activity_reader=lambda: ToolRuntimeActivity(
            active_run_count=active_run_count,
            pending_confirmation_count=(
                pending_confirmation_count
            ),
        ),
        audit_writer=(
            audit_writer
            or (
                lambda _type, _outcome, _source, _details: None
            )
        ),
    )


def test_starts_active_and_idle() -> None:
    manager = build_manager()

    snapshot = manager.get_snapshot()

    assert snapshot.state == LifecycleState.ACTIVE
    assert snapshot.active_operation_count == 0
    assert snapshot.active_tool_run_count == 0
    assert snapshot.pending_confirmation_count == 0
    assert snapshot.is_busy is False
    assert snapshot.can_rest is True
    assert snapshot.can_shutdown is True


def test_blocks_rest_while_guarded_operation_is_active() -> None:
    manager = build_manager()

    manager.begin_operation()

    active = manager.get_snapshot()

    assert active.active_operation_count == 1
    assert active.is_busy is True
    assert active.can_rest is False
    assert active.can_shutdown is False

    with pytest.raises(
        LifecycleBusyError,
        match="no puede entrar en reposo",
    ):
        manager.enter_rest()

    manager.end_operation()

    resting = manager.enter_rest()

    assert resting.state == LifecycleState.RESTING


@pytest.mark.parametrize(
    (
        "active_run_count",
        "pending_confirmation_count",
    ),
    [
        (1, 0),
        (0, 1),
    ],
)
def test_blocks_rest_for_tool_activity(
    active_run_count: int,
    pending_confirmation_count: int,
) -> None:
    manager = build_manager(
        active_run_count=active_run_count,
        pending_confirmation_count=(
            pending_confirmation_count
        ),
    )

    with pytest.raises(
        LifecycleBusyError,
        match="operaciones o confirmaciones",
    ):
        manager.enter_rest()

    assert (
        manager.get_snapshot().state
        == LifecycleState.ACTIVE
    )


def test_rest_blocks_operations_until_wake() -> None:
    events: list[dict] = []

    def audit_writer(
        event_type,
        outcome,
        source,
        details,
    ) -> None:
        events.append(
            {
                "event_type": event_type,
                "outcome": outcome,
                "source": source,
                "details": dict(details or {}),
            }
        )

    manager = build_manager(
        audit_writer=audit_writer,
    )

    resting = manager.enter_rest()

    assert resting.state == LifecycleState.RESTING

    with pytest.raises(
        LifecycleRestingError,
        match="está en reposo",
    ):
        manager.begin_operation()

    active = manager.wake()

    assert active.state == LifecycleState.ACTIVE

    manager.begin_operation()
    manager.end_operation()

    assert [
        event["event_type"]
        for event in events
    ] == [
        "lifecycle.rest_entered",
        "lifecycle.rest_exited",
    ]

def test_prepares_shutdown_when_idle() -> None:
    events: list[dict] = []

    def audit_writer(
        event_type,
        outcome,
        source,
        details,
    ) -> None:
        events.append(
            {
                "event_type": event_type,
                "outcome": outcome,
                "source": source,
                "details": dict(details or {}),
            }
        )

    manager = build_manager(
        audit_writer=audit_writer,
    )

    snapshot = manager.prepare_shutdown()

    assert snapshot.state == LifecycleState.ACTIVE
    assert snapshot.is_busy is False
    assert snapshot.can_shutdown is True

    assert events == [
        {
            "event_type": (
                "lifecycle.shutdown_prepared"
            ),
            "outcome": "success",
            "source": "lifecycle_manager",
            "details": {
                "state": "active",
                "active_operation_count": 0,
                "active_tool_run_count": 0,
                "pending_confirmation_count": 0,
            },
        }
    ]


def test_prepares_shutdown_while_resting() -> None:
    manager = build_manager()

    manager.enter_rest()

    snapshot = manager.prepare_shutdown()

    assert snapshot.state == LifecycleState.RESTING
    assert snapshot.is_busy is False
    assert snapshot.can_shutdown is True


def test_blocks_shutdown_during_guarded_operation() -> None:
    manager = build_manager()

    manager.begin_operation()

    try:
        with pytest.raises(
            LifecycleBusyError,
            match="no puede prepararse para el cierre",
        ):
            manager.prepare_shutdown()
    finally:
        manager.end_operation()


@pytest.mark.parametrize(
    (
        "active_run_count",
        "pending_confirmation_count",
    ),
    [
        (1, 0),
        (0, 1),
    ],
)
def test_blocks_shutdown_for_tool_activity(
    active_run_count: int,
    pending_confirmation_count: int,
) -> None:
    manager = build_manager(
        active_run_count=active_run_count,
        pending_confirmation_count=(
            pending_confirmation_count
        ),
    )

    with pytest.raises(
        LifecycleBusyError,
        match="operaciones o confirmaciones",
    ):
        manager.prepare_shutdown()

def test_audit_failure_does_not_change_state() -> None:
    def failing_audit(
        _event_type,
        _outcome,
        _source,
        _details,
    ) -> None:
        raise RuntimeError("Audit unavailable")

    manager = build_manager(
        audit_writer=failing_audit,
    )

    with pytest.raises(
        RuntimeError,
        match="Audit unavailable",
    ):
        manager.enter_rest()

    assert (
        manager.get_snapshot().state
        == LifecycleState.ACTIVE
    )


def test_rejects_unbalanced_operation_end() -> None:
    manager = build_manager()

    with pytest.raises(
        RuntimeError,
        match="No existe una operación activa",
    ):
        manager.end_operation()