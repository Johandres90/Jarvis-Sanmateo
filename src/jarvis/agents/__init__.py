"""Capa 3 de JARVIS: Suite de agentes especializados en Procesamiento Digital de Señales."""

from jarvis.agents.base import BaseAgent
from jarvis.agents.digital_filter import DigitalFilterAgent
from jarvis.agents.quantization_codec import QuantizationCodecAgent
from jarvis.agents.signal_conditioning import SignalConditioningAgent
from jarvis.agents.spectral_analysis import SpectralAnalysisAgent
from jarvis.agents.telemetry_diagnostics import TelemetryDiagnosticsAgent

__all__ = [
    "BaseAgent",
    "SignalConditioningAgent",
    "DigitalFilterAgent",
    "SpectralAnalysisAgent",
    "QuantizationCodecAgent",
    "TelemetryDiagnosticsAgent",
]
