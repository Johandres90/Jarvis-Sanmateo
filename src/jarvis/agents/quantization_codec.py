"""Agente 4: Cuantización uniforme (N bits), cálculo de SQNR y simulación de submuestreo."""

from __future__ import annotations

import numpy as np

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus, SignalPayload


class QuantizationCodecAgent(BaseAgent):
    """Evalúa el efecto de la cuantización digital y el submuestreo sobre una señal discreta."""

    @property
    def contract(self) -> AgentContract:
        return AgentContract(
            agent_id="quantization_codec_agent",
            name="Agente de Cuantización y Simulación de Canal",
            version="1.0.0",
            authors="Equipo PDS 01N25 (FUSM)",
            integration_date="2026-12-14",
            role="Simular conversión analógico-digital mediante cuantización uniforme a N bits, calcular error cuadrático medio (MSE), SQNR teórico vs. medido y tasa de bits.",
            signal_domain="Cuantización de amplitud y codificación PCM",
            input_types=["SignalPayload", "Resolución en bits (2..24) y factor de submuestreo opcional"],
            output_types=["SignalPayload cuantizada", "Métricas de MSE, SQNR (dB) y bitrate (bps)"],
            processing_stages=[
                "1. Validación de profundidad de bits (2 <= bits <= 24) y rango dinámico.",
                "2. Cálculo del paso de cuantización Δ y asignación al nivel discreto más cercano.",
                "3. Medición del error de cuantización e[n] = x[n] - x_q[n], MSE y SQNR real vs. teórico.",
                "4. Simulación opcional de submuestreo (decimación) con alerta de aliasing.",
            ],
            required_parameters=["signal"],
            optional_parameters=[
                "bits (int, default=8)",
                "downsample_factor (int, default=1)",
            ],
            env_dependencies=[],
            failure_handling=(
                "Rechaza profundidades de bits fuera de [2, 24] o factores de submuestreo inválidos "
                "retornando ExecutionStatus.ERROR controlado."
            ),
        )

    def process(self, agent_input: AgentInput) -> AgentOutput:
        if agent_input.signal is None or len(agent_input.signal.samples) == 0:
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="Se requiere una señal discreta válida para simular cuantización.",
                error_detail="Entrada 'signal' ausente o vacía.",
            )

        arr = np.asarray(agent_input.signal.samples, dtype=np.float64)
        if not np.all(np.isfinite(arr)):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="La señal contiene valores NaN/Inf. Acondicione la señal antes de cuantizar.",
                error_detail="Muestras no finitas en etapa de cuantización.",
            )

        params = agent_input.parameters
        bits = int(params.get("bits", 8))
        downsample_factor = int(params.get("downsample_factor", 1))
        fs = float(agent_input.signal.sample_rate_hz)

        if not (2 <= bits <= 24):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary=f"Resolución inválida ({bits} bits). Debe estar entre 2 y 24 bits.",
                error_detail="Parámetro 'bits' fuera de rango.",
            )

        if downsample_factor < 1 or downsample_factor > max(1, len(arr) // 4):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary=f"Factor de submuestreo inválido ({downsample_factor}).",
                error_detail="Parámetro 'downsample_factor' fuera de rango.",
            )

        warnings: list[str] = []
        status = ExecutionStatus.SUCCESS

        working = arr[::downsample_factor]
        effective_fs = fs / float(downsample_factor)
        if downsample_factor > 1:
            warnings.append(
                f"Submuestreo aplicado (factor M={downsample_factor}, fs efectiva={effective_fs:.1f} Hz). "
                "Verifique filtro anti-aliasing previo para evitar solapamiento espectral."
            )

        x_min = float(np.min(working))
        x_max = float(np.max(working))
        dynamic_range = x_max - x_min
        levels = 2**bits

        if dynamic_range < 1e-12:
            quantized = working.copy()
            step_size = 0.0
            mse = 0.0
            sqnr_measured_db = 99.9
        else:
            step_size = dynamic_range / float(levels - 1)
            indices = np.round((working - x_min) / step_size)
            indices = np.clip(indices, 0, levels - 1)
            quantized = x_min + indices * step_size
            error = working - quantized
            mse = float(np.mean(error**2))
            sig_power = float(np.mean(working**2))
            sqnr_measured_db = float(10.0 * np.log10(max(sig_power, 1e-12) / max(mse, 1e-15)))

        sqnr_theoretical_db = 6.02 * bits + 1.76
        bitrate_bps = effective_fs * bits

        if bits <= 4:
            warnings.append(
                f"Cuantización gruesa ({bits} bits, {levels} niveles): distorsión de cuantización significativa."
            )
            status = ExecutionStatus.DEGRADED

        out_signal = SignalPayload(
            samples=np.round(quantized, 6).tolist(),
            sample_rate_hz=effective_fs,
            label=f"{agent_input.signal.label}_q{bits}bit",
            unit=agent_input.signal.unit,
            metadata={
                **agent_input.signal.metadata,
                "quantized_bits": bits,
                "downsample_factor": downsample_factor,
            },
        )

        metrics = {
            "bits": bits,
            "quantization_levels": levels,
            "step_size_delta": round(step_size, 6),
            "mse": round(mse, 8),
            "sqnr_measured_db": round(sqnr_measured_db, 2),
            "sqnr_theoretical_db": round(sqnr_theoretical_db, 2),
            "effective_sample_rate_hz": round(effective_fs, 2),
            "pcm_bitrate_bps": round(bitrate_bps, 2),
        }

        summary = (
            f"Cuantización uniforme a {bits} bits ({levels} niveles, Δ={step_size:.5f}): "
            f"SQNR medido={sqnr_measured_db:.2f} dB (teórico sinusoidal={sqnr_theoretical_db:.2f} dB), "
            f"tasa PCM={bitrate_bps:.0f} bps."
        )

        return AgentOutput(
            agent_id=self.contract.agent_id,
            version=self.contract.version,
            status=status,
            summary=summary,
            signal=out_signal,
            metrics=metrics,
            data={"quantized_preview": out_signal.samples[:120]},
            warnings=warnings,
        )
