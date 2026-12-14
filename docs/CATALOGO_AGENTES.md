# Catálogo Completo de Agentes Integrados en JARVIS

**Entregable 2 — Actividad Integradora de Procesamiento Digital de Señales**  
**Institución:** Fundación Universitaria San Mateo — Grupo `01N25 (HOMOLOGANTES 2026-1C)` — ID `8339845`  
**Autor(es):** `[Nombre del Estudiante / Integrantes del Equipo]`  
**Fecha de consolidación:** 14 de diciembre de 2026

---

## 1. Tabla Maestra del Catálogo de Agentes

| # | Identificador (`agent_id`) | Versión | Dominio de Señal / Dato | Entrada Principal | Salida Principal | Estado de Integración |
|---|---|---|---|---|---|---|
| 1 | `signal_conditioning_agent` | `1.0.0` | Dominio del tiempo ($x[n]$) | `SignalPayload` + `fs` | Señal acondicionada + métricas Nyquist/DC/clipping | Integrado, probado E2E y documentado |
| 2 | `digital_filter_agent` | `1.0.0` | Convolución FIR y SNR | `SignalPayload` + parámetros de filtro | Señal filtrada + energía removida + ganancia SNR (dB) | Integrado, probado E2E y documentado |
| 3 | `spectral_analysis_agent` | `1.0.0` | Dominio de la frecuencia (FFT/WAV) | `SignalPayload` / WAV decodificado | Picos dominantes (Hz), centroide, ancho de banda y curva FFT | Integrado, probado E2E y documentado |
| 4 | `quantization_codec_agent` | `1.0.0` | Cuantización PCM y submuestreo | `SignalPayload` + `bits` (2..24) | Señal cuantizada + MSE + SQNR (dB) + bitrate PCM | Integrado, probado E2E y documentado |
| 5 | `telemetry_diagnostics_agent` | `1.0.0` | Texto, comandos y observabilidad | Comando de texto / auditoría | Estado de salud del hub, catálogo y latencias p50/p95 | Integrado, probado E2E y documentado |

---

## 2. Fichas Técnicas Individuales

### Ficha 1: `signal_conditioning_agent`
- **Identificador y nombre:** `signal_conditioning_agent` — *Agente de Acondicionamiento y Validación de Señales* (`v1.0.0`).
- **Autor(es) y fecha de integración:** `[Nombre del Estudiante / Equipo PDS 01N25]` — Integrado el `2026-12-14`.
- **Rol y dominio de señal/dato:** Preprocesa señales discretas en el dominio del tiempo ($x[n]$), repara muestras perdidas (`NaN`/`Inf`), remueve componente DC, normaliza amplitud a $[-1, 1]$ y valida el criterio de muestreo de Nyquist-Shannon.
- **Etapas de procesamiento:**
  1. Detección y reparación de muestras no finitas mediante interpolación lineal.
  2. Validación de frecuencia máxima esperada frente a $f_s / 2$.
  3. Detección de saturación (*clipping* por mesetas consecutivas en el valor pico).
  4. Centrado en media cero (remoción DC) y normalización de amplitud.
- **Contrato de interfaz:**
  - *Entrada esperada:* `AgentInput.signal` (`SignalPayload`), opcionales `remove_dc`, `normalize`, `expected_max_freq_hz`.
  - *Salida devuelta:* `AgentOutput` con `signal` acondicionada y métricas (`nyquist_hz`, `nyquist_ok`, `repaired_samples`, `dc_offset_removed`, `rms_after`, `clipping_ratio_pct`).
  - *Variables de entorno / dependencias:* `JARVIS_DEFAULT_SAMPLE_RATE`, `numpy`.
  - *Manejo de fallos:* Retorna `ERROR` si la señal está ausente o es 100% no finita; retorna `DEGRADED` con advertencias detalladas cuando repara muestras `NaN` o detecta violación de Nyquist/clipping.
- **Estado de integración:** Conectado al núcleo JARVIS (`src/jarvis/agents/signal_conditioning.py`), probado en pruebas unitarias y E2E (`pytest`) y verificado en demo en vivo.

---

### Ficha 2: `digital_filter_agent`
- **Identificador y nombre:** `digital_filter_agent` — *Agente de Filtrado Digital y Reducción de Ruido* (`v1.0.0`).
- **Autor(es) y fecha de integración:** `[Nombre del Estudiante / Equipo PDS 01N25]` — Integrado el `2026-12-14`.
- **Rol y dominio de señal/dato:** Diseña y aplica filtros digitales FIR de fase lineal (*lowpass*, *highpass*, *bandpass* y media móvil) para atenuar interferencias y ruido fuera de banda.
- **Etapas de procesamiento:**
  1. Validación estricta de $0 < f_c < f_s / 2$ y orden del filtro (`num_taps` entre 3 y 501).
  2. Diseño del kernel FIR mediante función `sinc` truncada y ventana Hamming/Hann.
  3. Convolución discreta (`mode="same"`) sobre la señal de entrada.
  4. Medición de potencia antes/después, porcentaje de energía removida y ganancia de SNR en dB.
- **Contrato de interfaz:**
  - *Entrada esperada:* `AgentInput.signal`, parámetros opcionales `filter_type`, `cutoff_hz`, `high_cutoff_hz`, `num_taps`, `window`, `reference_clean_samples`.
  - *Salida devuelta:* `AgentOutput` con señal filtrada y métricas (`energy_removed_pct`, `snr_before_db`, `snr_after_db`, `snr_gain_db` o `estimated_snr_db`).
  - *Variables de entorno / dependencias:* Ninguna variable obligatoria; depende de `numpy`.
  - *Manejo de fallos:* Captura parámetros fuera de Nyquist o señales con `NaN` retornando `ExecutionStatus.ERROR` sin interrumpir el orquestador.
- **Estado de integración:** Conectado al núcleo JARVIS (`src/jarvis/agents/digital_filter.py`), probado en `tests/test_agents_dsp.py` y en cadena completa E2E.

---

### Ficha 3: `spectral_analysis_agent`
- **Identificador y nombre:** `spectral_analysis_agent` — *Agente de Análisis Espectral (FFT y Audio)* (`v1.0.0`).
- **Autor(es) y fecha de integración:** `[Nombre del Estudiante / Equipo PDS 01N25]` — Integrado el `2026-12-14`.
- **Rol y dominio de señal/dato:** Transforma señales discretas y audios `.wav` al dominio de la frecuencia mediante `rFFT` para identificar frecuencias dominantes, centroide espectral y ancho de banda efectivo.
- **Etapas de procesamiento:**
  1. Ventaneo espectral (Hann, Hamming o Rectangular) con compensación de ganancia coherente.
  2. Cálculo de `rFFT`, vector de frecuencias y Densidad Espectral de Potencia (PSD).
  3. Detección de picos espectrales locales, centroide y ancho de banda al 90% de energía acumulada.
  4. Compresión de puntos espectrales (`spectrum_frequencies_hz`, `spectrum_magnitudes`) para visualización en tiempo real.
- **Contrato de interfaz:**
  - *Entrada esperada:* `AgentInput.signal` (mínimo 8 muestras finitas), opcionales `window`, `top_k_peaks`.
  - *Salida devuelta:* `AgentOutput` con `dominant_frequency_hz`, `frequency_resolution_hz`, `spectral_centroid_hz`, `bandwidth_90_pct_hz`, `top_peaks` y datos de espectro.
  - *Variables de entorno / dependencias:* `numpy`.
  - *Manejo de fallos:* Valida longitud mínima y finitud antes de ejecutar la transformada; ante incumplimiento devuelve `ERROR` controlado.
- **Estado de integración:** Conectado al núcleo JARVIS (`src/jarvis/agents/spectral_analysis.py`), verificado con señales sintéticas y archivos `.wav` PCM.

---

### Ficha 4: `quantization_codec_agent`
- **Identificador y nombre:** `quantization_codec_agent` — *Agente de Cuantización y Simulación de Canal* (`v1.0.0`).
- **Autor(es) y fecha de integración:** `[Nombre del Estudiante / Equipo PDS 01N25]` — Integrado el `2026-12-14`.
- **Rol y dominio de señal/dato:** Simula cuantización uniforme a $N$ bits y submuestreo opcional, evaluando error de cuantización (MSE), SQNR teórico vs. medido y tasa de bits PCM.
- **Etapas de procesamiento:**
  1. Validación de resolución en bits ($2 \le N \le 24$) y factor de decimación.
  2. Cálculo de niveles $L = 2^N$, paso $\Delta$ y redondeo al nivel más cercano.
  3. Cálculo de $e[n] = x[n] - x_q[n]$, MSE, SQNR medido y comparación con $6.02N + 1.76\text{ dB}$.
  4. Cálculo de bitrate PCM ($f_s \cdot N$) y emisión de advertencia si la cuantización es gruesa ($\le 4$ bits) o hay submuestreo.
- **Contrato de interfaz:**
  - *Entrada esperada:* `AgentInput.signal`, opcionales `bits` (default 8), `downsample_factor` (default 1).
  - *Salida devuelta:* `AgentOutput` con señal cuantizada y métricas (`quantization_levels`, `step_size_delta`, `mse`, `sqnr_measured_db`, `sqnr_theoretical_db`, `pcm_bitrate_bps`).
  - *Variables de entorno / dependencias:* `numpy`.
  - *Manejo de fallos:* Rechaza profundidades de bits o factores de submuestreo fuera de rango con `ERROR`; marca `DEGRADED` cuando $N \le 4$ bits por alta distorsión.
- **Estado de integración:** Conectado al núcleo JARVIS (`src/jarvis/agents/quantization_codec.py`), probado comparando 4 bits vs. 12 bits en `pytest` y demo en vivo.

---

### Ficha 5: `telemetry_diagnostics_agent`
- **Identificador y nombre:** `telemetry_diagnostics_agent` — *Agente de Diagnóstico, Comandos y Telemetría* (`v1.0.0`).
- **Autor(es) y fecha de integración:** `[Nombre del Estudiante / Equipo PDS 01N25]` — Integrado el `2026-12-14`.
- **Rol y dominio de señal/dato:** Procesa comandos de texto y consultas operativas sobre el hub JARVIS, auditando salud del sistema, catálogo de agentes y métricas de la Capa 4.
- **Etapas de procesamiento:**
  1. Interpretación del comando textual del usuario (listado de agentes vs. diagnóstico de salud).
  2. Lectura en vivo del `ObservabilityTracker` (SQLite) y del `AgentRegistry`.
  3. Evaluación de umbrales operativos (tasa de error y latencia $p_{95}$).
  4. Emisión de resumen ejecutivo consolidado.
- **Contrato de interfaz:**
  - *Entrada esperada:* `AgentInput.text` (comando de texto opcional).
  - *Salida devuelta:* `AgentOutput` con `hub_health`, `registered_agents_count`, `success_rate_pct`, `avg_latency_ms`, `p50_latency_ms`, `p95_latency_ms`.
  - *Variables de entorno / dependencias:* `JARVIS_DB_PATH`, `JARVIS_JSONL_PATH`, `sqlite3`.
  - *Manejo de fallos:* Tolera bitácora vacía retornando reporte inicial limpio en estado `SUCCESS`.
- **Estado de integración:** Conectado al núcleo JARVIS (`src/jarvis/agents/telemetry_diagnostics.py`), verificado en consultas CLI, API y dashboard web.
