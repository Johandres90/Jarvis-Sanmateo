# AGENTS.md — Reglas de Arquitectura y Operación de JARVIS (PDS 01N25)

Este archivo define las directrices obligatorias para el mantenimiento, evolución y auditoría del núcleo **JARVIS** (Fundación Universitaria San Mateo — Procesamiento Digital de Señales, Grupo 01N25).

## 1. Arquitectura Obligatoria (4 Capas)
1. **Capa de Ingesta y Acondicionamiento (`src/jarvis/ingestion/`)**: normaliza tramas de entrada (texto, JSON, series numéricas, archivos WAV), valida esquemas con Pydantic y detecta señales degradadas antes del enrutamiento.
2. **Capa de Orquestación Central (`src/jarvis/orchestrator/`)**: interpreta intención o regla de despacho (motor híbrido determinista local + adaptador LLM opcional), gestiona contexto de sesión, ejecuta agentes individuales o en cadena y consolida respuestas.
3. **Capa de Agentes Especializados (`src/jarvis/agents/`)**: cada agente hereda de `BaseAgent`, declara su contrato formal (`AgentContract`) y procesa señales/datos sin depender directamente de otros agentes.
4. **Capa de Observabilidad y Registro (`src/jarvis/observability/`)**: registra cada interacción en bitácora estructurada (`SQLite` + `JSONL`) con `trace_id`, latencia en milisegundos por capa/agente y estado de éxito/error.

## 2. Convenciones de Código e Idioma
- **Identificadores y rutas:** inglés estándar (`snake_case` para funciones/módulos, `PascalCase` para clases).
- **Comentarios, docstrings, logs y documentación:** español técnico claro.
- **Tipado estricto:** todas las interfaces entre capas deben usar modelos Pydantic definidos en `src/jarvis/models.py`.

## 3. Seguridad y Archivos Protegidos
- **Cero secretos en código:** cualquier clave API opcional (`JARVIS_LLM_API_KEY`) debe cargarse únicamente desde `.env` o variables de entorno del sistema.
- **Archivos que no deben modificarse sin autorización explícita:**
  - `.env` (nunca versionar ni subir a Git).
  - `src/jarvis/models.py` (cambios en contratos rompen compatibilidad entre agentes).
  - `src/jarvis/agents/base.py` (interfaz base obligatoria del catálogo).

## 4. Comandos de Verificación y Ejecución
```powershell
# Activar entorno virtual
.\.venv\Scripts\Activate.ps1

# Ejecutar suite completa de pruebas
pytest -v

# Ejecutar demostración automatizada en consola y generar reporte de métricas
python scripts/demo_live.py

# Levantar servidor web y dashboard interactivo para sustentación
uvicorn jarvis.api.app:app --reload --host 127.0.0.1 --port 8000
```
