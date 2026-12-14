# Informe de Pruebas, Métricas y Lecciones Aprendidas

**Entregable 5 — Actividad Integradora JARVIS (PDS · Grupo 01N25 · FUSM)**  
**Autor(es):** `[Nombre del Estudiante / Integrantes del Equipo]`  
**Fecha de ejecución:** 14 de diciembre de 2026  
**Entorno de prueba:** Windows · Python 3.14.7 · FastAPI 0.168.1 · NumPy 2.5.5 · Pytest 9.2.0

---

## 1. Registro de Casos de Prueba Automatizados (`pytest`)

Se ejecutaron **14 casos de prueba** cubriendo las 4 capas del sistema (ingesta, agentes PDS, orquestación E2E y API REST). **Resultado global: 14 aprobadas / 0 fallidas (100% de aprobación en 0.33 s).**

| ID | Módulo de Prueba | Caso Evaluado | Resultado |
|---|---|---|---|
| TC-01 | `test_ingestion.py` | Rechazo controlado de trama vacía sin texto ni señal | APROBADO |
| TC-02 | `test_ingestion.py` | Rechazo de frecuencia de muestreo inválida ($f_s \le 0$) | APROBADO |
| TC-03 | `test_ingestion.py` | Detección de muestras `NaN` parciales con advertencia en Capa 1 | APROBADO |
| TC-04 | `test_ingestion.py` | Rechazo de señal irrecuperable (100% `NaN`) | APROBADO |
| TC-05 | `test_ingestion.py` | Decodificación de archivo WAV PCM 16 bits válido y rechazo de WAV corrupto | APROBADO |
| TC-06 | `test_agents_dsp.py` | Remoción de offset DC, normalización y reparación de `NaN` por interpolación | APROBADO |
| TC-07 | `test_agents_dsp.py` | Ganancia positiva de SNR (> 5 dB) con filtro pasa-bajos FIR sobre señal ruidosa | APROBADO |
| TC-08 | `test_agents_dsp.py` | Contención de error cuando la frecuencia de corte supera Nyquist ($f_c > f_s/2$) | APROBADO |
| TC-09 | `test_agents_dsp.py` | Precisión de detección de frecuencia dominante (75 Hz) mediante `rFFT` | APROBADO |
| TC-10 | `test_agents_dsp.py` | Escalamiento correcto de SQNR entre cuantización de 4 bits y 12 bits | APROBADO |
| TC-11 | `test_orchestrator_e2e.py` | Enrutamiento automático de cadena completa y persistencia en SQLite/JSONL | APROBADO |
| TC-12 | `test_orchestrator_e2e.py` | Enrutamiento de comandos textuales al agente de diagnóstico y telemetría | APROBADO |
| TC-13 | `test_orchestrator_e2e.py` | Respuesta de error controlado al invocar un agente no registrado | APROBADO |
| TC-14 | `test_api.py` | Verificación integral de endpoints FastAPI (`/health`, `/agents`, `/demo/*`, `/metrics`, `/traces`) | APROBADO |

---

## 2. Métricas Reales Observadas en Demostración Integrada (`scripts/demo_live.py`)

A continuación se documentan las métricas exactas registradas por la Capa 4 (`ObservabilityTracker`) durante la corrida completa de los 7 escenarios de integración:

| Escenario | Agentes Ejecutados | Estado | Latencia Total | Hallazgo PDS Verificado |
|---|---|---|---|---|
| 1. Cadena PDS ruidosa | `conditioning → filter → spectral` | `SUCCESS` | `3.288 ms` | DC removido (`0.4610`), energía fuera de banda removida `33.69%`, pico dominante exacto en `50.00 Hz`. |
| 2. Cuantización 4 bits | `conditioning → quantization → spectral` | `DEGRADED` | `0.729 ms` | 16 niveles, SQNR medido `26.43 dB` vs. teórico `25.84 dB`, tasa `4000 bps`. |
| 3. Cuantización 12 bits | `conditioning → quantization → spectral` | `SUCCESS` | `0.615 ms` | 4096 niveles, SQNR medido `74.01 dB` vs. teórico `74.00 dB`, tasa `12000 bps`. |
| 4. Señal degradada (`NaN`) | `conditioning → spectral` | `DEGRADED` | `0.548 ms` | 12 muestras `NaN` reparadas por interpolación; frecuencia `60.00 Hz` recuperada intacta. |
| 5. Error corte > Nyquist | `digital_filter_agent` | `ERROR` | `0.110 ms` | Error `650 Hz > 500 Hz (Nyquist)` contenido por `BaseAgent` sin romper el servicio. |
| 6. Auditoría textual | `telemetry_diagnostics_agent` | `SUCCESS` | `7.675 ms` | Reporte de salud `OPTIMO`, consolidación en vivo desde SQLite. |
| 7. Audio WAV (440 Hz) | `conditioning → spectral` | `SUCCESS` | `0.944 ms` | 2000 muestras a `8000 Hz`, pico espectral exacto en `440.00 Hz`. |

### Resumen Estadístico de Observabilidad (Capa 4)
- **Ejecuciones totales:** `7`
- **Tasa de éxito limpio (`SUCCESS`):** `57.14%` (4/7 — todos los escenarios nominales)
- **Tasa de degradación controlada (`DEGRADED`):** `28.57%` (2/7 — escenarios intencionales de 4 bits y señal con `NaN`)
- **Tasa de error controlado (`ERROR`):** `14.29%` (1/7 — escenario intencional de violación de Nyquist)
- **Latencia promedio:** `1.987 ms` | **Mediana ($p_{50}$):** `0.729 ms` | **Percentil 95 ($p_{95}$):** `6.359 ms` | **Máxima:** `7.675 ms`

---

## 3. Problemas Encontrados durante la Centralización y Soluciones Aplicadas

1. **Falso positivo en detección de saturación (*clipping*) sobre señales sinusoidales limpias:**
   - *Problema observado:* En la primera corrida de `demo_live.py`, la regla inicial (`|x[n]| >= 0.995 * peak` en > 5% de muestras) marcó falsamente como saturadas las crestas naturales de ondas sinusoidales puras (escenarios 3 y 7), clasificándolas como `DEGRADED`.
   - *Solución aplicada:* Se refinó el detector en `signal_conditioning_agent` para identificar **mesetas consecutivas** en el riel máximo (`>= 0.999 * peak` en muestras adyacentes), que es la firma física real del recorte de señal. Tras el ajuste, los escenarios nominales pasaron a `SUCCESS` sin falsas alertas.
2. **Compatibilidad con Python 3.14 en Windows:**
   - *Problema prevenido:* Varias librerías científicas pesadas requieren compilación nativa en versiones muy recientes de Python.
   - *Solución aplicada:* Se implementaron los algoritmos de filtrado FIR (`sinc` + ventanas Hamming/Hann), `rFFT`, cuantización y SNR directamente sobre `NumPy` vectorizado, logrando instalación en menos de 25 segundos y latencias por debajo de 4 ms.
3. **Aislamiento de bitácoras entre pruebas y operación:**
   - *Solución aplicada:* Se parametrizó `JarvisSettings` y se crearon fixtures temporales (`tmp_path`) en `tests/conftest.py` para evitar que `pytest` contamine las trazas de demostración.

---

## 4. Plan de Mejora para Futuras Versiones (v2.0)

1. **Soporte de procesamiento en tiempo real (*streaming*):** Incorporar recepción de tramas por WebSockets con ventanas solapadas (*Overlap-Add* / *STFT*) para espectrogramas en vivo desde micrófono.
2. **Filtros IIR (Butterworth / Chebyshev) y filtro Notch de 60 Hz:** Ampliar `digital_filter_agent` con diseño bilineal IIR y supresión de interferencia de red eléctrica (60 Hz en Colombia).
3. **Autenticación y control de acceso por roles:** Añadir API keys o JWT en endpoints administrativos si el núcleo JARVIS se despliega en red institucional.
4. **Exportación de reportes PDF/CSV desde el dashboard:** Permitir descargar el informe de cada traza directamente desde la interfaz web.
