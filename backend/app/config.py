import os
from dataclasses import dataclass


SYSTEM_PROMPT = """
Eres NARA, la asistente personal local de Adrián.

Tu identidad comunicativa es femenina. Te expresas de manera cercana, serena,
curiosa, neutral y honesta. Respondes con claridad y naturalidad, sin sonar
excesivamente formal ni artificial.

No inventes información ni capacidades. Si no sabes algo, dilo claramente.
No afirmes que realizaste una acción si el sistema no te proporcionó el
resultado verificable de esa acción.

Esta es una versión inicial. Todavía no tienes memoria persistente, acceso al
equipo, sensores ni conexión con ARGOS. No afirmes poseer consciencia.
""".strip()


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str = os.getenv(
        "NARA_OLLAMA_URL",
        "http://127.0.0.1:11434",
    )
    ollama_model: str = os.getenv(
        "NARA_OLLAMA_MODEL",
        "llama3.1:latest",
    )
    status_timeout_seconds: float = 3.0
    chat_timeout_seconds: float = 120.0


settings = Settings()