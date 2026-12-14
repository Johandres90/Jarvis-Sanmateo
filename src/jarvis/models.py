"""Contratos de datos tipados (Pydantic) compartidos por las 4 capas de JARVIS."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Devuelve la marca de tiempo actual en formato ISO-8601 UTC."""
    return datetime.now(timezone.utc).isoformat()


class InputModality(str, Enum):
    """Tipos de señal o trama admitidos en la capa de ingesta."""

    SIGNAL = "signal"
    AUDIO_WAV = "audio_wav"
    TEXT_COMMAND = "text_command"
    EVENT = "event"


class ExecutionStatus(str, Enum):
    """Estados posibles de una ejecución individual o encadenada."""

    SUCCESS = "success"
    DEGRADED = "degraded"
    ERROR = "error"


class SignalPayload(BaseModel):
    """Representación estandarizada de una señal discreta en el dominio del tiempo."""

    samples: list[float] = Field(default_factory=list, description="Muestras discretas x[n]")
    sample_rate_hz: float = Field(default=1000.0, description="Frecuencia de muestreo fs en Hz")
    label: str = Field(default="signal_input", description="Etiqueta descriptiva de la señal")
    unit: str = Field(default="amplitude", description="Unidad física o de amplitud")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Metadatos técnicos adicionales")


class IngestionRequest(BaseModel):
    """Petición cruda recibida desde API, CLI o dashboard antes de la normalización."""

    session_id: str = Field(default="default-session", description="Identificador de contexto de sesión")
    modality: InputModality = Field(default=InputModality.TEXT_COMMAND)
    text: str | None = Field(default=None, description="Instrucción, consulta o comando en lenguaje natural")
    target_agent: str | None = Field(default=None, description="Agente explícito opcional")
    pipeline: list[str] | None = Field(default=None, description="Cadena explícita de agentes a ejecutar")
    signal: SignalPayload | None = Field(default=None, description="Señal discreta opcional")
    parameters: dict[str, Any] = Field(default_factory=dict, description="Parámetros específicos de PDS")


class NormalizedFrame(BaseModel):
    """Trama validada y acondicionada por la Capa 1 (Ingesta) lista para orquestación."""

    trace_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    session_id: str
    modality: InputModality
    clean_text: str = ""
    target_agent: str | None = None
    pipeline: list[str] = Field(default_factory=list)
    signal: SignalPayload | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    ingestion_warnings: list[str] = Field(default_factory=list)
    ingestion_latency_ms: float = 0.0
    is_valid: bool = True
    validation_error: str | None = None


class AgentContract(BaseModel):
    """Ficha técnica estandarizada exigida por la rúbrica para cada agente en JARVIS."""

    agent_id: str
    name: str
    version: str
    authors: str
    integration_date: str
    role: str
    signal_domain: str
    input_types: list[str]
    output_types: list[str]
    processing_stages: list[str]
    required_parameters: list[str]
    optional_parameters: list[str]
    env_dependencies: list[str]
    failure_handling: str
    integration_status: str = "Integrado, probado en flujo completo y documentado"


class AgentInput(BaseModel):
    """Contrato de entrada uniforme entregado por JARVIS a cualquier agente."""

    trace_id: str
    session_id: str
    text: str = ""
    signal: SignalPayload | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    session_context: dict[str, Any] = Field(default_factory=dict)


class AgentOutput(BaseModel):
    """Contrato de salida uniforme devuelto por cualquier agente hacia JARVIS."""

    agent_id: str
    version: str
    status: ExecutionStatus
    summary: str
    signal: SignalPayload | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    error_detail: str | None = None
    latency_ms: float = 0.0


class OrchestrationResponse(BaseModel):
    """Respuesta consolidada devuelta por el núcleo JARVIS al cliente."""

    trace_id: str
    session_id: str
    timestamp_utc: str = Field(default_factory=utc_now_iso)
    status: ExecutionStatus
    routing_mode: str
    routing_reason: str
    executed_agents: list[str]
    summary: str
    consolidated_metrics: dict[str, Any] = Field(default_factory=dict)
    agent_results: list[AgentOutput] = Field(default_factory=list)
    final_signal: SignalPayload | None = None
    warnings: list[str] = Field(default_factory=list)
    error_detail: str | None = None
    total_latency_ms: float = 0.0


class TraceRecord(BaseModel):
    """Registro persistente de auditoría en la Capa 4 (Observabilidad)."""

    trace_id: str
    timestamp_utc: str
    session_id: str
    modality: str
    routing_mode: str
    executed_agents: list[str]
    status: ExecutionStatus
    total_latency_ms: float
    ingestion_latency_ms: float
    summary: str
    error_detail: str | None = None
    metrics_snapshot: dict[str, Any] = Field(default_factory=dict)
