# Documento Técnico de Arquitectura — Núcleo Orquestador JARVIS

**Entregable 1 — Actividad Integradora de Procesamiento Digital de Señales**  
**Institución:** Fundación Universitaria San Mateo — Facultad de Ingeniería de Sistemas y Afines  
**Asignatura:** Procesamiento Digital de Señales — Grupo `01N25 (HOMOLOGANTES 2026-1C)` — ID `8339845`  
**Autor(es):** `[Nombre del Estudiante / Integrantes del Equipo]`  
**Fecha:** 14 de diciembre de 2026

---

## 1. Propósito Arquitectónico

El núcleo **JARVIS** centraliza los agentes especializados de Procesamiento Digital de Señales (PDS) desarrollados en el curso bajo un modelo de **cadena de procesamiento observable y estandarizada**. Cada petición —ya sea una señal discreta $x[n]$, un archivo de audio PCM (`.wav`) o un comando de texto— atraviesa cuatro capas desacopladas con contratos de entrada/salida tipados, medición de latencia en milisegundos y manejo controlado de fallos o señales degradadas.

---

## 2. Diagrama de Bloques de las 4 Capas

```mermaid
flowchart TD
    CLI["Cliente Web / CLI / Archivo WAV / API REST"] --> L1
    subgraph L1["Capa 1: Ingesta y Acondicionamiento (src/jarvis/ingestion/)"]
        NORM["Validación Pydantic · Decodificación WAV PCM · Detección de NaN/Inf y fs <= 0"]
    end
    L1 -->|"NormalizedFrame (trace_id, latencia ingesta)"| L2
    subgraph L2["Capa 2: Orquestación Central JARVIS (src/jarvis/orchestrator/)"]
        ROUTER["HybridIntentRouter (Local determinista / LLM opcional)"]
        REG["AgentRegistry (Catálogo único)"]
        SESS["SessionManager (Contexto e historial)"]
        CORE["JarvisOrchestrator (Despacho individual, Pipelines y Consolidación)"]
        ROUTER --> CORE
        REG --> CORE
        SESS <--> CORE
    end
    subgraph L3["Capa 3: Agentes Especializados PDS (src/jarvis/agents/)"]
        A1["1. signal_conditioning_agent\n(Nyquist, DC, NaN, Normalización)"]
        A2["2. digital_filter_agent\n(Filtros FIR, Convolución, SNR)"]
        A3["3. spectral_analysis_agent\n(Ventaneo, rFFT, PSD, Picos)"]
        A4["4. quantization_codec_agent\n(Cuantización N bits, MSE, SQNR)"]
        A5["5. telemetry_diagnostics_agent\n(Comandos, Salud, Auditoría)"]
    end
    CORE -->|"AgentInput"| A1 & A2 & A3 & A4 & A5
    A1 & A2 & A3 & A4 & A5 -->|"AgentOutput (señal + métricas + estado)"| CORE
    subgraph L4["Capa 4: Observabilidad y Registro (src/jarvis/observability/)"]
        DB["SQLite (jarvis_traces.db)"]
        LOG["JSONL (jarvis_traces.jsonl)"]
        MET["Cálculo de métricas: éxito %, error %, p50, p95"]
    end
    CORE -->|"TraceRecord"| DB & LOG
    DB --> MET
    CORE -->|"OrchestrationResponse"| CLI
```

---

## 3. Flujo de Datos y Señales entre el Orquestador y los Agentes

```mermaid
sequenceDiagram
    participant C as Cliente (Web / CLI)
    participant I as Capa 1: Ingesta
    participant O as Capa 2: Orquestador JARVIS
    participant A as Capa 3: Cadena de Agentes
    participant T as Capa 4: Observabilidad

    C->>I: IngestionRequest (texto / señal x[n] / WAV)
    I->>I: Valida fs > 0, longitud, NaN/Inf, genera trace_id
    I->>O: NormalizedFrame (is_valid, warnings, ingestion_latency_ms)
    alt Trama inválida
        O->>T: Registra TraceRecord (status=ERROR)
        O-->>C: OrchestrationResponse (error controlado)
    else Trama válida
        O->>O: Decide agente o pipeline (HybridIntentRouter)
        loop Por cada agente en la cadena
            O->>A: AgentInput (signal actual, parameters, session_context)
            A-->>O: AgentOutput (signal transformada, metrics, latency_ms, status)
        end
        O->>O: Consolida métricas, advertencias y actualiza SessionManager
        O->>T: Persiste TraceRecord en SQLite y JSONL
        O-->>C: OrchestrationResponse consolidada
    end
```

---

## 4. Protocolos, Contratos e Interfaces

- **Protocolo HTTP REST + JSON (`FastAPI`):**
  - `GET /api/health`: verificación de estado y modo de orquestación.
  - `GET /api/agents`: exposición dinámica del catálogo completo (`AgentContract`).
  - `POST /api/orchestrate`: recepción de tramas tipadas (`IngestionRequest` → `OrchestrationResponse`).
  - `POST /api/upload-wav`: carga binaria `multipart/form-data` de archivos `.wav` PCM (8/16 bits).
  - `POST /api/demo/{scenario}`: ejecución reproducible de escenarios de sustentación.
  - `GET /api/metrics` y `GET /api/traces`: auditoría en vivo de la Capa 4.
- **Contratos internos tipados (`Pydantic v2` en `src/jarvis/models.py`):**
  - `SignalPayload`: encapsula `samples: list[float]`, `sample_rate_hz`, `label`, `unit` y `metadata`.
  - `AgentInput` / `AgentOutput`: contrato único que permite acoplar nuevos agentes sin modificar el núcleo orquestador.
  - `BaseAgent.execute()`: envuelve cada agente con cronometraje de alta resolución (`time.perf_counter()`) y contención `try/except` para evitar caídas en cascada.
- **Orquestación híbrida segura:**
  - En modo `local` (predeterminado), el enrutamiento es 100% determinista, sin latencia de red ni dependencia de claves API.
  - En modo `hybrid` (configurable por `.env`), permite delegar la clasificación de intención a un LLM externo con *fallback* automático al motor local ante cualquier fallo o *timeout*.

---

## 5. Aplicación Rigurosa de Conceptos de Procesamiento Digital de Señales

| Concepto PDS | Módulo / Agente donde se aplica | Fundamento Matemático y Control Implementado |
|---|---|---|
| **Muestreo y Teorema de Nyquist-Shannon** | `IngestionLayer` y `signal_conditioning_agent` | Valida $f_s > 0$ y verifica $f_{\max} < f_s / 2$. Si la frecuencia esperada o la frecuencia de corte supera $f_s/2$, alerta riesgo de *aliasing* o rechaza el diseño del filtro. |
| **Acondicionamiento, Offset DC y Normalización** | `signal_conditioning_agent` | Elimina componente continua $\tilde{x}[n] = x[n] - \mu_x$, repara muestras perdidas (`NaN`/`Inf`) mediante interpolación lineal, detecta saturación (*clipping* por mesetas consecutivas en el riel máximo) y normaliza a $[-1, 1]$. |
| **Filtrado Digital FIR y Reducción de Ruido** | `digital_filter_agent` | Diseña filtros FIR de fase lineal (*lowpass*, *highpass*, *bandpass* y media móvil) mediante respuesta al impulso ideal `sinc` truncada con ventana de Hamming o Hann, aplicando convolución $y[n] = (x * h)[n]$ y cuantificando la ganancia de relación señal a ruido ($\Delta\text{SNR}$ en dB). |
| **Análisis Espectral (FFT y Ventaneo)** | `spectral_analysis_agent` | Multiplica la señal por ventana de Hann o Hamming para mitigar la fuga espectral (*spectral leakage*), aplica `rFFT` con resolución $\Delta f = f_s / N$, extrae picos dominantes, centroide espectral y ancho de banda al 90% de energía. |
| **Cuantización Uniforme y SQNR** | `quantization_codec_agent` | Simula conversión A/D a $N$ bits con $L = 2^N$ niveles y paso $\Delta = (x_{\max} - x_{\min}) / (L - 1)$. Calcula el error $e[n] = x[n] - x_q[n]$, MSE, tasa PCM ($R_b = f_s \cdot N$ bps) y contrasta el SQNR medido contra el teórico sinusoidal $\text{SQNR}_{\text{teórico}} \approx 6.02N + 1.76\text{ dB}$. |
| **Latencia y Trazabilidad de Cadena** | `JarvisOrchestrator` y `ObservabilityTracker` | Mide el tiempo de procesamiento por capa y por agente en milisegundos, permitiendo auditar latencia media, mediana ($p_{50}$) y percentil 95 ($p_{95}$) para control de desempeño. |
