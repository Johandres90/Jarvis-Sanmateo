"""Fixtures compartidas para aislar pruebas unitarias y de integración de JARVIS."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis.config import JarvisSettings
from jarvis.orchestrator.core import JarvisOrchestrator


@pytest.fixture
def isolated_settings(tmp_path: Path) -> JarvisSettings:
    """Crea una configuración temporal aislada para que las pruebas no alteren data/logs/."""
    log_dir = tmp_path / "logs"
    return JarvisSettings(
        project_root=tmp_path,
        orchestrator_mode="local",
        host="127.0.0.1",
        port=8000,
        log_dir=log_dir,
        db_path=log_dir / "test_traces.db",
        jsonl_path=log_dir / "test_traces.jsonl",
        default_sample_rate=1000.0,
        max_signal_length=50000,
        llm_provider="none",
        llm_api_key="",
        llm_model="gemini-2.5-flash",
        llm_timeout_seconds=5,
    )


@pytest.fixture
def orchestrator(isolated_settings: JarvisSettings) -> JarvisOrchestrator:
    """Entrega una instancia limpia del núcleo JARVIS con los 5 agentes registrados."""
    return JarvisOrchestrator(settings=isolated_settings)
