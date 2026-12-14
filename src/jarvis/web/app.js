// Lógica del Dashboard Interactivo de JARVIS (100% offline-ready sin dependencias externas)

async function fetchJson(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    const errText = await resp.text();
    throw new Error(`HTTP ${resp.status}: ${errText}`);
  }
  return resp.json();
}

function setStatusBadge(el, status) {
  el.className = "badge";
  if (status === "success") {
    el.classList.add("badge-ok");
    el.textContent = "ESTADO: ÉXITO";
  } else if (status === "degraded") {
    el.classList.add("badge-warn");
    el.textContent = "ESTADO: DEGRADADO (RECUPERADO)";
  } else {
    el.classList.add("badge-error");
    el.textContent = "ESTADO: ERROR CONTROLADO";
  }
}

function drawTimeSeries(canvasId, rawSamples, outSamples) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  // Eje horizontal central
  ctx.strokeStyle = "#334155";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(0, h / 2);
  ctx.lineTo(w, h / 2);
  ctx.stroke();

  const allVals = [...(rawSamples || []), ...(outSamples || [])].filter(Number.isFinite);
  if (allVals.length === 0) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "14px Segoe UI";
    ctx.fillText("Sin señal temporal en esta ejecución.", 20, h / 2);
    return;
  }

  const maxAbs = Math.max(0.001, ...allVals.map((v) => Math.abs(v)));
  const plotSeries = (samples, color, width) => {
    if (!samples || samples.length < 2) return;
    const limit = Math.min(samples.length, 250);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    for (let i = 0; i < limit; i++) {
      const x = (i / (limit - 1)) * (w - 20) + 10;
      const y = h / 2 - (samples[i] / maxAbs) * (h * 0.42);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  };

  plotSeries(rawSamples, "rgba(148, 163, 184, 0.55)", 1.5);
  plotSeries(outSamples, "#38bdf8", 2.2);
}

function drawSpectrum(canvasId, freqs, mags) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (!freqs || !mags || freqs.length === 0) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "14px Segoe UI";
    ctx.fillText("Ejecuta un escenario con análisis espectral (FFT) para ver el espectro.", 20, h / 2);
    return;
  }

  const maxMag = Math.max(0.001, ...mags);
  const padBottom = 24;
  const padTop = 14;
  const plotH = h - padBottom - padTop;

  ctx.strokeStyle = "#a78bfa";
  ctx.fillStyle = "rgba(167, 139, 250, 0.25)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let i = 0; i < freqs.length; i++) {
    const x = (i / Math.max(1, freqs.length - 1)) * (w - 20) + 10;
    const y = h - padBottom - (mags[i] / maxMag) * plotH;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.stroke();

  // Etiquetas de frecuencia mínima y máxima
  ctx.fillStyle = "#94a3b8";
  ctx.font = "12px Segoe UI";
  ctx.fillText(`${freqs[0]} Hz`, 10, h - 6);
  const maxF = freqs[freqs.length - 1];
  ctx.fillText(`${maxF} Hz`, w - 70, h - 6);
}

function renderResponse(data) {
  const badge = document.getElementById("lastStatusBadge");
  setStatusBadge(badge, data.status);

  document.getElementById("responseSummary").textContent =
    `[${data.routing_mode}] (${data.total_latency_ms} ms) — ${data.summary}`;

  const warnBox = document.getElementById("warningsBox");
  if (data.warnings && data.warnings.length > 0) {
    warnBox.classList.remove("hidden");
    warnBox.innerHTML = "<strong>Advertencias detectadas:</strong><br/>• " + data.warnings.join("<br/>• ");
  } else {
    warnBox.classList.add("hidden");
    warnBox.textContent = "";
  }

  // Ocultar arrays largos de muestras en el JSON para lectura limpia en clase
  const compact = structuredClone(data);
  if (compact.final_signal && compact.final_signal.samples) {
    compact.final_signal.samples = `[${compact.final_signal.samples.length} muestras omitidas en vista JSON]`;
  }
  delete compact.demo_raw_input_preview;
  if (compact.agent_results) {
    compact.agent_results.forEach((r) => {
      if (r.signal && r.signal.samples) {
        r.signal.samples = `[${r.signal.samples.length} muestras]`;
      }
    });
  }
  document.getElementById("responseJson").textContent = JSON.stringify(compact, null, 2);

  // Gráfica en el tiempo
  const outSamples = data.final_signal ? data.final_signal.samples : null;
  drawTimeSeries("timeCanvas", data.demo_raw_input_preview || null, outSamples);

  // Gráfica FFT si el agente espectral participó
  const spectralRes = (data.agent_results || []).find(
    (r) => r.agent_id === "spectral_analysis_agent" && r.data && r.data.spectrum_frequencies_hz
  );
  if (spectralRes) {
    drawSpectrum(
      "freqCanvas",
      spectralRes.data.spectrum_frequencies_hz,
      spectralRes.data.spectrum_magnitudes
    );
  } else {
    drawSpectrum("freqCanvas", null, null);
  }
}

async function refreshObservability() {
  const [metrics, tracesResp] = await Promise.all([
    fetchJson("/api/metrics"),
    fetchJson("/api/traces?limit=12"),
  ]);

  document.getElementById("kpiExecutions").textContent = metrics.total_executions;
  document.getElementById("kpiSuccessRate").textContent = `${metrics.success_rate_pct}%`;
  document.getElementById("kpiLatency").textContent =
    `${metrics.avg_latency_ms} ms / p95: ${metrics.p95_latency_ms} ms`;

  const tbody = document.getElementById("tracesBody");
  if (!tracesResp.traces || tracesResp.traces.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4">Sin registros todavía.</td></tr>';
    return;
  }

  tbody.innerHTML = tracesResp.traces
    .map((t) => {
      const cls = t.status === "success" ? "badge-ok" : t.status === "degraded" ? "badge-warn" : "badge-error";
      const agents = t.executed_agents.length ? t.executed_agents.join(" → ") : "Rechazado en Ingesta";
      const shortSummary = t.summary.length > 110 ? t.summary.slice(0, 110) + "..." : t.summary;
      return `<tr>
        <td><span class="badge ${cls}">${t.status}</span></td>
        <td>${agents}</td>
        <td>${t.total_latency_ms} ms</td>
        <td>${shortSummary}</td>
      </tr>`;
    })
    .join("");
}

async function loadInitialState() {
  const [health, agentsResp] = await Promise.all([
    fetchJson("/api/health"),
    fetchJson("/api/agents"),
  ]);

  document.getElementById("healthBadge").textContent = "JARVIS Activo";
  document.getElementById("modeBadge").textContent = `Modo: ${health.orchestrator_mode}`;
  document.getElementById("kpiAgents").textContent = agentsResp.count;

  const list = document.getElementById("agentsList");
  list.innerHTML = agentsResp.agents
    .map(
      (a) => `<div class="agent-card">
        <h3>${a.name} <span class="badge badge-info">v${a.version}</span></h3>
        <div class="agent-meta">ID: <code>${a.agent_id}</code> · Dominio: ${a.signal_domain}</div>
        <p class="agent-role">${a.role}</p>
      </div>`
    )
    .join("");

  await refreshObservability();
}

// Eventos de botones demo
document.querySelectorAll("[data-scenario]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const scenario = btn.getAttribute("data-scenario");
    const bits = btn.getAttribute("data-bits") || "4";
    try {
      const res = await fetchJson(`/api/demo/${scenario}?bits=${bits}`, { method: "POST" });
      renderResponse(res);
      await refreshObservability();
    } catch (err) {
      alert("Error ejecutando escenario: " + err.message);
    }
  });
});

// Envío de comando textual libre
document.getElementById("sendCommandBtn").addEventListener("click", async () => {
  const text = document.getElementById("commandInput").value.trim();
  if (!text) return;
  try {
    const res = await fetchJson("/api/orchestrate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: "demo-clase-01n25",
        modality: "text_command",
        text,
      }),
    });
    renderResponse(res);
    await refreshObservability();
  } catch (err) {
    alert("Error enviando comando: " + err.message);
  }
});

// Carga de archivo WAV
document.getElementById("uploadWavBtn").addEventListener("click", async () => {
  const fileInput = document.getElementById("wavFile");
  if (!fileInput.files || fileInput.files.length === 0) {
    alert("Selecciona un archivo .wav primero.");
    return;
  }
  const form = new FormData();
  form.append("file", fileInput.files[0]);
  const cutoff = document.getElementById("wavCutoff").value.trim();
  if (cutoff) form.append("cutoff_hz", cutoff);

  try {
    const res = await fetchJson("/api/upload-wav", { method: "POST", body: form });
    renderResponse(res);
    await refreshObservability();
  } catch (err) {
    alert("Error procesando WAV: " + err.message);
  }
});

document.getElementById("refreshTracesBtn").addEventListener("click", refreshObservability);

loadInitialState().catch((err) => {
  document.getElementById("healthBadge").textContent = "Error de conexión";
  console.error(err);
});
