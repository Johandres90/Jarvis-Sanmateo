"""Aplicación FastAPI del núcleo JARVIS con endpoints REST, escenarios demo y dashboard web."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from jarvis.config import JarvisSettings, load_settings
from jarvis.models import IngestionRequest, InputModality, SignalPayload
from jarvis.orchestrator.core import JarvisOrchestrator


def _build_demo_request(scenario: str, bits: int = 4) -> tuple[IngestionRequest, list[float] | None]:
    """Construye señales sintéticas reproducibles para los escenarios de demostración en vivo."""
    rng = np.random.default_rng(seed=2026)
    fs = 1000.0
    t = np.arange(0.0, 0.5, 1.0 / fs)  # 500 muestras (0.5 s)

    if scenario == "pipeline_noisy":
        clean = np.sin(2.0 * np.pi * 50.0 * t)
        interference = 0.6 * np.sin(2.0 * np.pi * 220.0 * t)
        noise = rng.normal(0.0, 0.35, size=len(t))
        noisy = clean + interference + noise + 0.45  # incluye offset DC
        req = IngestionRequest(
            session_id="demo-clase-01n25",
            modality=InputModality.SIGNAL,
            text="Ejecutar cadena completa: acondicionar, filtrar ruido pasa-bajos y analizar espectro FFT",
            signal=SignalPayload(
                samples=np.round(noisy, 6).tolist(),
                sample_rate_hz=fs,
                label="seno_50hz_con_ruido_220hz",
            ),
            parameters={
                "filter_type": "lowpass",
                "cutoff_hz": 90.0,
                "num_taps": 61,
                "window": "hamming",
                "expected_max_freq_hz": 250.0,
                "reference_clean_samples": np.round(clean, 6).tolist(),
            },
        )
        return req, np.round(noisy, 6).tolist()

    if scenario == "quantization_compare":
        sig = np.sin(2.0 * np.pi * 40.0 * t) + 0.3 * np.sin(2.0 * np.pi * 120.0 * t)
        req = IngestionRequest(
            session_id="demo-clase-01n25",
            modality=InputModality.SIGNAL,
            text=f"Cuantizar señal a {bits} bits y calcular SQNR y tasa PCM",
            pipeline=["signal_conditioning_agent", "quantization_codec_agent", "spectral_analysis_agent"],
            signal=SignalPayload(
                samples=np.round(sig, 6).tolist(),
                sample_rate_hz=fs,
                label="seno_compuesto_40_120hz",
            ),
            parameters={"bits": bits, "downsample_factor": 1},
        )
        return req, np.round(sig, 6).tolist()

    if scenario == "degraded_nan":
        sig = np.sin(2.0 * np.pi * 60.0 * t) + 0.8  # con offset DC
        corrupted = sig.astype(np.float64).copy()
        # Inyectar 12 muestras corruptas (NaN) simulando pérdida de paquetes en canal
        corrupted[[15, 42, 43, 120, 180, 210, 250, 310, 311, 390, 420, 470]] = np.nan
        req = IngestionRequest(
            session_id="demo-clase-01n25",
            modality=InputModality.SIGNAL,
            text="Acondicionar señal degradada con muestras perdidas y analizar espectro FFT",
            pipeline=["signal_conditioning_agent", "spectral_analysis_agent"],
            signal=SignalPayload(
                samples=[float(x) for x in corrupted],
                sample_rate_hz=fs,
                label="senal_60hz_con_nan",
            ),
            parameters={"expected_max_freq_hz": 60.0},
        )
        # Para graficación en JSON seguro, reemplazamos NaN por 0 en vista previa cruda
        raw_preview = [0.0 if not np.isfinite(x) else round(float(x), 6) for x in corrupted]
        return req, raw_preview

    if scenario == "error_nyquist":
        sig = np.sin(2.0 * np.pi * 80.0 * t)
        req = IngestionRequest(
            session_id="demo-clase-01n25",
            modality=InputModality.SIGNAL,
            text="Intentar filtrar señal con frecuencia de corte por encima de Nyquist (caso de error)",
            target_agent="digital_filter_agent",
            signal=SignalPayload(
                samples=np.round(sig, 6).tolist(),
                sample_rate_hz=fs,
                label="senal_prueba_error_corte",
            ),
            parameters={"filter_type": "lowpass", "cutoff_hz": 650.0, "num_taps": 51},
        )
        return req, np.round(sig, 6).tolist()

    if scenario == "telemetry_audit":
        req = IngestionRequest(
            session_id="demo-clase-01n25",
            modality=InputModality.TEXT_COMMAND,
            text="Mostrar estado de salud, latencias y métricas de auditoría del núcleo JARVIS",
        )
        return req, None

    raise ValueError(f"Escenario demo desconocido: '{scenario}'.")


def create_app(settings: JarvisSettings | None = None) -> FastAPI:
    """Fábrica de la aplicación FastAPI (permite inyectar configuración aislada en pruebas)."""
    cfg = settings or load_settings()
    orchestrator = JarvisOrchestrator(settings=cfg)

    app = FastAPI(
        title="JARVIS — Núcleo Orquestador de Agentes PDS (FUSM 01N25)",
        version="1.0.0",
        description="Arquitectura centralizada de 4 capas para Procesamiento Digital de Señales.",
    )
    app.state.orchestrator = orchestrator

    web_dir = Path(__file__).resolve().parent.parent / "web"
    if web_dir.exists():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_dashboard() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "JARVIS-PDS-01N25",
            "orchestrator_mode": orchestrator.settings.orchestrator_mode,
            "llm_enabled": orchestrator.settings.llm_enabled,
            "registered_agents": len(orchestrator.registry.list_ids()),
        }

    @app.get("/api/agents")
    def list_agents() -> dict[str, Any]:
        return {
            "count": len(orchestrator.registry.list_ids()),
            "agents": orchestrator.registry.list_contracts_dict(),
        }

    @app.post("/api/orchestrate")
    def orchestrate(request: IngestionRequest) -> dict[str, Any]:
        response = orchestrator.handle_request(request)
        return response.model_dump()

    @app.post("/api/upload-wav")
    async def upload_wav(
        file: UploadFile = File(...),
        session_id: str = Form("demo-clase-01n25"),
        text: str = Form("Acondicionar, filtrar y analizar espectro de archivo WAV"),
        cutoff_hz: float | None = Form(None),
    ) -> dict[str, Any]:
        raw_bytes = await file.read()
        params: dict[str, Any] = {}
        pipeline = ["signal_conditioning_agent", "spectral_analysis_agent"]
        if cutoff_hz is not None and cutoff_hz > 0:
            params["filter_type"] = "lowpass"
            params["cutoff_hz"] = cutoff_hz
            pipeline = [
                "signal_conditioning_agent",
                "digital_filter_agent",
                "spectral_analysis_agent",
            ]
        response = orchestrator.handle_wav(
            wav_bytes=raw_bytes,
            filename=file.filename or "audio.wav",
            session_id=session_id,
            text=text,
            pipeline=pipeline,
            parameters=params,
        )
        return response.model_dump()

    @app.post("/api/demo/{scenario}")
    def run_demo_scenario(scenario: str, bits: int = 4) -> dict[str, Any]:
        try:
            req, raw_input_samples = _build_demo_request(scenario=scenario, bits=bits)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        response = orchestrator.handle_request(req)
        payload = response.model_dump()
        payload["demo_raw_input_preview"] = raw_input_samples[:250] if raw_input_samples else None
        return payload

    @app.get("/api/metrics")
    def get_metrics() -> dict[str, Any]:
        return orchestrator.observability.get_summary_metrics()

    @app.get("/api/traces")
    def get_traces(limit: int = 25) -> dict[str, Any]:
        safe_limit = max(1, min(200, limit))
        traces = orchestrator.observability.list_traces(limit=safe_limit)
        return {"count": len(traces), "traces": traces}

    return app


app = create_app()
