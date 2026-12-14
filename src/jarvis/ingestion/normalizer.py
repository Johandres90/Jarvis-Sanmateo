"""Normalizador de entradas (texto, señales discretas y archivos WAV) para la Capa 1 de JARVIS."""

from __future__ import annotations

import io
import math
import time
import wave
from typing import Any

import numpy as np

from jarvis.config import JarvisSettings
from jarvis.models import IngestionRequest, InputModality, NormalizedFrame, SignalPayload


class IngestionLayer:
    """Recibe, valida, sanea y normaliza entradas heterogéneas antes del enrutamiento en JARVIS."""

    def __init__(self, settings: JarvisSettings) -> None:
        self.settings = settings

    def ingest(self, request: IngestionRequest) -> NormalizedFrame:
        """Valida y normaliza una petición de entrada midiendo su latencia de acondicionamiento."""
        t0 = time.perf_counter()
        warnings: list[str] = []

        clean_text = (request.text or "").strip()
        if len(clean_text) > 4000:
            clean_text = clean_text[:4000]
            warnings.append("Texto truncado a 4000 caracteres para proteger la ventana de procesamiento.")

        pipeline = [agent.strip() for agent in (request.pipeline or []) if agent and agent.strip()]
        target_agent = request.target_agent.strip() if request.target_agent else None

        # Validación de presencia de contenido mínimo
        if not clean_text and request.signal is None and not target_agent and not pipeline:
            return self._build_invalid_frame(
                request=request,
                t0=t0,
                error="Trama vacía: se requiere texto/comando, una señal discreta o un agente/pipeline destino.",
            )

        normalized_signal: SignalPayload | None = None
        if request.signal is not None:
            normalized_signal, sig_warnings, sig_error = self._validate_signal(request.signal)
            warnings.extend(sig_warnings)
            if sig_error is not None:
                return self._build_invalid_frame(
                    request=request,
                    t0=t0,
                    error=sig_error,
                    warnings=warnings,
                )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return NormalizedFrame(
            session_id=request.session_id.strip() or "default-session",
            modality=request.modality,
            clean_text=clean_text,
            target_agent=target_agent,
            pipeline=pipeline,
            signal=normalized_signal,
            parameters=dict(request.parameters),
            ingestion_warnings=warnings,
            ingestion_latency_ms=latency_ms,
            is_valid=True,
            validation_error=None,
        )

    def ingest_wav_bytes(
        self,
        wav_bytes: bytes,
        filename: str = "audio.wav",
        session_id: str = "default-session",
        text: str = "Analizar espectro de archivo WAV",
        pipeline: list[str] | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> NormalizedFrame:
        """Decodifica un archivo WAV PCM (8 o 16 bits) a una señal normalizada en [-1, 1]."""
        t0 = time.perf_counter()
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                sample_rate = float(wf.getframerate())
                n_frames = wf.getnframes()
                raw_frames = wf.readframes(n_frames)
        except (wave.Error, EOFError, ValueError) as exc:
            req = IngestionRequest(session_id=session_id, modality=InputModality.AUDIO_WAV, text=text)
            return self._build_invalid_frame(
                request=req,
                t0=t0,
                error=f"Archivo WAV corrupto o formato no soportado ({filename}): {exc}",
            )

        if n_frames == 0:
            req = IngestionRequest(session_id=session_id, modality=InputModality.AUDIO_WAV, text=text)
            return self._build_invalid_frame(
                request=req,
                t0=t0,
                error=f"El archivo WAV '{filename}' no contiene muestras de audio.",
            )

        if sampwidth == 2:
            data = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float64) / 32768.0
        elif sampwidth == 1:
            data = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
        else:
            req = IngestionRequest(session_id=session_id, modality=InputModality.AUDIO_WAV, text=text)
            return self._build_invalid_frame(
                request=req,
                t0=t0,
                error=f"Profundidad de bits WAV no soportada ({sampwidth * 8} bits). Use PCM 8 o 16 bits.",
            )

        warnings: list[str] = []
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1)
            warnings.append(f"Audio multicanal ({channels} canales) mezclado a mono para análisis PDS.")

        if len(data) > self.settings.max_signal_length:
            data = data[: self.settings.max_signal_length]
            warnings.append(
                f"Señal WAV recortada a {self.settings.max_signal_length} muestras por límite de memoria."
            )

        signal = SignalPayload(
            samples=data.tolist(),
            sample_rate_hz=sample_rate,
            label=filename,
            unit="normalized_pcm",
            metadata={"source": "wav", "channels": channels, "sample_width_bytes": sampwidth},
        )
        req = IngestionRequest(
            session_id=session_id,
            modality=InputModality.AUDIO_WAV,
            text=text,
            pipeline=pipeline,
            signal=signal,
            parameters=parameters or {},
        )
        frame = self.ingest(req)
        frame.ingestion_warnings = warnings + frame.ingestion_warnings
        return frame

    def _validate_signal(self, signal: SignalPayload) -> tuple[SignalPayload | None, list[str], str | None]:
        """Verifica integridad básica de muestras, frecuencia de muestreo y valores no finitos."""
        warnings: list[str] = []

        if signal.sample_rate_hz <= 0 or not math.isfinite(signal.sample_rate_hz):
            return None, warnings, f"Frecuencia de muestreo inválida (fs={signal.sample_rate_hz} Hz). Debe ser > 0."

        if len(signal.samples) == 0:
            return None, warnings, "La señal de entrada no contiene muestras (longitud = 0)."

        if len(signal.samples) > self.settings.max_signal_length:
            return (
                None,
                warnings,
                f"La señal excede el máximo permitido ({len(signal.samples)} > {self.settings.max_signal_length}).",
            )

        arr = np.asarray(signal.samples, dtype=np.float64)
        non_finite_mask = ~np.isfinite(arr)
        non_finite_count = int(np.sum(non_finite_mask))

        if non_finite_count == len(arr):
            return None, warnings, "Señal completamente corrupta: todas las muestras son NaN o Inf."

        if non_finite_count > 0:
            ratio = non_finite_count / len(arr)
            if ratio > 0.25:
                return (
                    None,
                    warnings,
                    f"Señal severamente degradada: {non_finite_count} muestras ({ratio * 100:.1f}%) son NaN/Inf.",
                )
            warnings.append(
                f"Capa de Ingesta detectó {non_finite_count} muestras no finitas (NaN/Inf); "
                "se conservaron marcadas para saneamiento por interpolación en el agente de acondicionamiento."
            )

        return signal, warnings, None

    def _build_invalid_frame(
        self,
        request: IngestionRequest,
        t0: float,
        error: str,
        warnings: list[str] | None = None,
    ) -> NormalizedFrame:
        """Construye una trama marcada como inválida conservando trazabilidad de latencia."""
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return NormalizedFrame(
            session_id=request.session_id.strip() or "default-session",
            modality=request.modality,
            clean_text=(request.text or "").strip(),
            target_agent=request.target_agent,
            pipeline=list(request.pipeline or []),
            signal=None,
            parameters=dict(request.parameters),
            ingestion_warnings=warnings or [],
            ingestion_latency_ms=latency_ms,
            is_valid=False,
            validation_error=error,
        )
