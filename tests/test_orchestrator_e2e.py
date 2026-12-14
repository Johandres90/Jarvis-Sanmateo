"""Pruebas de integración extremo a extremo (E2E) del núcleo orquestador JARVIS."""

from __future__ import annotations

import numpy as np

from jarvis.models import ExecutionStatus, IngestionRequest, InputModality, SignalPayload


def test_full_pipeline_routing_and_observability(orchestrator) -> None:
    fs = 1000.0
    t = np.arange(0.0, 0.5, 1.0 / fs)
    sig = np.sin(2.0 * np.pi * 50.0 * t) + 0.5 * np.sin(2.0 * np.pi * 250.0 * t) + 0.3

    req = IngestionRequest(
        session_id="e2e-session",
        modality=InputModality.SIGNAL,
        text="Ejecutar cadena completa: acondicionar, filtrar ruido y analizar espectro FFT",
        signal=SignalPayload(samples=sig.tolist(), sample_rate_hz=fs, label="e2e_sig"),
        parameters={"filter_type": "lowpass", "cutoff_hz": 100.0, "num_taps": 51},
    )
    resp = orchestrator.handle_request(req)

    assert resp.status == ExecutionStatus.SUCCESS
    assert resp.executed_agents == [
        "signal_conditioning_agent",
        "digital_filter_agent",
        "spectral_analysis_agent",
    ]
    assert abs(resp.consolidated_metrics["spectral_analysis_agent"]["dominant_frequency_hz"] - 50.0) <= 3.0

    # Verificar registro en Capa 4 (Observabilidad)
    traces = orchestrator.observability.list_traces(limit=10)
    assert len(traces) == 1
    assert traces[0]["trace_id"] == resp.trace_id


def test_text_command_routes_to_telemetry_agent(orchestrator) -> None:
    req = IngestionRequest(
        session_id="e2e-session",
        modality=InputModality.TEXT_COMMAND,
        text="Mostrar catálogo de agentes y estado de salud de JARVIS",
    )
    resp = orchestrator.handle_request(req)
    assert resp.status == ExecutionStatus.SUCCESS
    assert resp.executed_agents == ["telemetry_diagnostics_agent"]
    assert resp.consolidated_metrics["telemetry_diagnostics_agent"]["registered_agents_count"] == 5


def test_unknown_agent_returns_controlled_error(orchestrator) -> None:
    req = IngestionRequest(
        session_id="e2e-session",
        modality=InputModality.TEXT_COMMAND,
        text="Probar agente inexistente",
        target_agent="non_existent_agent",
    )
    resp = orchestrator.handle_request(req)
    assert resp.status == ExecutionStatus.ERROR
    assert "no registrado" in (resp.error_detail or "").lower()
