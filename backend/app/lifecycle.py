from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Any

from .database import record_audit_event
from .tools.runtime import (
    ToolRuntimeActivity,
    tool_runtime,
)


ActivityReader = Callable[[], ToolRuntimeActivity]

AuditWriter = Callable[
    [str, str, str, Mapping[str, Any] | None],
    None,
]


class LifecycleState(str, Enum):
    ACTIVE = "active"
    RESTING = "resting"


class LifecycleBusyError(RuntimeError):
    pass


class LifecycleRestingError(RuntimeError):
    pass


@dataclass(frozen=True)
class LifecycleSnapshot:
    state: LifecycleState
    active_operation_count: int
    active_tool_run_count: int
    pending_confirmation_count: int

    @property
    def is_busy(self) -> bool:
        return (
            self.active_operation_count > 0
            or self.active_tool_run_count > 0
            or self.pending_confirmation_count > 0
        )

    @property
    def can_rest(self) -> bool:
        return (
            self.state == LifecycleState.ACTIVE
            and not self.is_busy
        )

    @property
    def can_shutdown(self) -> bool:
        return not self.is_busy


class LifecycleManager:
    def __init__(
        self,
        *,
        activity_reader: ActivityReader,
        audit_writer: AuditWriter = record_audit_event,
    ) -> None:
        self._activity_reader = activity_reader
        self._audit_writer = audit_writer
        self._state = LifecycleState.ACTIVE
        self._active_operation_count = 0
        self._lock = Lock()

    def get_snapshot(self) -> LifecycleSnapshot:
        with self._lock:
            return self._snapshot_unlocked()

    def begin_operation(self) -> None:
        with self._lock:
            if self._state == LifecycleState.RESTING:
                raise LifecycleRestingError(
                    "NARA está en reposo y no acepta "
                    "nuevas operaciones."
                )

            self._active_operation_count += 1

    def end_operation(self) -> None:
        with self._lock:
            if self._active_operation_count <= 0:
                raise RuntimeError(
                    "No existe una operación activa "
                    "que pueda finalizar."
                )

            self._active_operation_count -= 1

    def enter_rest(self) -> LifecycleSnapshot:
        with self._lock:
            current = self._snapshot_unlocked()

            if current.state == LifecycleState.RESTING:
                return current

            if current.is_busy:
                raise LifecycleBusyError(
                    "NARA no puede entrar en reposo mientras "
                    "existan operaciones o confirmaciones "
                    "pendientes."
                )

            self._audit_writer(
                "lifecycle.rest_entered",
                "success",
                "lifecycle_manager",
                {
                    "previous_state": current.state.value,
                    "active_operation_count": (
                        current.active_operation_count
                    ),
                    "active_tool_run_count": (
                        current.active_tool_run_count
                    ),
                    "pending_confirmation_count": (
                        current.pending_confirmation_count
                    ),
                },
            )

            self._state = LifecycleState.RESTING

            return self._snapshot_unlocked()

    def wake(self) -> LifecycleSnapshot:
        with self._lock:
            current = self._snapshot_unlocked()

            if current.state == LifecycleState.ACTIVE:
                return current

            self._audit_writer(
                "lifecycle.rest_exited",
                "success",
                "lifecycle_manager",
                {
                    "previous_state": current.state.value,
                },
            )

            self._state = LifecycleState.ACTIVE

            return self._snapshot_unlocked()

    def prepare_shutdown(
        self,
    ) -> LifecycleSnapshot:
        with self._lock:
            current = self._snapshot_unlocked()

            if current.is_busy:
                raise LifecycleBusyError(
                    "NARA no puede prepararse para el cierre "
                    "mientras existan operaciones o "
                    "confirmaciones pendientes."
                )

            self._audit_writer(
                "lifecycle.shutdown_prepared",
                "success",
                "lifecycle_manager",
                {
                    "state": current.state.value,
                    "active_operation_count": (
                        current.active_operation_count
                    ),
                    "active_tool_run_count": (
                        current.active_tool_run_count
                    ),
                    "pending_confirmation_count": (
                        current.pending_confirmation_count
                    ),
                },
            )

            return current

    def reset(self) -> None:
        with self._lock:
            self._state = LifecycleState.ACTIVE
            self._active_operation_count = 0

    def _snapshot_unlocked(self) -> LifecycleSnapshot:
        tool_activity = self._activity_reader()

        return LifecycleSnapshot(
            state=self._state,
            active_operation_count=(
                self._active_operation_count
            ),
            active_tool_run_count=(
                tool_activity.active_run_count
            ),
            pending_confirmation_count=(
                tool_activity.pending_confirmation_count
            ),
        )


lifecycle_manager = LifecycleManager(
    activity_reader=tool_runtime.get_activity_snapshot,
)