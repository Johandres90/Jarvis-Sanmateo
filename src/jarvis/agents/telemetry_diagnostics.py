"""Agente 5: Diagnóstico, Telemetría, Comandos de Texto y Auditoría del Hub JARVIS."""

from __future__ import annotations

from typing import Callable

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus


class TelemetryDiagnosticsAgent(BaseAgent):
    """Atiende comandos operativos/texto, audita latencias y reporta el estado del ecosistema JARVIS."""

    def __init__(
        self,
        metrics_provider: Callable[[], dict],
        catalog_provider: Callable[[], list[dict]],
    ) -> None:
        self._metrics_provider = metrics_provider
        self._catalog_provider = catalog_provider

    @property
    def contract(self) -> AgentContract:
        return AgentContract(
            agent_id="telemetry_diagnostics_agent",
            name="Agente de Diagnóstico, Comandos y Telemetría",
            version="1.0.0",
            authors="Equipo PDS 01N25 (FUSM)",
            integration_date="2026-12-14",
            role="Interpretar consultas de texto/comandos operativos, auditar la salud de los agentes registrados y consolidar métricas de latencia y tasas de acierto/error.",
            signal_domain="Texto, comandos operativos y telemetría de observabilidad",
            input_types=["Comandos de texto", "Consultas de auditoría/estado"],
            output_types=["Reporte de estado del hub", "Métricas p50/p95 de latencia", "Listado de agentes"],
            processing_stages=[
                "1. Normalización de comando/consulta textual.",
                "2. Consulta a la Capa 4 (Observabilidad) y al Registro de Agentes.",
                "3. Evaluación de umbrales de salud (tasa de error y latencia p95).",
                "4. Generación de resumen ejecutivo estructurado.",
            ],
            required_parameters=[],
            optional_parameters=["text (str, consulta o comando)"],
            env_dependencies=["JARVIS_DB_PATH", "JARVIS_JSONL_PATH"],
            failure_handling=(
                "Si el proveedor de telemetría falla o no hay trazas aún, devuelve reporte inicial limpio "
                "sin interrumpir la sesión."
            ),
        )

    def process(self, agent_input: AgentInput) -> AgentOutput:
        metrics = self._metrics_provider()
        catalog = self._catalog_provider()

        query = (agent_input.text or "").lower()
        agent_ids = [item["agent_id"] for item in catalog]
        error_rate = float(metrics.get("error_rate_pct", 0.0))
        p95_latency = float(metrics.get("p95_latency_ms", 0.0))

        health = "OPTIMO"
        warnings: list[str] = []
        if error_rate > 25.0:
            health = "ATENCION"
            warnings.append(f"Tasa de error acumulada elevada ({error_rate:.1f}%).")
        if p95_latency > 500.0:
            health = "ATENCION"
            warnings.append(f"Latencia p95 elevada ({p95_latency:.1f} ms).")

        if any(word in query for word in ("agentes", "catalogo", "catálogo", "lista", "modulos", "módulos")):
            summary = (
                f"Catálogo JARVIS activo con {len(catalog)} agentes integrados: "
                + ", ".join(agent_ids)
                + "."
            )
        else:
            summary = (
                f"Estado del núcleo JARVIS: {health}. Agentes activos: {len(catalog)}. "
                f"Ejecuciones registradas: {metrics.get('total_executions', 0)} "
                f"(éxito: {metrics.get('success_rate_pct', 0.0)}%, latencia promedio: "
                f"{metrics.get('avg_latency_ms', 0.0)} ms, p95: {p95_latency} ms)."
            )

        return AgentOutput(
            agent_id=self.contract.agent_id,
            version=self.contract.version,
            status=ExecutionStatus.SUCCESS,
            summary=summary,
            signal=agent_input.signal,
            metrics={
                "hub_health": health,
                "registered_agents_count": len(catalog),
                **metrics,
            },
            data={
                "registered_agents": agent_ids,
                "session_history_count": len(agent_input.session_context.get("history", [])),
            },
            warnings=warnings,
        )
