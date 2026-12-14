"""Agente 2: Filtrado Digital FIR (pasa-bajos, pasa-altos, pasa-banda y media móvil) y SNR."""

from __future__ import annotations

import numpy as np

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus, SignalPayload


def _design_fir_kernel(
    filter_type: str,
    sample_rate_hz: float,
    cutoff_hz: float,
    high_cutoff_hz: float | None,
    num_taps: int,
    window_name: str,
) -> np.ndarray:
    """Diseña un filtro FIR de fase lineal mediante método de ventana (sinc truncada)."""
    if num_taps % 2 == 0:
        num_taps += 1

    nyquist = sample_rate_hz / 2.0
    if filter_type == "moving_average":
        return np.ones(num_taps, dtype=np.float64) / float(num_taps)

    if not (0.0 < cutoff_hz < nyquist):
        raise ValueError(
            f"Frecuencia de corte inválida ({cutoff_hz} Hz) para fs={sample_rate_hz} Hz (Nyquist={nyquist} Hz)."
        )

    n = np.arange(num_taps, dtype=np.float64) - (num_taps - 1) / 2.0
    fc_norm = cutoff_hz / sample_rate_hz  # frecuencia normalizada respecto a fs (0 < fc_norm < 0.5)

    if window_name == "hann":
        window = np.hanning(num_taps)
    else:
        window = np.hamming(num_taps)

    if filter_type == "lowpass":
        h = 2.0 * fc_norm * np.sinc(2.0 * fc_norm * n) * window
        h /= np.sum(h)
        return h

    if filter_type == "highpass":
        h_lp = 2.0 * fc_norm * np.sinc(2.0 * fc_norm * n) * window
        h_lp /= np.sum(h_lp)
        h = -h_lp
        h[(num_taps - 1) // 2] += 1.0
        return h

    if filter_type == "bandpass":
        if high_cutoff_hz is None or not (cutoff_hz < high_cutoff_hz < nyquist):
            raise ValueError(
                f"Para filtro bandpass se requiere cutoff_hz < high_cutoff_hz < Nyquist ({nyquist} Hz)."
            )
        f2_norm = high_cutoff_hz / sample_rate_hz
        h1 = 2.0 * fc_norm * np.sinc(2.0 * fc_norm * n)
        h2 = 2.0 * f2_norm * np.sinc(2.0 * f2_norm * n)
        h = (h2 - h1) * window
        # Normalización de ganancia unitaria en la frecuencia central de la banda
        center_freq = (cutoff_hz + high_cutoff_hz) / 2.0
        omega = 2.0 * np.pi * center_freq / sample_rate_hz
        center_gain = np.abs(np.sum(h * np.exp(-1j * omega * np.arange(num_taps))))
        if center_gain > 1e-12:
            h /= center_gain
        return h

    raise ValueError(
        f"Tipo de filtro no soportado: '{filter_type}'. Use lowpass, highpass, bandpass o moving_average."
    )


class DigitalFilterAgent(BaseAgent):
    """Aplica filtros digitales FIR sobre señales discretas y cuantifica atenuación de ruido y SNR."""

    @property
    def contract(self) -> AgentContract:
        return AgentContract(
            agent_id="digital_filter_agent",
            name="Agente de Filtrado Digital y Reducción de Ruido",
            version="1.0.0",
            authors="Equipo PDS 01N25 (FUSM)",
            integration_date="2026-12-14",
            role="Diseñar y aplicar filtros digitales FIR (pasa-bajos, pasa-altos, pasa-banda, media móvil) para atenuar ruido fuera de banda.",
            signal_domain="Señal discreta en el dominio del tiempo (convolución FIR)",
            input_types=["SignalPayload", "Parámetros de diseño del filtro (tipo, corte, orden)"],
            output_types=["SignalPayload filtrada", "Métricas de energía, reducción de ruido y SNR (dB)"],
            processing_stages=[
                "1. Validación de frecuencias de corte contra el límite de Nyquist (fs/2).",
                "2. Diseño del kernel FIR de fase lineal con ventana Hamming/Hann.",
                "3. Convolución discreta y cálculo de energía residual y mejora de SNR.",
                "4. Empaquetado de señal filtrada y coeficientes resumen.",
            ],
            required_parameters=["signal"],
            optional_parameters=[
                "filter_type (lowpass|highpass|bandpass|moving_average, default=lowpass)",
                "cutoff_hz (float, default=0.15*fs)",
                "high_cutoff_hz (float, requerido en bandpass)",
                "num_taps (int, default=51)",
                "window (hamming|hann, default=hamming)",
                "reference_clean_samples (list[float], opcional para SNR exacto)",
            ],
            env_dependencies=[],
            failure_handling=(
                "Valida estrictamente 0 < cutoff_hz < fs/2 y longitud de señal; ante parámetros fuera "
                "de rango retorna ExecutionStatus.ERROR sin interrumpir el núcleo."
            ),
        )

    def process(self, agent_input: AgentInput) -> AgentOutput:
        if agent_input.signal is None or len(agent_input.signal.samples) == 0:
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="Se requiere una señal discreta válida para aplicar filtrado digital.",
                error_detail="Entrada 'signal' ausente o vacía.",
            )

        arr = np.asarray(agent_input.signal.samples, dtype=np.float64)
        if not np.all(np.isfinite(arr)):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="La señal contiene muestras NaN/Inf. Ejecute primero signal_conditioning_agent.",
                error_detail="Señal no finita recibida en etapa de filtrado.",
            )

        fs = float(agent_input.signal.sample_rate_hz)
        params = agent_input.parameters
        filter_type = str(params.get("filter_type", "lowpass")).lower()
        cutoff_hz = float(params.get("cutoff_hz", round(fs * 0.12, 2)))
        high_cutoff_hz = float(params["high_cutoff_hz"]) if params.get("high_cutoff_hz") is not None else None
        num_taps = int(params.get("num_taps", 51))
        window_name = str(params.get("window", "hamming")).lower()

        if num_taps < 3 or num_taps > 501:
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary=f"Número de taps fuera de rango ({num_taps}). Debe estar entre 3 y 501.",
                error_detail="Parámetro num_taps inválido.",
            )

        kernel = _design_fir_kernel(
            filter_type=filter_type,
            sample_rate_hz=fs,
            cutoff_hz=cutoff_hz,
            high_cutoff_hz=high_cutoff_hz,
            num_taps=num_taps,
            window_name=window_name,
        )
        filtered = np.convolve(arr, kernel, mode="same")

        power_before = float(np.mean(arr**2))
        power_after = float(np.mean(filtered**2))
        residual = arr - filtered
        removed_power = float(np.mean(residual**2))
        noise_reduction_pct = (
            round((removed_power / power_before) * 100.0, 2) if power_before > 1e-12 else 0.0
        )

        # Cálculo de SNR exacto si existe señal limpia de referencia o estimado espectral
        metrics: dict[str, object] = {
            "filter_type": filter_type,
            "cutoff_hz": cutoff_hz,
            "high_cutoff_hz": high_cutoff_hz,
            "num_taps": len(kernel),
            "window": window_name,
            "power_before": round(power_before, 6),
            "power_after": round(power_after, 6),
            "removed_noise_power": round(removed_power, 6),
            "energy_removed_pct": noise_reduction_pct,
        }

        ref_samples = params.get("reference_clean_samples")
        if ref_samples is not None and len(ref_samples) == len(arr):
            ref = np.asarray(ref_samples, dtype=np.float64)
            sig_p = float(np.mean(ref**2))
            noise_in_p = float(np.mean((arr - ref) ** 2))
            noise_out_p = float(np.mean((filtered - ref) ** 2))
            snr_in_db = 10.0 * np.log10(sig_p / max(noise_in_p, 1e-12))
            snr_out_db = 10.0 * np.log10(sig_p / max(noise_out_p, 1e-12))
            metrics["snr_before_db"] = round(float(snr_in_db), 2)
            metrics["snr_after_db"] = round(float(snr_out_db), 2)
            metrics["snr_gain_db"] = round(float(snr_out_db - snr_in_db), 2)
        else:
            # Estimación de SNR de salida respecto a la componente removida por el filtro
            est_snr_db = 10.0 * np.log10(max(power_after, 1e-12) / max(removed_power, 1e-12))
            metrics["estimated_snr_db"] = round(float(est_snr_db), 2)

        out_signal = SignalPayload(
            samples=np.round(filtered, 6).tolist(),
            sample_rate_hz=fs,
            label=f"{agent_input.signal.label}_filtered_{filter_type}",
            unit=agent_input.signal.unit,
            metadata={
                **agent_input.signal.metadata,
                "filtered": True,
                "filter_type": filter_type,
                "cutoff_hz": cutoff_hz,
            },
        )

        summary = (
            f"Filtro FIR {filter_type} ({len(kernel)} taps, fc={cutoff_hz:.1f} Hz) aplicado sobre "
            f"{len(arr)} muestras. Energía fuera de banda removida: {noise_reduction_pct:.2f}%."
        )
        if "snr_gain_db" in metrics:
            summary += f" Ganancia SNR: +{metrics['snr_gain_db']} dB."

        return AgentOutput(
            agent_id=self.contract.agent_id,
            version=self.contract.version,
            status=ExecutionStatus.SUCCESS,
            summary=summary,
            signal=out_signal,
            metrics=metrics,
            data={
                "kernel_preview": np.round(kernel[:15], 5).tolist(),
                "filtered_preview": out_signal.samples[:120],
            },
        )
