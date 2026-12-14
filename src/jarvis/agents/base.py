"""Clase base abstracta y contrato estándar para todos los agentes centralizados en JARVIS."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod

from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus


class BaseAgent(ABC):
    """Define la interfaz obligatoria, trazabilidad y manejo seguro de fallos de cada agente."""

    @property
    @abstractmethod
    def contract(self) -> AgentContract:
        """Devuelve la ficha técnica completa y contrato de interfaz del agente."""

    @abstractmethod
    def process(self, agent_input: AgentInput) -> AgentOutput:
        """Ejecuta la lógica especializada de procesamiento digital de señales o datos."""

    def execute(self, agent_input: AgentInput) -> AgentOutput:
        """Envuelve la ejecución del agente con medición de latencia y contención de excepciones."""
        t0 = time.perf_counter()
        try:
            output = self.process(agent_input)
            output.latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return output
        except Exception as exc:  # noqa: BLE001 - Contención obligatoria para no romper el orquestador
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary=f"Fallo controlado en {self.contract.name}: {exc}",
                signal=agent_input.signal,
                metrics={},
                data={},
                warnings=["Excepción capturada por la capa de contención de BaseAgent."],
                error_detail=str(exc),
                latency_ms=latency_ms,
            )
