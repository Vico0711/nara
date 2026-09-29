from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import UUID

from .tools.contracts import ToolCallProposal


Clock = Callable[[], datetime]


@dataclass(frozen=True)
class PendingToolConfirmation:
    proposal: ToolCallProposal
    expires_at: datetime


class ToolConfirmationStore:
    def __init__(
        self,
        *,
        ttl_seconds: int = 120,
        clock: Clock | None = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError(
                "La duración de una confirmación debe ser positiva."
            )

        self._ttl = timedelta(seconds=ttl_seconds)
        self._clock = clock or (
            lambda: datetime.now(timezone.utc)
        )
        self._pending: dict[
            UUID,
            PendingToolConfirmation,
        ] = {}
        self._lock = Lock()

    def add(
        self,
        proposal: ToolCallProposal,
    ) -> PendingToolConfirmation:
        now = self._now()

        with self._lock:
            self._remove_expired(now)

            if proposal.request_id in self._pending:
                raise ValueError(
                    "Ya existe una confirmación pendiente "
                    "para esta solicitud."
                )

            pending = PendingToolConfirmation(
                proposal=proposal.model_copy(deep=True),
                expires_at=now + self._ttl,
            )
            self._pending[proposal.request_id] = pending

        return pending

    def consume(
        self,
        request_id: UUID,
    ) -> PendingToolConfirmation | None:
        now = self._now()

        with self._lock:
            pending = self._pending.pop(
                request_id,
                None,
            )

        if pending is None:
            return None

        if pending.expires_at <= now:
            return None

        return pending

    def discard(
        self,
        request_id: UUID,
    ) -> bool:
        with self._lock:
            return self._pending.pop(
                request_id,
                None,
            ) is not None

    def pending_count(self) -> int:
        now = self._now()

        with self._lock:
            self._remove_expired(now)

            return len(self._pending)

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()

    def _now(self) -> datetime:
        value = self._clock()

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "El reloj de confirmaciones debe incluir "
                "zona horaria."
            )

        return value.astimezone(timezone.utc)

    def _remove_expired(
        self,
        now: datetime,
    ) -> None:
        expired_ids = [
            request_id
            for request_id, pending in self._pending.items()
            if pending.expires_at <= now
        ]

        for request_id in expired_ids:
            del self._pending[request_id]


tool_confirmation_store = ToolConfirmationStore()