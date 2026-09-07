import asyncio

import httpx

from app.watchdog import (
    CORE_BASE_URL,
    CoreState,
    CoreStateTracker,
    CoreWatchdog,
)


def test_tracker_detects_initial_online_state() -> None:
    tracker = CoreStateTracker()

    change = tracker.observe(True)

    assert change is not None
    assert change.previous_state == CoreState.UNKNOWN
    assert change.current_state == CoreState.ONLINE
    assert change.event_type == "watchdog.core_detected"


def test_tracker_detects_initial_offline_state() -> None:
    tracker = CoreStateTracker()

    change = tracker.observe(False)

    assert change is not None
    assert change.current_state == CoreState.OFFLINE
    assert change.event_type == "watchdog.core_unavailable"


def test_tracker_does_not_repeat_same_state() -> None:
    tracker = CoreStateTracker()

    assert tracker.observe(False) is not None
    assert tracker.observe(False) is None
    assert tracker.observe(False) is None


def test_tracker_detects_recovery() -> None:
    tracker = CoreStateTracker()

    tracker.observe(False)
    change = tracker.observe(True)

    assert change is not None
    assert change.previous_state == CoreState.OFFLINE
    assert change.current_state == CoreState.ONLINE
    assert change.event_type == "watchdog.core_recovered"


def test_watchdog_records_valid_health_response() -> None:
    recorded_events = []

    def recorder(
        event_type,
        outcome,
        source,
        details,
    ) -> None:
        recorded_events.append(
            (event_type, outcome, source, details)
        )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "service": "nara-core",
                "status": "online",
            },
        )

    async def scenario():
        watchdog = CoreWatchdog(event_recorder=recorder)

        async with httpx.AsyncClient(
            base_url=CORE_BASE_URL,
            transport=httpx.MockTransport(handler),
        ) as client:
            return await watchdog.check_once(client)

    change = asyncio.run(scenario())

    assert change is not None
    assert change.current_state == CoreState.ONLINE
    assert len(recorded_events) == 1
    assert recorded_events[0][0] == "watchdog.core_detected"


def test_watchdog_does_not_repeat_connection_failure() -> None:
    recorded_events = []

    def recorder(
        event_type,
        outcome,
        source,
        details,
    ) -> None:
        recorded_events.append(event_type)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Core unavailable",
            request=request,
        )

    async def scenario():
        watchdog = CoreWatchdog(event_recorder=recorder)

        async with httpx.AsyncClient(
            base_url=CORE_BASE_URL,
            transport=httpx.MockTransport(handler),
        ) as client:
            first = await watchdog.check_once(client)
            second = await watchdog.check_once(client)
            return first, second

    first, second = asyncio.run(scenario())

    assert first is not None
    assert first.current_state == CoreState.OFFLINE
    assert second is None
    assert recorded_events == ["watchdog.core_unavailable"]