import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import httpx

from .database import record_audit_event


CORE_BASE_URL = "http://127.0.0.1:8765"
DEFAULT_INTERVAL_SECONDS = 2.0
DEFAULT_TIMEOUT_SECONDS = 2.0


class CoreState(str, Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    OFFLINE = "offline"


@dataclass(frozen=True)
class CoreStateChange:
    previous_state: CoreState
    current_state: CoreState
    event_type: str
    outcome: str
    message: str


class CoreStateTracker:
    def __init__(self) -> None:
        self._state = CoreState.UNKNOWN

    @property
    def state(self) -> CoreState:
        return self._state

    def observe(
        self,
        online: bool,
    ) -> CoreStateChange | None:
        observed_state = (
            CoreState.ONLINE
            if online
            else CoreState.OFFLINE
        )
        previous_state = self._state

        if observed_state == previous_state:
            return None

        self._state = observed_state

        if (
            previous_state == CoreState.OFFLINE
            and observed_state == CoreState.ONLINE
        ):
            return CoreStateChange(
                previous_state=previous_state,
                current_state=observed_state,
                event_type="watchdog.core_recovered",
                outcome="success",
                message="El núcleo se recuperó y vuelve a responder.",
            )

        if observed_state == CoreState.ONLINE:
            return CoreStateChange(
                previous_state=previous_state,
                current_state=observed_state,
                event_type="watchdog.core_detected",
                outcome="success",
                message="El núcleo fue detectado y está disponible.",
            )

        return CoreStateChange(
            previous_state=previous_state,
            current_state=observed_state,
            event_type="watchdog.core_unavailable",
            outcome="failure",
            message="El núcleo dejó de responder.",
        )


EventRecorder = Callable[
    [str, str, str, Mapping[str, Any] | None],
    None,
]


class CoreWatchdog:
    def __init__(
        self,
        *,
        base_url: str = CORE_BASE_URL,
        interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        event_recorder: EventRecorder = record_audit_event,
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError(
                "El intervalo del supervisor debe ser positivo."
            )

        if timeout_seconds <= 0:
            raise ValueError(
                "El tiempo máximo del supervisor debe ser positivo."
            )

        self._base_url = base_url
        self._interval_seconds = interval_seconds
        self._timeout_seconds = timeout_seconds
        self._event_recorder = event_recorder
        self._tracker = CoreStateTracker()

    async def check_once(
        self,
        client: httpx.AsyncClient,
    ) -> CoreStateChange | None:
        online = False
        probe_detail = "connection_failed"

        try:
            response = await client.get("/health")
            response.raise_for_status()
            data = response.json()

            online = (
                isinstance(data, dict)
                and data.get("service") == "nara-core"
                and data.get("status") == "online"
            )

            probe_detail = (
                "valid_health_response"
                if online
                else "invalid_health_response"
            )
        except (
            httpx.HTTPError,
            TypeError,
            ValueError,
        ):
            probe_detail = "connection_failed"

        change = self._tracker.observe(online)

        if change is None:
            return None

        try:
            self._event_recorder(
                change.event_type,
                change.outcome,
                "nara-watchdog",
                {
                    "previous_state": change.previous_state.value,
                    "current_state": change.current_state.value,
                    "probe_detail": probe_detail,
                },
            )
        except Exception:
            print(
                "El supervisor no pudo registrar el cambio "
                "en la auditoría."
            )

        return change

    async def run(self) -> None:
        async with httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout_seconds,
            trust_env=False,
        ) as client:
            while True:
                change = await self.check_once(client)

                if change is not None:
                    timestamp = datetime.now(
                        timezone.utc
                    ).isoformat(timespec="seconds")

                    print(
                        f"[{timestamp}] {change.message}",
                        flush=True,
                    )

                await asyncio.sleep(self._interval_seconds)