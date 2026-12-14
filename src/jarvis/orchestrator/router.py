"""Enrutador híbrido de intenciones para JARVIS (motor local determinista + LLM opcional)."""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass

from jarvis.config import JarvisSettings
from jarvis.models import NormalizedFrame
from jarvis.orchestrator.registry import AgentRegistry


@dataclass
class RoutingDecision:
    """Resultado de la decisión de enrutamiento tomada por JARVIS."""

    agents: list[str]
    mode: str
    reason: str


class HybridIntentRouter:
    """Decide qué agente o cadena de agentes debe atender una trama normalizada."""

    def __init__(self, registry: AgentRegistry, settings: JarvisSettings) -> None:
        self.registry = registry
        self.settings = settings

    def route(self, frame: NormalizedFrame) -> RoutingDecision:
        """Determina la secuencia de agentes respetando contratos y reglas de intención."""
        # 1. Pipeline explícito solicitado por el cliente
        if frame.pipeline:
            return RoutingDecision(
                agents=frame.pipeline,
                mode="explicit_pipeline",
                reason="Cadena de agentes solicitada explícitamente en la petición.",
            )

        # 2. Agente destino explícito
        if frame.target_agent:
            return RoutingDecision(
                agents=[frame.target_agent],
                mode="explicit_agent",
                reason=f"Agente '{frame.target_agent}' seleccionado explícitamente.",
            )

        # 3. Modo híbrido con LLM opcional (solo si está configurado en .env)
        if self.settings.llm_enabled and frame.clean_text:
            llm_decision = self._try_llm_routing(frame)
            if llm_decision is not None:
                return llm_decision

        # 4. Motor local determinista (100% operativo sin red ni API keys)
        return self._route_deterministic(frame)

    def _route_deterministic(self, frame: NormalizedFrame) -> RoutingDecision:
        """Clasificador determinista por palabras clave de PDS y modalidad de entrada."""
        text = frame.clean_text.lower()
        has_signal = frame.signal is not None

        wants_conditioning = any(
            k in text for k in ("acondicion", "normaliz", "dc", "nyquist", "limpi", "repar", "clipping")
        )
        wants_filter = any(
            k in text for k in ("filtr", "ruido", "snr", "pasa-bajo", "pasabajo", "lowpass", "highpass", "bandpass")
        )
        wants_spectral = any(
            k in text for k in ("espectr", "fft", "frecuenc", "audio", "wav", "armon", "armón", "ancho de banda")
        )
        wants_quant = any(
            k in text for k in ("cuantiz", "bits", "sqnr", "pcm", "submuestr", "aliasing", "codec")
        )
        wants_telemetry = any(
            k in text
            for k in ("estado", "metric", "métric", "latencia", "salud", "audit", "catalogo", "catálogo", "agentes")
        )

        # Si el usuario pide explícitamente el pipeline completo
        if any(k in text for k in ("completo", "cadena", "pipeline", "todo")) and has_signal:
            return RoutingDecision(
                agents=[
                    "signal_conditioning_agent",
                    "digital_filter_agent",
                    "spectral_analysis_agent",
                ],
                mode="local_deterministic",
                reason="Intención de procesamiento completo detectada: acondicionamiento → filtrado → FFT.",
            )

        selected: list[str] = []
        if has_signal:
            # Si hay señal y pide múltiples etapas, encadenamos en orden lógico de PDS
            if wants_conditioning or wants_filter or wants_spectral or wants_quant:
                if wants_conditioning or wants_filter or wants_spectral or wants_quant:
                    # Acondicionamiento previo siempre que haya advertencias de ingesta o se pida explícitamente
                    if wants_conditioning or frame.ingestion_warnings:
                        selected.append("signal_conditioning_agent")
                if wants_filter:
                    selected.append("digital_filter_agent")
                if wants_spectral:
                    selected.append("spectral_analysis_agent")
                if wants_quant:
                    selected.append("quantization_codec_agent")
            else:
                # Comportamiento por defecto ante una señal sin instrucción específica
                selected = ["signal_conditioning_agent", "spectral_analysis_agent"]
                return RoutingDecision(
                    agents=selected,
                    mode="local_deterministic",
                    reason="Señal recibida sin instrucción específica: flujo estándar acondicionamiento → FFT.",
                )

            if wants_telemetry:
                selected.append("telemetry_diagnostics_agent")

            # Eliminar duplicados preservando orden
            ordered = list(dict.fromkeys(selected))
            return RoutingDecision(
                agents=ordered,
                mode="local_deterministic",
                reason=f"Enrutamiento determinista basado en intención PDS hacia {ordered}.",
            )

        # Sin señal adjunta: consultas de telemetría/estado o comando general
        if wants_telemetry or not (wants_filter or wants_spectral or wants_quant or wants_conditioning):
            return RoutingDecision(
                agents=["telemetry_diagnostics_agent"],
                mode="local_deterministic",
                reason="Consulta textual/operativa enrutada al agente de diagnóstico y telemetría.",
            )

        # Si pide una operación DSP sin enviar señal, enrutamos al agente solicitado para que reporte el contrato
        if wants_filter:
            selected = ["digital_filter_agent"]
        elif wants_spectral:
            selected = ["spectral_analysis_agent"]
        elif wants_quant:
            selected = ["quantization_codec_agent"]
        else:
            selected = ["signal_conditioning_agent"]

        return RoutingDecision(
            agents=selected,
            mode="local_deterministic",
            reason=f"Intención DSP detectada sin señal adjunta; se despacha a {selected} para validación de contrato.",
        )

    def _try_llm_routing(self, frame: NormalizedFrame) -> RoutingDecision | None:
        """Adaptador opcional para enrutamiento asistido por Gemini API con fallback seguro a local."""
        if self.settings.llm_provider.lower() != "gemini":
            return None

        available = self.registry.list_ids()
        prompt = (
            "Eres el enrutador de JARVIS (Procesamiento Digital de Señales). "
            f"Agentes disponibles: {available}. "
            f"Petición del usuario: '{frame.clean_text}'. "
            f"Tiene señal adjunta: {frame.signal is not None}. "
            'Responde SOLO un JSON válido con el formato {"agents": ["..."], "reason": "..."}.'
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.llm_model}:generateContent?key={self.settings.llm_api_key}"
        )
        payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")

        try:
            with urllib.request.urlopen(req, timeout=self.settings.llm_timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
            start = raw_text.find("{")
            end = raw_text.rfind("}") + 1
            parsed = json.loads(raw_text[start:end])
            agents = [a for a in parsed.get("agents", []) if a in available]
            if agents:
                return RoutingDecision(
                    agents=agents,
                    mode="hybrid_llm",
                    reason=str(parsed.get("reason", "Enrutado mediante adaptador LLM híbrido.")),
                )
        except Exception:  # noqa: BLE001 - Fallback garantizado al motor local determinista
            return None

        return None
