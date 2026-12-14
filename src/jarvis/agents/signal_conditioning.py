"""Agente 1: Acondicionamiento, saneamiento, normalización y validación de Nyquist."""

from __future__ import annotations

import numpy as np

from jarvis.agents.base import BaseAgent
from jarvis.models import AgentContract, AgentInput, AgentOutput, ExecutionStatus, SignalPayload


class SignalConditioningAgent(BaseAgent):
    """Acondiciona señales discretas antes de etapas de filtrado o análisis espectral."""

    @property
    def contract(self) -> AgentContract:
        return AgentContract(
            agent_id="signal_conditioning_agent",
            name="Agente de Acondicionamiento y Validación de Señales",
            version="1.0.0",
            authors="Equipo PDS 01N25 (FUSM)",
            integration_date="2026-12-14",
            role="Preprocesar señales discretas, reparar muestras no finitas, eliminar offset DC, normalizar amplitud y verificar el criterio de Nyquist.",
            signal_domain="Señal discreta en el dominio del tiempo (x[n])",
            input_types=["SignalPayload (muestras x[n] + fs en Hz)"],
            output_types=["SignalPayload acondicionada", "Métricas de calidad y Nyquist"],
            processing_stages=[
                "1. Saneamiento de muestras NaN/Inf mediante interpolación lineal.",
                "2. Verificación del teorema de muestreo de Nyquist-Shannon (fs >= 2 * f_max).",
                "3. Remoción de componente DC (centrado en media cero).",
                "4. Detección de saturación (clipping) y normalización de amplitud a [-1, 1].",
            ],
            required_parameters=["signal"],
            optional_parameters=[
                "remove_dc (bool, default=True)",
                "normalize (bool, default=True)",
                "expected_max_freq_hz (float, opcional)",
            ],
            env_dependencies=["JARVIS_DEFAULT_SAMPLE_RATE"],
            failure_handling=(
                "Si no recibe señal retorna ERROR controlado; si detecta muestras NaN/Inf reparables o "
                "violación de Nyquist retorna estado DEGRADED con advertencias explícitas."
            ),
        )

    def process(self, agent_input: AgentInput) -> AgentOutput:
        if agent_input.signal is None or len(agent_input.signal.samples) == 0:
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="Se requiere una señal discreta válida para ejecutar el acondicionamiento.",
                error_detail="Entrada 'signal' ausente o vacía.",
            )

        params = agent_input.parameters
        remove_dc = bool(params.get("remove_dc", True))
        normalize = bool(params.get("normalize", True))
        expected_max_freq = params.get("expected_max_freq_hz")

        arr = np.asarray(agent_input.signal.samples, dtype=np.float64)
        fs = float(agent_input.signal.sample_rate_hz)
        nyquist_hz = fs / 2.0
        warnings: list[str] = []
        status = ExecutionStatus.SUCCESS

        # 1. Reparación de muestras no finitas (NaN / Inf) mediante interpolación lineal
        finite_mask = np.isfinite(arr)
        repaired_samples = int(np.sum(~finite_mask))
        if repaired_samples == len(arr):
            return AgentOutput(
                agent_id=self.contract.agent_id,
                version=self.contract.version,
                status=ExecutionStatus.ERROR,
                summary="No es posible acondicionar una señal donde todas las muestras son NaN/Inf.",
                error_detail="Señal irrecuperable (100% no finita).",
            )
        if repaired_samples > 0:
            indices = np.arange(len(arr))
            arr = np.interp(indices, indices[finite_mask], arr[finite_mask])
            warnings.append(
                f"Se repararon {repaired_samples} muestras corruptas (NaN/Inf) mediante interpolación lineal."
            )
            status = ExecutionStatus.DEGRADED

        # 2. Validación de criterio de Nyquist
        nyquist_ok = True
        if expected_max_freq is not None:
            f_max = float(expected_max_freq)
            if f_max >= nyquist_hz:
                nyquist_ok = False
                warnings.append(
                    f"Violación del criterio de Nyquist: f_max={f_max:.2f} Hz >= fs/2={nyquist_hz:.2f} Hz "
                    "(riesgo de aliasing)."
                )
                status = ExecutionStatus.DEGRADED

        # 3. Detección de saturación real (clipping: mesetas consecutivas en el valor pico)
        peak_before = float(np.max(np.abs(arr))) if len(arr) > 0 else 0.0
        clipping_ratio_pct = 0.0
        if peak_before > 0 and len(arr) >= 2:
            at_rail = np.abs(arr) >= 0.999 * peak_before
            consecutive_rail = at_rail[:-1] & at_rail[1:]
            clipped = int(np.sum(consecutive_rail))
            clipping_ratio_pct = round(float(clipped / len(arr) * 100.0), 3)
            if clipping_ratio_pct > 2.0:
                warnings.append(
                    f"Posible saturación (clipping) detectada en {clipping_ratio_pct:.2f}% de las muestras."
                )
                status = ExecutionStatus.DEGRADED

        # 4. Remoción de componente DC
        dc_offset = float(np.mean(arr))
        if remove_dc:
            arr = arr - dc_offset

        # 5. Normalización de amplitud a [-1, 1]
        peak_after_dc = float(np.max(np.abs(arr))) if len(arr) > 0 else 0.0
        gain_factor = 1.0
        if normalize and peak_after_dc > 1e-12:
            gain_factor = 1.0 / peak_after_dc
            arr = arr * gain_factor

        rms_after = float(np.sqrt(np.mean(arr**2)))
        out_signal = SignalPayload(
            samples=np.round(arr, 6).tolist(),
            sample_rate_hz=fs,
            label=f"{agent_input.signal.label}_conditioned",
            unit="normalized" if normalize else agent_input.signal.unit,
            metadata={
                **agent_input.signal.metadata,
                "conditioned": True,
                "dc_offset_removed": round(dc_offset, 6),
                "repaired_samples": repaired_samples,
            },
        )

        metrics = {
            "sample_count": len(arr),
            "sample_rate_hz": fs,
            "nyquist_hz": round(nyquist_hz, 3),
            "nyquist_ok": nyquist_ok,
            "repaired_samples": repaired_samples,
            "dc_offset_removed": round(dc_offset, 6),
            "peak_before": round(peak_before, 6),
            "normalization_gain": round(gain_factor, 6),
            "rms_after": round(rms_after, 6),
            "clipping_ratio_pct": clipping_ratio_pct,
        }

        summary = (
            f"Señal acondicionada ({len(arr)} muestras a {fs:.1f} Hz, Nyquist={nyquist_hz:.1f} Hz). "
            f"Offset DC removido={dc_offset:.4f}, RMS final={rms_after:.4f}."
        )
        if repaired_samples > 0:
            summary += f" Reparadas {repaired_samples} muestras corruptas."

        return AgentOutput(
            agent_id=self.contract.agent_id,
            version=self.contract.version,
            status=status,
            summary=summary,
            signal=out_signal,
            metrics=metrics,
            data={"preview_samples": out_signal.samples[:120]},
            warnings=warnings,
        )
