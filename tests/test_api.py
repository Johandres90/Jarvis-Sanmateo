"""Pruebas de la API REST FastAPI y escenarios de demostración en vivo."""

from __future__ import annotations

from fastapi.testclient import TestClient

from jarvis.api.app import create_app


def test_api_health_agents_and_demo_scenarios(isolated_settings) -> None:
    app = create_app(settings=isolated_settings)
    client = TestClient(app)

    # Salud y catálogo
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["registered_agents"] == 5

    agents = client.get("/api/agents")
    assert agents.status_code == 200
    assert agents.json()["count"] == 5

    # Escenario cadena completa ruidosa
    r_pipe = client.post("/api/demo/pipeline_noisy")
    assert r_pipe.status_code == 200
    assert r_pipe.json()["status"] == "success"

    # Escenario señal degradada con NaN
    r_deg = client.post("/api/demo/degraded_nan")
    assert r_deg.status_code == 200
    assert r_deg.json()["status"] == "degraded"

    # Escenario error controlado Nyquist
    r_err = client.post("/api/demo/error_nyquist")
    assert r_err.status_code == 200
    assert r_err.json()["status"] == "error"

    # Verificar métricas y trazas acumuladas
    metrics = client.get("/api/metrics")
    assert metrics.status_code == 200
    assert metrics.json()["total_executions"] == 3

    traces = client.get("/api/traces")
    assert traces.status_code == 200
    assert traces.json()["count"] == 3
