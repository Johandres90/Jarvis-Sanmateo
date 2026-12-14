"""Registro centralizado de agentes especializados en JARVIS."""

from __future__ import annotations

from typing import Any

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract


class AgentRegistry:
    """Mantiene el catálogo único de agentes registrados, versionados y verificables."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        """Registra un agente validando unicidad de su identificador."""
        agent_id = agent.contract.agent_id
        if agent_id in self._agents:
            raise ValueError(f"El agente '{agent_id}' ya se encuentra registrado en JARVIS.")
        self._agents[agent_id] = agent

    def get(self, agent_id: str) -> BaseAgent | None:
        """Obtiene una instancia de agente por su identificador único."""
        return self._agents.get(agent_id)

    def exists(self, agent_id: str) -> bool:
        """Indica si un agente está registrado en el hub."""
        return agent_id in self._agents

    def list_ids(self) -> list[str]:
        """Devuelve la lista ordenada de identificadores de agentes activos."""
        return list(self._agents.keys())

    def list_contracts(self) -> list[AgentContract]:
        """Retorna las fichas técnicas (AgentContract) de todos los agentes registrados."""
        return [agent.contract for agent in self._agents.values()]

    def list_contracts_dict(self) -> list[dict[str, Any]]:
        """Retorna las fichas técnicas serializadas como diccionarios JSON."""
        return [contract.model_dump() for contract in self.list_contracts()]
