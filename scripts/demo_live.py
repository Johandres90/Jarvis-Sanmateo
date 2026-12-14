"""Script de demostración automatizada en vivo para el núcleo JARVIS (PDS 01N25)."""

from __future__ import annotations

import io
import sys
import wave
from pathlib import Path

import numpy as np

# Asegura resolución del paquete src/ al ejecutar directamente con python scripts/demo_live.py
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from jarvis.api.app import _build_demo_request  # noqa: E402
from jarvis.orchestrator.core import JarvisOrchestrator  # noqa: E402


def _make_wav_bytes(freq_hz: float = 440.0, fs: int = 8000, duration_s: float = 0.25) -> bytes:
    """Genera un archivo WAV en memoria para demostrar la ingesta de audio PCM."""
    t = np.arange(0.0, duration_s, 1.0 / fs)
    samples = 0.8 * np.sin(2.0 * np.pi * freq_hz * t)
    pcm = (samples * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(fs)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def main() -> None:
    orchestrator = JarvisOrchestrator()
    print("=" * 84)
    print("DEMOSTRACIÓN EN VIVO — NÚCLEO ORQUESTADOR JARVIS (PDS · GRUPO 01N25 · FUSM)")
    print("=" * 84)
    print(f"Agentes registrados ({len(orchestrator.registry.list_ids())}): {', '.join(orchestrator.registry.list_ids())}\n")

    scenarios = [
        ("1. Cadena PDS Completa (Señal ruidosa -> Filtro FIR -> FFT)", "pipeline_noisy", 4),
        ("2. Cuantización 4 bits (SQNR bajo)", "quantization_compare", 4),
        ("3. Cuantización 12 bits (SQNR alto)", "quantization_compare", 12),
        ("4. Señal Degradada con muestras NaN (Recuperación controlada)", "degraded_nan", 4),
        ("5. Caso de Error Controlado (Frecuencia de corte > Nyquist)", "error_nyquist", 4),
        ("6. Comando de Texto: Auditoría y Telemetría", "telemetry_audit", 4),
    ]

    for title, key, bits in scenarios:
        req, _ = _build_demo_request(scenario=key, bits=bits)
        resp = orchestrator.handle_request(req)
        print(f"--- {title} ---")
        print(f"  Trace ID : {resp.trace_id}")
        print(f"  Modo     : {resp.routing_mode}")
        print(f"  Agentes  : {' -> '.join(resp.executed_agents) if resp.executed_agents else 'Ninguno'}")
        print(f"  Estado   : {resp.status.value.upper()} | Latencia total: {resp.total_latency_ms} ms")
        print(f"  Resumen  : {resp.summary}")
        if resp.warnings:
            print(f"  Alertas  : {'; '.join(resp.warnings)}")
        if resp.error_detail:
            print(f"  Error    : {resp.error_detail}")
        print()

    # Escenario 7: Audio WAV real
    wav_bytes = _make_wav_bytes(freq_hz=440.0)
    wav_resp = orchestrator.handle_wav(
        wav_bytes=wav_bytes,
        filename="tono_440hz_demo.wav",
        session_id="demo-clase-01n25",
        pipeline=["signal_conditioning_agent", "spectral_analysis_agent"],
    )
    print("--- 7. Ingesta y Análisis Espectral de Audio WAV (440 Hz) ---")
    print(f"  Estado   : {wav_resp.status.value.upper()} | Latencia total: {wav_resp.total_latency_ms} ms")
    print(f"  Resumen  : {wav_resp.summary}\n")

    # Resumen global de observabilidad
    metrics = orchestrator.observability.get_summary_metrics()
    print("=" * 84)
    print("MÉTRICAS ACUMULADAS EN CAPA 4 (OBSERVABILIDAD)")
    print("=" * 84)
    for k, v in metrics.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
