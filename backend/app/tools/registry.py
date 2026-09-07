from .contracts import (
    ConfirmationMode,
    ToolAvailability,
    ToolContract,
    ToolRiskLevel,
)


class ToolRegistry:
    def __init__(self) -> None:
        self._contracts: dict[str, ToolContract] = {}

    def register(self, contract: ToolContract) -> None:
        if contract.name in self._contracts:
            raise ValueError(
                f"La herramienta '{contract.name}' ya está registrada"
            )

        self._contracts[contract.name] = contract

    def get(self, name: str) -> ToolContract | None:
        return self._contracts.get(name)

    def list_contracts(self) -> list[ToolContract]:
        return sorted(
            self._contracts.values(),
            key=lambda contract: contract.name,
        )


tool_registry = ToolRegistry()

tool_registry.register(
    ToolContract(
        name="system.inspect_status",
        display_name="Consultar estado del sistema",
        description=(
            "Consulta el estado general de los componentes de NARA "
            "sin modificar el equipo."
        ),
        version="0.1.0",
        capability="system",
        action="inspect_status",
        risk_level=ToolRiskLevel.READ_ONLY,
        confirmation_mode=ConfirmationMode.NEVER,
        availability=ToolAvailability.CONTRACT_ONLY,
        timeout_seconds=5,
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {
                "core_online": {"type": "boolean"},
                "ollama_online": {"type": "boolean"},
                "database_online": {"type": "boolean"},
            },
            "required": [
                "core_online",
                "ollama_online",
                "database_online",
            ],
            "additionalProperties": False,
        },
    )
)