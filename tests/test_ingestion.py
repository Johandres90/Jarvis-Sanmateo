"""Pruebas unitarias de la Capa 1: Ingesta, validación y acondicionamiento inicial."""

from __future__ import annotations

import io
import wave

import numpy as np

from jarvis.ingestion.normalizer import IngestionLayer
from jarvis.models import IngestionRequest, InputModality, SignalPayload


def test_ingest_empty_request_is_invalid(isolated_settings) -> None:
    layer = IngestionLayer(isolated_settings)
    frame = layer.ingest(IngestionRequest(session_id="s1", modality=InputModality.TEXT_COMMAND, text="   "))
    assert not frame.is_valid
    assert frame.validation_error is not None


def test_ingest_invalid_sample_rate_rejected(isolated_settings) -> None:
    layer = IngestionLayer(isolated_settings)
    req = IngestionRequest(
        modality=InputModality.SIGNAL,
        signal=SignalPayload(samples=[0.1, 0.2, 0.3], sample_rate_hz=-100.0),
    )
    frame = layer.ingest(req)
    assert not frame.is_valid
    assert "muestreo" in (frame.validation_error or "").lower()


def test_ingest_partial_nan_passes_with_warning(isolated_settings) -> None:
    layer = IngestionLayer(isolated_settings)
    samples = [0.0, 0.5, float("nan"), 0.5, 0.0, -0.5, -1.0, -0.5, 0.0, 0.5]
    req = IngestionRequest(
        modality=InputModality.SIGNAL,
        signal=SignalPayload(samples=samples, sample_rate_hz=1000.0),
    )
    frame = layer.ingest(req)
    assert frame.is_valid
    assert len(frame.ingestion_warnings) == 1


def test_ingest_all_nan_rejected(isolated_settings) -> None:
    layer = IngestionLayer(isolated_settings)
    req = IngestionRequest(
        modality=InputModality.SIGNAL,
        signal=SignalPayload(samples=[float("nan")] * 10, sample_rate_hz=1000.0),
    )
    frame = layer.ingest(req)
    assert not frame.is_valid


def test_ingest_valid_and_corrupt_wav(isolated_settings) -> None:
    layer = IngestionLayer(isolated_settings)

    # WAV válido
    t = np.arange(0.0, 0.1, 1.0 / 8000.0)
    pcm = (0.5 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(pcm.tobytes())

    ok_frame = layer.ingest_wav_bytes(buf.getvalue(), filename="ok.wav")
    assert ok_frame.is_valid
    assert ok_frame.signal is not None
    assert ok_frame.signal.sample_rate_hz == 8000.0

    # WAV corrupto
    bad_frame = layer.ingest_wav_bytes(b"not-a-valid-wav-file", filename="bad.wav")
    assert not bad_frame.is_valid
    assert "corrupto" in (bad_frame.validation_error or "").lower()
