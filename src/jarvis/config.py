"""Gestión segura de configuración desde variables de entorno y archivo .env local."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(env_path: Path) -> None:
    """Carga variables simples KEY=VALUE desde un archivo .env sin sobreescribir el entorno del sistema."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class JarvisSettings:
    """Parámetros globales de configuración del núcleo JARVIS."""

    project_root: Path
    orchestrator_mode: str
    host: str
    port: int
    log_dir: Path
    db_path: Path
    jsonl_path: Path
    default_sample_rate: float
    max_signal_length: int
    llm_provider: str
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: int

    @property
    def llm_enabled(self) -> bool:
        """Indica si el modo híbrido con LLM externo está correctamente habilitado."""
        return (
            self.orchestrator_mode.lower() == "hybrid"
            and self.llm_provider.lower() not in ("", "none")
            and bool(self.llm_api_key)
            and self.llm_api_key != "your_api_key_here_never_commit_real_keys"
        )


def load_settings(project_root: Path | None = None) -> JarvisSettings:
    """Construye la configuración de JARVIS leyendo variables de entorno y .env si existe."""
    root = project_root or Path(__file__).resolve().parents[2]
    _load_dotenv(root / ".env")

    log_dir = root / os.getenv("JARVIS_LOG_DIR", "data/logs")
    db_path = root / os.getenv("JARVIS_DB_PATH", "data/logs/jarvis_traces.db")
    jsonl_path = root / os.getenv("JARVIS_JSONL_PATH", "data/logs/jarvis_traces.jsonl")

    return JarvisSettings(
        project_root=root,
        orchestrator_mode=os.getenv("JARVIS_ORCHESTRATOR_MODE", "local"),
        host=os.getenv("JARVIS_HOST", "127.0.0.1"),
        port=int(os.getenv("JARVIS_PORT", "8000")),
        log_dir=log_dir,
        db_path=db_path,
        jsonl_path=jsonl_path,
        default_sample_rate=float(os.getenv("JARVIS_DEFAULT_SAMPLE_RATE", "1000.0")),
        max_signal_length=int(os.getenv("JARVIS_MAX_SIGNAL_LENGTH", "200000")),
        llm_provider=os.getenv("JARVIS_LLM_PROVIDER", "none"),
        llm_api_key=os.getenv("JARVIS_LLM_API_KEY", ""),
        llm_model=os.getenv("JARVIS_LLM_MODEL", "gemini-2.5-flash"),
        llm_timeout_seconds=int(os.getenv("JARVIS_LLM_TIMEOUT_SECONDS", "8")),
    )
