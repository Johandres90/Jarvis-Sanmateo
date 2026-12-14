# Guion de Demostración en Vivo en Clase (18:30 – 20:00)

**Entregable 4 — Actividad Integradora JARVIS (PDS · Grupo 01N25 · FUSM)**

---

## 1. Preparación Previa (2 minutos antes de sustentar)

1. Abrir una terminal PowerShell en la carpeta del proyecto:
   ```powershell
   cd "c:\PROYECTOS ANTIGRAVITY\Jarvas-SanMateo"
   .\.venv\Scripts\python.exe scripts/generate_sample_signals.py
   .\.venv\Scripts\uvicorn.exe jarvis.api.app:app --app-dir src --host 127.0.0.1 --port 8000
   ```
2. Abrir en el navegador `http://127.0.0.1:8000` (el dashboard es 100% offline, no requiere internet ni API keys).

---

## 2. Secuencia Recomendada de Demostración (8–10 minutos)

### Paso 1 — Presentación de la Arquitectura y Catálogo (1.5 min)
- Mostrar la barra superior (**JARVIS Activo · Modo: local**) y el panel **5. Catálogo de Agentes Centralizados**.
- Explicar las 4 capas: Ingesta → Orquestación → 5 Agentes PDS → Observabilidad (SQLite + JSONL).

### Paso 2 — Cadena Completa PDS sobre Señal Ruidosa (2 min)
- Hacer clic en **`Cadena Completa: Señal Ruidosa → Filtro FIR → FFT`**.
- Mostrar en pantalla:
  1. Cómo el enrutador selecciona automáticamente la cadena `signal_conditioning_agent → digital_filter_agent → spectral_analysis_agent`.
  2. En la gráfica del **Dominio del Tiempo**: señal cruda gris (con offset DC y ruido) vs. señal azul limpia y centrada.
  3. En la gráfica **FFT**: pico dominante limpio exactamente en **50.00 Hz** (eliminando la interferencia de 220 Hz).
  4. Latencia total medida en milisegundos (~3 ms) y mejora de SNR.

### Paso 3 — Comparación de Cuantización y SQNR (1.5 min)
- Hacer clic en **`Cuantización 4 bits (SQNR bajo)`**: señalar el estado `DEGRADED`, los 16 niveles escalonados y el **SQNR medido ≈ 26.43 dB** (frente al teórico 25.84 dB).
- Hacer clic en **`Cuantización 12 bits (SQNR alto)`**: señalar el salto a `SUCCESS`, 4096 niveles y **SQNR medido ≈ 74.01 dB** (frente al teórico 74.00 dB, coincidencia casi exacta).

### Paso 4 — Señal Degradada y Caso de Error Controlado (2 min — *Obligatorio por Rúbrica*)
- Hacer clic en **`Señal Degradada (NaN + DC)`**: explicar que se inyectaron 12 muestras perdidas (`NaN`). La Capa 1 emite advertencia, `signal_conditioning_agent` las repara por interpolación lineal marcando `DEGRADED`, y la FFT recupera la frecuencia exacta de **60.00 Hz**.
- Hacer clic en **`Caso de Error (Corte > Nyquist)`**: se solicita un filtro con corte en 650 Hz cuando $f_s = 1000\text{ Hz}$ (Nyquist = 500 Hz). Mostrar que el error es contenido limpiamente por `BaseAgent`, devuelto como `ERROR CONTROLADO` y registrado en la bitácora sin tumbar el servidor.

### Paso 5 — Audio WAV Real, Comando de Texto y Auditoría (2 min)
- Cargar el archivo generado `data/samples/tono_440hz_interferencia_1800hz.wav`, poner `900` en *Corte FIR opcional (Hz)* y pulsar **`Procesar WAV`** para mostrar cómo JARVIS filtra la interferencia de 1800 Hz y deja el tono puro de 440 Hz.
- Escribir en la caja de comandos: `Mostrar estado de salud y catálogo de agentes` y pulsar **`Enviar Comando`**.
- Revisar el panel **6. Bitácora de Observabilidad** y los KPIs superiores (tasa de éxito, latencia promedio y $p_{95}$).

---

## 3. Respuestas Rápidas a Posibles Preguntas Técnicas

- **¿Por qué usar filtros FIR con ventana en lugar de IIR?** Porque los filtros FIR simétricos garantizan fase lineal (retardo de grupo constante sin distorsión de fase) y estabilidad absoluta incondicional, ideal para análisis pedagógico y cadenas reproducibles.
- **¿Cómo garantizan que ningún agente quede aislado ni rompa el sistema?** Todos heredan de `BaseAgent`, usan contratos Pydantic (`AgentInput`/`AgentOutput`) y están envueltos en contención de excepciones con trazabilidad `trace_id` en SQLite y JSONL.
- **¿Qué pasa si se quiere usar un LLM real para enrutar?** Basta cambiar `JARVIS_ORCHESTRATOR_MODE=hybrid` y configurar `JARVIS_LLM_PROVIDER=gemini` y `JARVIS_LLM_API_KEY` en `.env`; si falla la red, hace *fallback* automático al enrutador local determinista.
