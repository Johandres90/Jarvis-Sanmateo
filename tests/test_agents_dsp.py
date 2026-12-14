"""Pruebas matemáticas y funcionales de los 5 agentes especializados de PDS."""

from __future__ import annotations

import numpy as np

from jarvis.agents import (
    DigitalFilterAgent,
    QuantizationCodecAgent,
    SignalConditioningAgent,
    SpectralAnalysisAgent,
)
from jarvis.models import AgentInput, ExecutionStatus, SignalPayload


def test_signal_conditioning_removes_dc_and_repairs_nan() -> None:
    fs = 1000.0
    t = np.arange(0.0, 0.2, 1.0 / fs)
    sig = np.sin(2.0 * np.pi * 50.0 * t) + 2.5
    sig[20] = np.nan

    agent = SignalConditioningAgent()
    out = agent.execute(
        AgentInput(
            trace_id="t1",
            session_id="s1",
            signal=SignalPayload(samples=sig.tolist(), sample_rate_hz=fs),
            parameters={"expected_max_freq_hz": 50.0},
        )
    )
    assert out.status == ExecutionStatus.DEGRADED
    assert out.metrics["repaired_samples"] == 1
    assert out.metrics["nyquist_ok"] is True
    assert out.signal is not None
    assert abs(np.mean(out.signal.samples)) < 0.05
    assert np.max(np.abs(out.signal.samples)) <= 1.0001


def test_digital_filter_improves_snr_on_noisy_signal() -> None:
    rng = np.random.default_rng(seed=42)
    fs = 1000.0
    t = np.arange(0.0, 0.5, 1.0 / fs)
    clean = np.sin(2.0 * np.pi * 40.0 * t)
    noisy = clean + 0.7 * np.sin(2.0 * np.pi * 260.0 * t) + rng.normal(0.0, 0.25, len(t))

    agent = DigitalFilterAgent()
    out = agent.execute(
        AgentInput(
            trace_id="t2",
            session_id="s1",
            signal=SignalPayload(samples=noisy.tolist(), sample_rate_hz=fs),
            parameters={
                "filter_type": "lowpass",
                "cutoff_hz": 90.0,
                "num_taps": 61,
                "reference_clean_samples": clean.tolist(),
            },
        )
    )
    assert out.status == ExecutionStatus.SUCCESS
    assert out.metrics["snr_gain_db"] > 5.0


def test_digital_filter_rejects_cutoff_above_nyquist() -> None:
    agent = DigitalFilterAgent()
    out = agent.execute(
        AgentInput(
            trace_id="t3",
            session_id="s1",
            signal=SignalPayload(samples=[0.1, -0.1] * 50, sample_rate_hz=1000.0),
            parameters={"filter_type": "lowpass", "cutoff_hz": 600.0},
        )
    )
    assert out.status == ExecutionStatus.ERROR
    assert out.error_detail is not None


def test_spectral_analysis_identifies_dominant_frequency() -> None:
    fs = 1000.0
    t = np.arange(0.0, 1.0, 1.0 / fs)
    sig = np.sin(2.0 * np.pi * 75.0 * t)

    agent = SpectralAnalysisAgent()
    out = agent.execute(
        AgentInput(
            trace_id="t4",
            session_id="s1",
            signal=SignalPayload(samples=sig.tolist(), sample_rate_hz=fs),
        )
    )
    assert out.status == ExecutionStatus.SUCCESS
    assert abs(out.metrics["dominant_frequency_hz"] - 75.0) <= 1.5


def test_quantization_sqnr_scales_with_bit_depth() -> None:
    fs = 1000.0
    t = np.arange(0.0, 0.5, 1.0 / fs)
    sig = np.sin(2.0 * np.pi * 50.0 * t)

    agent = QuantizationCodecAgent()
    out_4 = agent.execute(
        AgentInput(
            trace_id="t5",
            session_id="s1",
            signal=SignalPayload(samples=sig.tolist(), sample_rate_hz=fs),
            parameters={"bits": 4},
        )
    )
    out_12 = agent.execute(
        AgentInput(
            trace_id="t6",
            session_id="s1",
            signal=SignalPayload(samples=sig.tolist(), sample_rate_hz=fs),
            parameters={"bits": 12},
        )
    )
    assert out_4.status == ExecutionStatus.DEGRADED
    assert out_12.status == ExecutionStatus.SUCCESS
    assert out_12.metrics["sqnr_measured_db"] > out_4.metrics["sqnr_measured_db"] + 40.0
