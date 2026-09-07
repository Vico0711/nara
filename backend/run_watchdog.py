import asyncio

from app.config import APP_VERSION
from app.database import (
    initialize_database,
    record_audit_event,
)
from app.watchdog import CoreWatchdog


def safe_record(
    event_type: str,
    outcome: str,
) -> None:
    try:
        record_audit_event(
            event_type=event_type,
            outcome=outcome,
            source="nara-watchdog",
            details={"version": APP_VERSION},
        )
    except Exception:
        print(
            "No fue posible escribir en la auditoría.",
            flush=True,
        )


def main() -> None:
    initialize_database()
    safe_record("watchdog.started", "success")

    print(
        "Supervisor independiente de NARA iniciado. "
        "Presiona Ctrl+C para detenerlo.",
        flush=True,
    )

    try:
        asyncio.run(CoreWatchdog().run())
    except KeyboardInterrupt:
        print(
            "Supervisor independiente detenido.",
            flush=True,
        )
    finally:
        safe_record("watchdog.stopped", "success")


if __name__ == "__main__":
    main()