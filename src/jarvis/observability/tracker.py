"""Bitácora persistente (SQLite + JSONL) y cálculo de métricas operativas para JARVIS."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np

from jarvis.models import ExecutionStatus, TraceRecord


class ObservabilityTracker:
    """Almacena bitácoras de ejecución, latencias, estados y trazabilidad completa por trace_id."""

    def __init__(self, db_path: Path, jsonl_path: Path) -> None:
        self.db_path = db_path
        self.jsonl_path = jsonl_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        """Inicializa la tabla de trazas en SQLite si no existe."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_traces (
                    trace_id TEXT PRIMARY KEY,
                    timestamp_utc TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    modality TEXT NOT NULL,
                    routing_mode TEXT NOT NULL,
                    executed_agents TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_latency_ms REAL NOT NULL,
                    ingestion_latency_ms REAL NOT NULL,
                    summary TEXT NOT NULL,
                    error_detail TEXT,
                    metrics_snapshot TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record(self, trace: TraceRecord) -> None:
        """Persiste una traza tanto en SQLite (consultas) como en JSONL (auditoría secuencial)."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO execution_traces (
                    trace_id, timestamp_utc, session_id, modality, routing_mode,
                    executed_agents, status, total_latency_ms, ingestion_latency_ms,
                    summary, error_detail, metrics_snapshot
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace.trace_id,
                    trace.timestamp_utc,
                    trace.session_id,
                    trace.modality,
                    trace.routing_mode,
                    json.dumps(trace.executed_agents, ensure_ascii=False),
                    trace.status.value,
                    trace.total_latency_ms,
                    trace.ingestion_latency_ms,
                    trace.summary,
                    trace.error_detail,
                    json.dumps(trace.metrics_snapshot, ensure_ascii=False),
                ),
            )
            conn.commit()

        with self.jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(trace.model_dump_json() + "\n")

    def list_traces(self, limit: int = 50) -> list[dict[str, Any]]:
        """Retorna las trazas más recientes ordenadas de forma descendente por fecha."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT * FROM execution_traces
                ORDER BY timestamp_utc DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "trace_id": row["trace_id"],
                    "timestamp_utc": row["timestamp_utc"],
                    "session_id": row["session_id"],
                    "modality": row["modality"],
                    "routing_mode": row["routing_mode"],
                    "executed_agents": json.loads(row["executed_agents"]),
                    "status": row["status"],
                    "total_latency_ms": row["total_latency_ms"],
                    "ingestion_latency_ms": row["ingestion_latency_ms"],
                    "summary": row["summary"],
                    "error_detail": row["error_detail"],
                    "metrics_snapshot": json.loads(row["metrics_snapshot"]),
                }
            )
        return results

    def get_summary_metrics(self) -> dict[str, Any]:
        """Calcula indicadores agregados de desempeño, latencia y tasas de éxito/error."""
        traces = self.list_traces(limit=5000)
        total = len(traces)
        if total == 0:
            return {
                "total_executions": 0,
                "success_count": 0,
                "degraded_count": 0,
                "error_count": 0,
                "success_rate_pct": 0.0,
                "error_rate_pct": 0.0,
                "avg_latency_ms": 0.0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "max_latency_ms": 0.0,
                "executions_by_agent": {},
            }

        success_count = sum(1 for t in traces if t["status"] == ExecutionStatus.SUCCESS.value)
        degraded_count = sum(1 for t in traces if t["status"] == ExecutionStatus.DEGRADED.value)
        error_count = sum(1 for t in traces if t["status"] == ExecutionStatus.ERROR.value)

        latencies = np.asarray([t["total_latency_ms"] for t in traces], dtype=np.float64)
        agent_counts: dict[str, int] = {}
        for t in traces:
            for agent_id in t["executed_agents"]:
                agent_counts[agent_id] = agent_counts.get(agent_id, 0) + 1

        return {
            "total_executions": total,
            "success_count": success_count,
            "degraded_count": degraded_count,
            "error_count": error_count,
            "success_rate_pct": round((success_count / total) * 100.0, 2),
            "degraded_rate_pct": round((degraded_count / total) * 100.0, 2),
            "error_rate_pct": round((error_count / total) * 100.0, 2),
            "avg_latency_ms": round(float(np.mean(latencies)), 3),
            "p50_latency_ms": round(float(np.percentile(latencies, 50)), 3),
            "p95_latency_ms": round(float(np.percentile(latencies, 95)), 3),
            "max_latency_ms": round(float(np.max(latencies)), 3),
            "executions_by_agent": agent_counts,
        }
