# JARVIS — Núcleo Orquestador de Agentes para Procesamiento Digital de Señales

**Institución:** Fundación Universitaria San Mateo — Facultad de Ingeniería de Sistemas y Afines  
**Programa:** Tecnología / Ingeniería en Telecomunicaciones  
**Asignatura:** Procesamiento Digital de Señales — Grupo `01N25 (HOMOLOGANTES 2026-1C)` — ID `8339845`  
**Autor(es):** `Johandres90` — Repositorio: [github.com/Johandres90/Jarvis-Sanmateo](https://github.com/Johandres90/Jarvis-Sanmateo)  
**Portal Web Interactivo (GitHub Pages):** [https://johandres90.github.io/Jarvis-Sanmateo/](https://johandres90.github.io/Jarvis-Sanmateo/)  
**Informe Académico en PDF (Profesor):** [docs/JARVIS_Informe_Integrador_PDS_01N25.pdf](docs/JARVIS_Informe_Integrador_PDS_01N25.pdf)  
**Periodo:** 02-11-2026 al 23-12-2026 (Franja 18:30 – 20:00)

---

## 1. Descripción del Proyecto

**JARVIS** es un núcleo orquestador centralizado en **Python 3.14 + FastAPI + NumPy** diseñado bajo una arquitectura modular de **4 capas** (Ingesta y acondicionamiento, Orquestación central, Agentes especializados y Observabilidad/registro). Centraliza **5 agentes especializados en Procesamiento Digital de Señales (PDS)** bajo contratos tipados uniformes, con capacidad de ejecución individual o en cadenas (*pipelines*), operación 100% determinista en local (sin depender de API keys en sustentación) y soporte híbrido opcional para LLM vía `.env`.

## 2. Mapa de Entregables Obligatorios

| # | Entregable Exigido | Ubicación en el Repositorio |
|---|---|---|
| 1 | Documento técnico de arquitectura JARVIS | [docs/ARQUITECTURA_JARVIS.md](docs/ARQUITECTURA_JARVIS.md) |
| 2 | Catálogo completo de agentes integrados | [docs/CATALOGO_AGENTES.md](docs/CATALOGO_AGENTES.md) |
| 3 | Código fuente, configuración de ejemplo y pruebas | `src/jarvis/`, `.env.example`, `tests/`, `scripts/` |
| 4 | Demostración en vivo y guion de sustentación | Dashboard web (`http://127.0.0.1:8000`), `scripts/demo_live.py`, [docs/GUION_DEMONSTRACION.md](docs/GUION_DEMONSTRACION.md) |
| 5 | Informe de pruebas, métricas y lecciones aprendidas | [docs/INFORME_PRUEBAS_METRICAS.md](docs/INFORME_PRUEBAS_METRICAS.md) |

## 3. Requisitos e Instalación Local (Windows / PowerShell)

- **Python:** 3.11 o superior (verificado en Python 3.14.7).
- **Sin credenciales obligatorias:** funciona completamente en modo local (`JARVIS_ORCHESTRATOR_MODE=local`).

```powershell
# 1. Crear y activar entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. (Opcional) Copiar plantilla de entorno si deseas personalizar parámetros o habilitar modo híbrido LLM
Copy-Item .env.example .env
```

## 4. Ejecución del Sistema

### A. Dashboard Web Interactivo (recomendado para la demostración en vivo)
```powershell
.\.venv\Scripts\uvicorn.exe jarvis.api.app:app --app-dir src --reload --host 127.0.0.1 --port 8000
```
Abre en tu navegador: `http://127.0.0.1:8000`

### B. Demostración Automatizada por Consola y Generación de Señales
```powershell
# Generar archivos de prueba (.wav y .json) en data/samples/
.\.venv\Scripts\python.exe scripts/generate_sample_signals.py

# Ejecutar los 7 escenarios de demostración y ver métricas de observabilidad
.\.venv\Scripts\python.exe scripts/demo_live.py
```

### C. Interfaz de Línea de Comandos (CLI)
```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m jarvis.cli agents
.\.venv\Scripts\python.exe -m jarvis.cli ask "Mostrar estado de salud y latencias de JARVIS"
.\.venv\Scripts\python.exe -m jarvis.cli wav data/samples/tono_440hz_interferencia_1800hz.wav --cutoff 900
.\.venv\Scripts\python.exe -m jarvis.cli metrics
```

### D. Suite de Pruebas Automatizadas (`pytest`)
```powershell
.\.venv\Scripts\pytest.exe -v
```

## 5. Estructura del Repositorio

```text
Jarvas-SanMateo/
├── AGENTS.md                         # Reglas de arquitectura y gobernanza local
├── README.md                         # Esta guía
├── .env.example                      # Plantilla de variables de entorno (sin secretos reales)
├── .gitignore                        # Exclusiones de entorno virtual, .env y logs
├── pyproject.toml / requirements.txt # Gestión de dependencias y configuración de pytest
├── docs/                             # Paquete documental completo (Entregables 1, 2, 4 y 5)
├── scripts/                          # Generador de señales de prueba y demo en vivo
├── src/jarvis/
│   ├── config.py / models.py         # Configuración segura y contratos Pydantic
│   ├── ingestion/                    # Capa 1: normalización y decodificación WAV
│   ├── orchestrator/                 # Capa 2: registro, enrutador híbrido, sesiones y núcleo
│   ├── agents/                       # Capa 3: BaseAgent + 5 agentes especializados de PDS
│   ├── observability/                # Capa 4: bitácora SQLite + JSONL y métricas
│   ├── api/ + web/                   # Servidor FastAPI y dashboard interactivo offline
│   └── cli.py                        # Interfaz de consola
└── tests/                            # 14 pruebas unitarias, DSP, E2E y API
```
