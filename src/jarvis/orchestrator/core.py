"""Núcleo orquestador central JARVIS: coordina ingesta, enrutamiento, agentes y observabilidad."""

from __future__ import annotations

import time
from typing import Any

from jarvis.agents import (
    DigitalFilterAgent,
    QuantizationCodecAgent,
    SignalConditioningAgent,
    SpectralAnalysisAgent,
    TelemetryDiagnosticsAgent,
)
from jarvis.config import JarvisSettings, load_settings
from jarvis.ingestion.normalizer import IngestionLayer
from jarvis.models import (
    AgentInput,
    AgentOutput,
    ExecutionStatus,
    IngestionRequest,
    NormalizedFrame,
    OrchestrationResponse,
    TraceRecord,
)
from jarvis.observability.tracker import ObservabilityTracker
from jarvis.orchestrator.registry import AgentRegistry
from jarvis.orchestrator.router import HybridIntentRouter
from jarvis.orchestrator.session import SessionManager


class JarvisOrchestrator:
    """Orquestador central que unifica las 4 capas de la arquitectura JARVIS."""

    def __init__(self, settings: JarvisSettings | None = None) -> None:
        self.settings = settings or load_settings()
        self.ingestion = IngestionLayer(self.settings)
        self.observability = ObservabilityTracker(self.settings.db_path, self.settings.jsonl_path)
        self.registry = AgentRegistry()
        self.sessions = SessionManager()
        self._register_default_agents()
        self.router = HybridIntentRouter(self.registry, self.settings)

    def _register_default_agents(self) -> None:
        """Registra los 5 agentes especializados de Procesamiento Digital de Señales."""
        self.registry.register(SignalConditioningAgent())
        self.registry.register(DigitalFilterAgent())
        self.registry.register(SpectralAnalysisAgent())
        self.registry.register(QuantizationCodecAgent())
        self.registry.register(
            TelemetryDiagnosticsAgent(
                metrics_provider=self.observability.get_summary_metrics,
                catalog_provider=self.registry.list_contracts_dict,
            )
        )

    def handle_request(self, request: IngestionRequest) -> OrchestrationResponse:
        """Procesa una petición completa desde la Capa 1 hasta la Capa 4."""
        frame = self.ingestion.ingest(request)
        return self.execute_frame(frame)

    def handle_wav(
        self,
        wav_bytes: bytes,
        filename: str = "audio.wav",
        session_id: str = "default-session",
        text: str = "Acondicionar y analizar espectro de archivo WAV",
        pipeline: list[str] | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> OrchestrationResponse:
        """Procesa un archivo de audio WAV a través de la cadena completa de JARVIS."""
        frame = self.ingestion.ingest_wav_bytes(
            wav_bytes=wav_bytes,
            filename=filename,
            session_id=session_id,
            text=text,
            pipeline=pipeline,
            parameters=parameters,
        )
        return self.execute_frame(frame)

    def execute_frame(self, frame: NormalizedFrame) -> OrchestrationResponse:
        """Ejecuta una trama normalizada, coordina agentes, consolida resultados y registra la traza."""
        t0 = time.perf_counter()

        # 1. Validación de errores detectados en la Capa 1 (Ingesta)
        if not frame.is_valid:
            total_ms = round(frame.ingestion_latency_ms + (time.perf_counter() - t0) * 1000.0, 3)
            response = OrchestrationResponse(
                trace_id=frame.trace_id,
                session_id=frame.session_id,
                status=ExecutionStatus.ERROR,
                routing_mode="rejected_at_ingestion",
                routing_reason="Trama rechazada en Capa 1 por fallo de validación o señal irrecuperable.",
                executed_agents=[],
                summary=f"Error de ingesta: {frame.validation_error}",
                warnings=list(frame.ingestion_warnings),
                error_detail=frame.validation_error,
                total_latency_ms=total_ms,
            )
            self._record_trace(frame, response)
            return response

        # 2. Enrutamiento en Capa 2
        decision = self.router.route(frame)
        unknown_agents = [a for a in decision.agents if not self.registry.exists(a)]
        if unknown_agents:
            total_ms = round(frame.ingestion_latency_ms + (time.perf_counter() - t0) * 1000.0, 3)
            err_msg = f"Agente(s) no registrado(s) en JARVIS: {', '.join(unknown_agents)}."
            response = OrchestrationResponse(
                trace_id=frame.trace_id,
                session_id=frame.session_id,
                status=ExecutionStatus.ERROR,
                routing_mode=decision.mode,
                routing_reason=decision.reason,
                executed_agents=[],
                summary=err_msg,
                warnings=list(frame.ingestion_warnings),
                error_detail=err_msg,
                total_latency_ms=total_ms,
            )
            self._record_trace(frame, response)
            return response

        # 3. Recuperación de contexto de sesión (si no trae señal pero la sesión tiene una reciente)
        session_context = self.sessions.get_context(frame.session_id)
        current_signal = frame.signal
        warnings = list(frame.ingestion_warnings)
        if current_signal is None and bool(frame.parameters.get("use_session_signal", False)):
            current_signal = self.sessions.get_last_signal(frame.session_id)
            if current_signal is not None:
                warnings.append(f"Se reutilizó la última señal de la sesión '{frame.session_id}'.")

        # 4. Ejecución secuencial de la cadena de agentes (Capa 3)
        agent_results: list[AgentOutput] = []
        consolidated_metrics: dict[str, Any] = {
            "ingestion_latency_ms": frame.ingestion_latency_ms,
            "agents_latency_ms": {},
        }
        overall_status = ExecutionStatus.SUCCESS
        error_detail: str | None = None

        for agent_id in decision.agents:
            agent = self.registry.get(agent_id)
            assert agent is not None

            agent_input = AgentInput(
                trace_id=frame.trace_id,
                session_id=frame.session_id,
                text=frame.clean_text,
                signal=current_signal,
                parameters=frame.parameters,
                session_context=session_context,
            )
            output = agent.execute(agent_input)
            agent_results.append(output)
            consolidated_metrics["agents_latency_ms"][agent_id] = output.latency_ms
            consolidated_metrics[agent_id] = output.metrics
            warnings.extend(output.warnings)

            if output.signal is not None:
                current_signal = output.signal

            if output.status == ExecutionStatus.ERROR:
                overall_status = ExecutionStatus.ERROR
                error_detail = output.error_detail or output.summary
                break
            if output.status == ExecutionStatus.DEGRADED and overall_status == ExecutionStatus.SUCCESS:
                overall_status = ExecutionStatus.DEGRADED

        # 5. Consolidación de respuesta
        executed_agents = [res.agent_id for res in agent_results]
        summary_parts = [f"[{res.agent_id}] {res.summary}" for res in agent_results]
        consolidated_summary = " | ".join(summary_parts) if summary_parts else "Sin agentes ejecutados."
        total_ms = round(frame.ingestion_latency_ms + (time.perf_counter() - t0) * 1000.0, 3)

        response = OrchestrationResponse(
            trace_id=frame.trace_id,
            session_id=frame.session_id,
            status=overall_status,
            routing_mode=decision.mode,
            routing_reason=decision.reason,
            executed_agents=executed_agents,
            summary=consolidated_summary,
            consolidated_metrics=consolidated_metrics,
            agent_results=agent_results,
            final_signal=current_signal,
            warnings=warnings,
            error_detail=error_detail,
            total_latency_ms=total_ms,
        )

        # 6. Actualización de sesión y registro en Capa 4 (Observabilidad)
        self.sessions.update(
            session_id=frame.session_id,
            trace_id=frame.trace_id,
            executed_agents=executed_agents,
            status=overall_status.value,
            summary=consolidated_summary,
            final_signal=current_signal if overall_status != ExecutionStatus.ERROR else None,
        )
        self._record_trace(frame, response)
        return response

    def _record_trace(self, frame: NormalizedFrame, response: OrchestrationResponse) -> None:
        """Persiste la traza completa en SQLite y JSONL."""
        trace = TraceRecord(
            trace_id=frame.trace_id,
            timestamp_utc=response.timestamp_utc,
            session_id=frame.session_id,
            modality=frame.modality.value,
            routing_mode=response.routing_mode,
            executed_agents=response.executed_agents,
            status=response.status,
            total_latency_ms=response.total_latency_ms,
            ingestion_latency_ms=frame.ingestion_latency_ms,
            summary=response.summary,
            error_detail=response.error_detail,
            metrics_snapshot=response.consolidated_metrics,
        )
        self.observability.record(trace)
