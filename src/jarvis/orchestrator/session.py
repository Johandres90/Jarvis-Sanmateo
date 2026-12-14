"""Gestor de contexto de sesión para conversaciones y cadenas de señales en JARVIS."""

from __future__ import annotations

from collections import deque
from typing import Any

from jarvis.models import SignalPayload


class SessionManager:
    """Almacena contexto reciente por session_id (historial de trazas y última señal procesada)."""

    def __init__(self, max_history_per_session: int = 20) -> None:
        self._max_history = max_history_per_session
        self._sessions: dict[str, dict[str, Any]] = {}

    def get_context(self, session_id: str) -> dict[str, Any]:
        """Obtiene el contexto serializable de una sesión."""
        state = self._sessions.get(session_id)
        if state is None:
            return {"history": [], "has_last_signal": False}
        return {
            "history": list(state["history"]),
            "has_last_signal": state["last_signal"] is not None,
            "last_signal_label": state["last_signal"].label if state["last_signal"] else None,
        }

    def get_last_signal(self, session_id: str) -> SignalPayload | None:
        """Recupera la última señal válida procesada en la sesión para operaciones encadenadas."""
        state = self._sessions.get(session_id)
        return state["last_signal"] if state else None

    def update(
        self,
        session_id: str,
        trace_id: str,
        executed_agents: list[str],
        status: str,
        summary: str,
        final_signal: SignalPayload | None = None,
    ) -> None:
        """Actualiza el historial y la última señal procesada de la sesión."""
        if session_id not in self._sessions:
            self._sessions[session_id] = {
                "history": deque(maxlen=self._max_history),
                "last_signal": None,
            }
        self._sessions[session_id]["history"].append(
            {
                "trace_id": trace_id,
                "executed_agents": executed_agents,
                "status": status,
                "summary": summary,
            }
        )
        if final_signal is not None:
            self._sessions[session_id]["last_signal"] = final_signal
