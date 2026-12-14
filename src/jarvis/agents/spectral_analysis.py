"""Agente 3: Análisis Espectral (FFT, ventaneo, densidad espectral de potencia y picos)."""

from __future__ import annotations

import numpy as np

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus


class SpectralAnalysisAgent(BaseAgent):
    """Calcula el espectro en frecuencia mediante FFT y extrae componentes dominantes y ancho de banda."""

    @property
    def contract(self) -> AgentContract:
        return AgentContract(
            agent_id="spectral_analysis_agent",
            name="Agente de Análisis Espectral (FFT y Audio)",
            version="1.0.0",
            authors="Equipo PDS 01N25 (FUSM)",
            integration_date="2026-12-14",
            role="Transformar señales discretas y audios WAV al dominio de la frecuencia mediante FFT para identificar frecuencias dominantes, centroide espectral y ancho de banda.",
            signal_domain="Dominio de la frecuencia (FFT / Densidad Espectral de Potencia)",
            input_types=["SignalPayload (señal temporal o audio WAV decodificado)"],
            output_types=["Picos espectrales (Hz, magnitud)", "Centroide y ancho de banda", "Curva FFT para visualización"],
            processing_stages=[
                "1. Aplicación de ventana espectral (Hann, Hamming o Rectangular) para reducir fuga espectral.",
                "2. Cálculo de la Transformada Rápida de Fourier real (rFFT) y magnitud normalizada.",
                "3. Extracción de picos de frecuencia dominantes, centroide espectral y ancho de banda al 90%.",
                "4. Compresión de puntos espectrales para graficación eficiente en el dashboard.",
            ],
            required_parameters=["signal"],
            optional_parameters=[
                "window (hann|hamming|rectangular, default=hann)",
                "top_k_peaks (int, default=3)",
            ],
            env_dependencies=[],
            failure_handling=(
                "Valida señal finita y longitud mínima (>= 8 muestras) antes de calcular rFFT; ante datos "
                "insuficientes devuelve ERROR controlado."
            ),
        )

    def process(self, agent_input: AgentInput) -> AgentOutput:
        if agent_input.signal is None or len(agent_input.signal.samples) < 8:
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="Se requieren al menos 8 muestras válidas para calcular el espectro FFT.",
                error_detail="Señal ausente o con longitud inferior a 8 muestras.",
            )

        arr = np.asarray(agent_input.signal.samples, dtype=np.float64)
        if not np.all(np.isfinite(arr)):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="No se puede calcular la FFT sobre muestras NaN/Inf. Acondicione la señal primero.",
                error_detail="Muestras no finitas en análisis espectral.",
            )

        fs = float(agent_input.signal.sample_rate_hz)
        params = agent_input.parameters
        window_name = str(params.get("window", "hann")).lower()
        top_k = max(1, min(10, int(params.get("top_k_peaks", 3))))

        n = len(arr)
        if window_name == "hamming":
            win = np.hamming(n)
        elif window_name == "rectangular":
            win = np.ones(n, dtype=np.float64)
        else:
            window_name = "hann"
            win = np.hanning(n)

        windowed = arr * win
        coherent_gain = float(np.mean(win)) if np.mean(win) > 1e-12 else 1.0
        fft_vals = np.fft.rfft(windowed)
        freqs = np.fft.rfftfreq(n, d=1.0 / fs)
        magnitudes = (2.0 / (n * coherent_gain)) * np.abs(fft_vals)
        if len(magnitudes) > 0:
            magnitudes[0] /= 2.0

        psd = magnitudes**2
        total_power = float(np.sum(psd))

        # Detección de picos locales (excluyendo DC en índice 0)
        peak_indices: list[int] = []
        if len(magnitudes) > 2:
            for idx in range(1, len(magnitudes) - 1):
                if magnitudes[idx] >= magnitudes[idx - 1] and magnitudes[idx] >= magnitudes[idx + 1]:
                    peak_indices.append(idx)
            peak_indices.sort(key=lambda i: float(magnitudes[i]), reverse=True)
        elif len(magnitudes) > 1:
            peak_indices = [1]

        top_peaks = [
            {
                "frequency_hz": round(float(freqs[i]), 2),
                "magnitude": round(float(magnitudes[i]), 5),
            }
            for i in peak_indices[:top_k]
        ]

        dominant_freq_hz = top_peaks[0]["frequency_hz"] if top_peaks else 0.0
        spectral_centroid_hz = (
            float(np.sum(freqs * psd) / total_power) if total_power > 1e-12 else 0.0
        )

        # Ancho de banda efectivo (frecuencia que acumula el 90% de la energía espectral)
        if total_power > 1e-12:
            cumulative = np.cumsum(psd) / total_power
            bw_idx = int(np.searchsorted(cumulative, 0.90))
            bw_idx = min(bw_idx, len(freqs) - 1)
            bandwidth_90_hz = float(freqs[bw_idx])
        else:
            bandwidth_90_hz = 0.0

        # Submuestreo de puntos del espectro para respuesta JSON ligera (máx. 180 puntos)
        step = max(1, len(freqs) // 180)
        spectrum_freqs = np.round(freqs[::step], 2).tolist()
        spectrum_mags = np.round(magnitudes[::step], 5).tolist()

        metrics = {
            "window": window_name,
            "frequency_resolution_hz": round(fs / n, 3),
            "dominant_frequency_hz": dominant_freq_hz,
            "spectral_centroid_hz": round(spectral_centroid_hz, 2),
            "bandwidth_90_pct_hz": round(bandwidth_90_hz, 2),
            "total_spectral_power": round(total_power, 6),
            "top_peaks": top_peaks,
        }

        peaks_str = ", ".join(f"{p['frequency_hz']} Hz ({p['magnitude']:.3f})" for p in top_peaks)
        summary = (
            f"Análisis FFT ({window_name}, Δf={fs / n:.2f} Hz): frecuencia dominante en {dominant_freq_hz:.2f} Hz, "
            f"ancho de banda (90%)={bandwidth_90_hz:.2f} Hz. Picos principales: {peaks_str or 'ninguno'}."
        )

        return AgentOutput(
            agent_id=self.contract.agent_id,
            version=self.contract.version,
            status=ExecutionStatus.SUCCESS,
            summary=summary,
            signal=agent_input.signal,
            metrics=metrics,
            data={
                "spectrum_frequencies_hz": spectrum_freqs,
                "spectrum_magnitudes": spectrum_mags,
            },
        )
