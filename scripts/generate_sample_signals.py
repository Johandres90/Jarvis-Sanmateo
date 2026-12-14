"""Genera señales de prueba reproducibles (.wav y .json) para la demostración en vivo de JARVIS."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np


def _write_wav_16bit(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    """Guarda un arreglo normalizado en [-1, 1] como archivo WAV PCM de 16 bits mono."""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())


def main() -> None:
    out_dir = Path(__file__).resolve().parents[1] / "data" / "samples"
    out_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed=2026)

    # 1. Audio WAV de prueba: tono 440 Hz + interferencia 1800 Hz + ruido ligero (fs = 8000 Hz)
    fs_wav = 8000
    t_wav = np.arange(0.0, 0.5, 1.0 / fs_wav)
    sig_wav = 0.65 * np.sin(2.0 * np.pi * 440.0 * t_wav) + 0.25 * np.sin(2.0 * np.pi * 1800.0 * t_wav)
    sig_wav += rng.normal(0.0, 0.08, size=len(t_wav))
    sig_wav /= np.max(np.abs(sig_wav))
    wav_path = out_dir / "tono_440hz_interferencia_1800hz.wav"
    _write_wav_16bit(wav_path, sig_wav, fs_wav)

    # 2. Señal JSON ruidosa (50 Hz + 220 Hz + ruido + DC)
    fs = 1000.0
    t = np.arange(0.0, 0.5, 1.0 / fs)
    noisy = np.sin(2.0 * np.pi * 50.0 * t) + 0.6 * np.sin(2.0 * np.pi * 220.0 * t) + rng.normal(0, 0.3, len(t)) + 0.4
    json_path = out_dir / "senal_50hz_ruidosa.json"
    json_path.write_text(
        json.dumps(
            {
                "label": "senal_50hz_ruidosa",
                "sample_rate_hz": fs,
                "samples": np.round(noisy, 6).tolist(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"Archivos de prueba generados en: {out_dir}")
    print(f" - {wav_path.name}")
    print(f" - {json_path.name}")


if __name__ == "__main__":
    main()
