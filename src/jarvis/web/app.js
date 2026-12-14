// HUD Holográfico J.A.R.V.I.S. conectado en tiempo real al servidor FastAPI + Web Speech + Web Audio API

let voiceEnabled = true;
let jarvisState = "idle";
let audioEnergy = 0.1;
let audioCtx = null;
let micStream = null;
let micAnalyser = null;
let micDataTime = null;
let micDataFreq = null;
let micLiveActive = false;

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let isRecognizing = false;

async function fetchJson(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}: ${await resp.text()}`);
  return resp.json();
}

function ensureAudioCtx() {
  if (!audioCtx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) audioCtx = new AC();
  }
  if (audioCtx && audioCtx.state === "suspended") audioCtx.resume();
  return audioCtx;
}

function playHudBeep(freq = 900, duration = 0.08, type = "sine") {
  if (!voiceEnabled) return;
  const ctx = ensureAudioCtx();
  if (!ctx) return;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, ctx.currentTime);
  gain.gain.setValueAtTime(0.045, ctx.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start();
  osc.stop(ctx.currentTime + duration);
}

function setState(state, pillText, reactorText = "TOCA PARA HABLAR") {
  jarvisState = state;
  const pill = document.getElementById("statePill");
  pill.className = "state-pill";
  if (state === "listening") pill.classList.add("listening");
  else if (state === "speaking") pill.classList.add("speaking");
  else if (state === "alert") pill.classList.add("alert");
  else if (state === "warn") pill.classList.add("warn");
  pill.textContent = pillText;
  document.getElementById("reactorSub").textContent = reactorText;
}

function speakJarvis(text, finalState = "idle", finalPill = "EN LÍNEA") {
  document.getElementById("voiceJarvis").textContent = text;
  if (!voiceEnabled || !("speechSynthesis" in window)) {
    setState(finalState, finalPill);
    return;
  }
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "es-ES";
  u.rate = 1.04;
  u.pitch = 0.92;
  const voices = window.speechSynthesis.getVoices();
  const pref = voices.find((v) => /^es/i.test(v.lang));
  if (pref) u.voice = pref;
  u.onstart = () => setState("speaking", "HABLANDO", "TRANSMITIENDO VOZ");
  u.onend = () => setState(finalState, finalPill);
  u.onerror = () => setState(finalState, finalPill);
  window.speechSynthesis.speak(u);
}

function highlightAgents(activeIds, status) {
  document.querySelectorAll(".agent-node").forEach((el) => {
    el.className = "agent-node";
    el.querySelector(".agent-badge").textContent = "STANDBY";
  });
  const cls = status === "error" ? "error" : status === "degraded" ? "warn" : "active";
  const label = status === "error" ? "ERROR" : status === "degraded" ? "DEGRADED" : "ACTIVE";
  (activeIds || []).forEach((id) => {
    const el = document.getElementById(`node-${id}`);
    if (el) {
      el.classList.add(cls);
      el.querySelector(".agent-badge").textContent = label;
    }
  });
}

function drawTimeScope(raw, out) {
  const c = document.getElementById("timeScope");
  const ctx = c.getContext("2d");
  const w = c.width, h = c.height;
  ctx.clearRect(0, 0, w, h);
  ctx.strokeStyle = "rgba(0, 240, 255, 0.1)";
  ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke();

  const all = [...(raw || []), ...(out || [])].filter(Number.isFinite);
  if (!all.length) return;
  const maxA = Math.max(0.01, ...all.map(Math.abs));
  const plot = (arr, color, lw) => {
    if (!arr || arr.length < 2) return;
    const lim = Math.min(arr.length, 240);
    ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.beginPath();
    for (let i = 0; i < lim; i++) {
      const x = (i / (lim - 1)) * w;
      const y = h / 2 - ((Number.isFinite(arr[i]) ? arr[i] : 0) / maxA) * (h * 0.41);
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();
  };
  plot(raw, "rgba(255, 174, 0, 0.45)", 1.3);
  plot(out, "#00f0ff", 2.0);
}

function drawFreqScope(freqs, mags, peakHz = 0) {
  const c = document.getElementById("freqScope");
  const ctx = c.getContext("2d");
  const w = c.width, h = c.height;
  ctx.clearRect(0, 0, w, h);
  if (!freqs || !mags || !freqs.length) return;
  const maxM = Math.max(0.01, ...mags);
  const bw = Math.max(2, w / mags.length);
  for (let i = 0; i < mags.length; i++) {
    const bh = (mags[i] / maxM) * (h - 22);
    const x = (i / mags.length) * w;
    ctx.fillStyle = "#00f0ff";
    ctx.fillRect(x, h - 14 - bh, bw - 0.5, bh);
  }
  ctx.fillStyle = "#6ea8ba"; ctx.font = "10px Consolas";
  ctx.fillText("0 Hz", 4, h - 3);
  ctx.fillText(`PICO ${peakHz.toFixed(1)} Hz`, w / 2 - 30, h - 3);
  ctx.fillText(`${Math.round(freqs[freqs.length - 1])} Hz`, w - 46, h - 3);
}

function renderBackendResponse(data) {
  highlightAgents(data.executed_agents, data.status);
  const st = data.status === "error" ? "alert" : data.status === "degraded" ? "warn" : "idle";
  const pill = data.status === "error" ? "ERROR CONTENIDO" : data.status === "degraded" ? "DEGRADADO" : "EN LÍNEA";
  playHudBeep(data.status === "error" ? 300 : 960, 0.09);

  const outSamples = data.final_signal ? data.final_signal.samples : null;
  drawTimeScope(data.demo_raw_input_preview || null, outSamples);
  if (data.final_signal) {
    document.getElementById("timeMetric").textContent = `fs=${data.final_signal.sample_rate_hz} Hz · ${data.total_latency_ms} ms`;
  }

  const spec = (data.agent_results || []).find(
    (r) => r.agent_id === "spectral_analysis_agent" && r.data && r.data.spectrum_frequencies_hz
  );
  if (spec) {
    const dom = spec.metrics ? spec.metrics.dominant_frequency_hz || 0 : 0;
    drawFreqScope(spec.data.spectrum_frequencies_hz, spec.data.spectrum_magnitudes, dom);
    document.getElementById("freqMetric").textContent = `PICO: ${dom} Hz`;
  } else {
    drawFreqScope(null, null, 0);
    document.getElementById("freqMetric").textContent = data.status === "error" ? "BLOQUEADO" : "--";
  }

  const spoken = data.summary.replace(/\[[^\]]+\]\s*/g, "").slice(0, 260);
  speakJarvis(spoken, st, pill);
}

async function refreshObservability() {
  const [metrics, tracesResp] = await Promise.all([
    fetchJson("/api/metrics"),
    fetchJson("/api/traces?limit=12"),
  ]);
  document.getElementById("kpiExecutions").textContent = metrics.total_executions;
  document.getElementById("kpiSuccessRate").textContent = `${metrics.success_rate_pct}%`;
  document.getElementById("kpiLatency").textContent = `${metrics.avg_latency_ms} ms`;
  document.getElementById("kpiP95").textContent = `${metrics.p95_latency_ms} ms`;

  const log = document.getElementById("traceLog");
  if (!tracesResp.traces.length) {
    log.innerHTML = '<div class="trace-item">Sin trazas registradas aún.</div>';
    return;
  }
  log.innerHTML = tracesResp.traces
    .map((t) => {
      const cls = t.status === "error" ? " error" : t.status === "degraded" ? " warn" : "";
      const ag = t.executed_agents.length ? t.executed_agents.join(" → ") : "Ingesta";
      return `<div class="trace-item${cls}">
        <div class="trace-meta">[${t.status.toUpperCase()}] · ${t.total_latency_ms} ms · ${ag}</div>
        ${t.summary.slice(0, 120)}
      </div>`;
    })
    .join("");
}

async function runDemo(scenario, bits = 4) {
  if (micLiveActive) toggleLiveMicDSP();
  const data = await fetchJson(`/api/demo/${scenario}?bits=${bits}`, { method: "POST" });
  renderBackendResponse(data);
  await refreshObservability();
}

async function sendTextCommand(text) {
  if (!text) return;
  document.getElementById("voiceUser").textContent = `> USUARIO: "${text}"`;
  const low = text.toLowerCase();
  if (low.includes("error") || low.includes("nyquist")) return runDemo("error_nyquist");
  if (low.includes("degrad") || low.includes("nan")) return runDemo("degraded_nan");
  if (low.includes("12 bit") || low.includes("doce")) return runDemo("quantization_compare", 12);
  if (low.includes("cuantiz") || low.includes("4 bit")) return runDemo("quantization_compare", 4);
  if (low.includes("filtr") || low.includes("ruido") || low.includes("cadena")) return runDemo("pipeline_noisy");

  const data = await fetchJson("/api/orchestrate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: "hud-voice-session", modality: "text_command", text }),
  });
  renderBackendResponse(data);
  await refreshObservability();
}

function toggleVoiceCommand() {
  if (!SpeechRecognition) {
    speakJarvis("Su navegador no soporta reconocimiento de voz. Use Chrome o Edge.", "warn", "SIN SPEECH");
    return;
  }
  if (isRecognizing) { recognition.stop(); return; }
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  recognition = new SpeechRecognition();
  recognition.lang = "es-CO";
  recognition.interimResults = true;
  recognition.onstart = () => {
    isRecognizing = true;
    document.getElementById("talkBtn").classList.add("active");
    playHudBeep(1160, 0.08);
    setState("listening", "ESCUCHANDO", "ESCUCHANDO VOZ...");
  };
  recognition.onresult = (e) => {
    let tr = "";
    for (let i = e.resultIndex; i < e.results.length; i++) tr += e.results[i][0].transcript;
    document.getElementById("voiceUser").textContent = `> USUARIO: "${tr.trim()}"`;
    if (e.results[e.results.length - 1].isFinal) sendTextCommand(tr.trim());
  };
  recognition.onend = () => {
    isRecognizing = false;
    document.getElementById("talkBtn").classList.remove("active");
    if (jarvisState === "listening") setState("idle", "EN LÍNEA");
  };
  recognition.start();
}

async function toggleLiveMicDSP() {
  const btn = document.getElementById("micDspBtn");
  if (micLiveActive) {
    micLiveActive = false;
    if (micStream) micStream.getTracks().forEach((t) => t.stop());
    btn.classList.remove("active");
    btn.textContent = "◈ ESCÁNER FFT DE MI VOZ";
    setState("idle", "EN LÍNEA");
    return;
  }
  try {
    const ctx = ensureAudioCtx();
    micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const src = ctx.createMediaStreamSource(micStream);
    micAnalyser = ctx.createAnalyser();
    micAnalyser.fftSize = 1024;
    src.connect(micAnalyser);
    micDataTime = new Float32Array(micAnalyser.fftSize);
    micDataFreq = new Uint8Array(micAnalyser.frequencyBinCount);
    micLiveActive = true;
    btn.classList.add("active");
    btn.textContent = "◈ DETENER ESCÁNER VOZ";
    highlightAgents(["signal_conditioning_agent", "spectral_analysis_agent"], "success");
    speakJarvis("Escáner espectral de voz activado en vivo.", "listening", "FFT EN VIVO");
  } catch (err) {
    speakJarvis("No se pudo acceder al micrófono.", "alert", "SIN MICRÓFONO");
  }
}

async function initHud() {
  const [health, agentsResp] = await Promise.all([fetchJson("/api/health"), fetchJson("/api/agents")]);
  document.getElementById("healthBadge").textContent = "FASTAPI: ACTIVO";
  document.getElementById("modeBadge").textContent = `MODO: ${health.orchestrator_mode.toUpperCase()}`;
  document.getElementById("agentsCountLabel").textContent = `${agentsResp.count} ACTIVOS`;

  document.getElementById("agentsContainer").innerHTML = agentsResp.agents
    .map((a, idx) => `<div id="node-${a.agent_id}" class="agent-node">
      <div class="agent-head">
        <span class="agent-name">0${idx + 1} · ${a.name.replace("Agente de ", "")}</span>
        <span class="agent-badge">STANDBY</span>
      </div>
      <div class="agent-desc">${a.role}</div>
    </div>`)
    .join("");
  await refreshObservability();
}

// Eventos UI
document.getElementById("reactorTrigger").addEventListener("click", toggleVoiceCommand);
document.getElementById("talkBtn").addEventListener("click", toggleVoiceCommand);
document.getElementById("micDspBtn").addEventListener("click", toggleLiveMicDSP);
document.getElementById("stopBtn").addEventListener("click", () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  if (recognition && isRecognizing) recognition.stop();
  if (micLiveActive) toggleLiveMicDSP();
  setState("idle", "EN ESPERA");
});
document.getElementById("muteToggleBtn").addEventListener("click", () => {
  voiceEnabled = !voiceEnabled;
  document.getElementById("muteToggleBtn").textContent = voiceEnabled ? "VOZ: ACTIVA" : "VOZ: SILENCIADA";
  if (!voiceEnabled && "speechSynthesis" in window) window.speechSynthesis.cancel();
});
document.getElementById("sendCommandBtn").addEventListener("click", () => {
  const inp = document.getElementById("commandInput");
  sendTextCommand(inp.value.trim());
  inp.value = "";
});
document.getElementById("commandInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("sendCommandBtn").click();
});
document.querySelectorAll("[data-scenario]").forEach((btn) => {
  btn.addEventListener("click", () => runDemo(btn.dataset.scenario, btn.dataset.bits || 4));
});
document.getElementById("uploadWavBtn").addEventListener("click", async () => {
  const f = document.getElementById("wavFile");
  if (!f.files || !f.files.length) return alert("Selecciona un archivo .wav");
  const form = new FormData();
  form.append("file", f.files[0]);
  const cut = document.getElementById("wavCutoff").value.trim();
  if (cut) form.append("cutoff_hz", cut);
  const data = await fetchJson("/api/upload-wav", { method: "POST", body: form });
  renderBackendResponse(data);
  await refreshObservability();
});

// Animación 60 FPS del reactor holográfico
const rCanvas = document.getElementById("reactorCanvas");
const rCtx = rCanvas.getContext("2d");
let angle = 0;
function renderLoop() {
  angle += 0.015;
  if (micLiveActive && micAnalyser) {
    micAnalyser.getFloatTimeDomainData(micDataTime);
    micAnalyser.getByteFrequencyData(micDataFreq);
    let rms = 0;
    for (let i = 0; i < micDataTime.length; i++) rms += micDataTime[i] * micDataTime[i];
    audioEnergy = Math.min(1.0, 0.12 + Math.sqrt(rms / micDataTime.length) * 5.2);
    const sub = [];
    for (let i = 0; i < micDataTime.length; i += 6) sub.push(micDataTime[i]);
    drawTimeScope(null, sub);
    const freqs = [], mags = [];
    let maxIdx = 1;
    for (let i = 0; i < 96; i++) {
      freqs.push((i * audioCtx.sampleRate) / micAnalyser.fftSize);
      mags.push(micDataFreq[i] / 255);
      if (i > 1 && mags[i] > mags[maxIdx]) maxIdx = i;
    }
    drawFreqScope(freqs, mags, freqs[maxIdx] || 0);
  } else {
    const t = jarvisState === "speaking" ? 0.36 + 0.24 * Math.abs(Math.sin(angle * 7.5)) :
              jarvisState === "listening" ? 0.28 + 0.18 * Math.abs(Math.sin(angle * 4.5)) : 0.12;
    audioEnergy += (t - audioEnergy) * 0.18;
  }

  const w = rCanvas.width, h = rCanvas.height, cx = w / 2, cy = h / 2;
  rCtx.clearRect(0, 0, w, h);
  const primary = jarvisState === "alert" ? "#ff2e55" : jarvisState === "warn" ? "#ffae00" :
                  jarvisState === "listening" ? "#00ff9d" : "#00f0ff";

  const g = rCtx.createRadialGradient(cx, cy, 18, cx, cy, 145);
  g.addColorStop(0, primary + "55"); g.addColorStop(0.55, primary + "18"); g.addColorStop(1, "transparent");
  rCtx.fillStyle = g; rCtx.beginPath(); rCtx.arc(cx, cy, 145, 0, Math.PI * 2); rCtx.fill();

  rCtx.save(); rCtx.translate(cx, cy); rCtx.rotate(angle * 0.6); rCtx.strokeStyle = primary; rCtx.lineWidth = 2.2;
  for (let i = 0; i < 12; i++) {
    rCtx.beginPath(); rCtx.arc(0, 0, 130 + audioEnergy * 8, i * (Math.PI / 6), i * (Math.PI / 6) + 0.32); rCtx.stroke();
  }
  rCtx.restore();

  rCtx.save(); rCtx.translate(cx, cy); rCtx.rotate(-angle * 1.1);
  for (let i = 0; i < 48; i++) {
    const a = (i / 48) * Math.PI * 2;
    const mod = 8 + audioEnergy * 34 * (0.4 + 0.6 * Math.abs(Math.sin(angle * 5 + i * 0.7)));
    rCtx.strokeStyle = i % 3 === 0 ? primary : primary + "66"; rCtx.lineWidth = 2;
    rCtx.beginPath(); rCtx.moveTo(Math.cos(a) * 92, Math.sin(a) * 92); rCtx.lineTo(Math.cos(a) * (92 + mod), Math.sin(a) * (92 + mod)); rCtx.stroke();
  }
  rCtx.restore();

  rCtx.save(); rCtx.translate(cx, cy); rCtx.rotate(angle * 1.9); rCtx.strokeStyle = "#fff";
  rCtx.shadowColor = primary; rCtx.shadowBlur = 16; rCtx.lineWidth = 2.5; rCtx.setLineDash([28, 12, 8, 12]);
  rCtx.beginPath(); rCtx.arc(0, 0, 74 + audioEnergy * 5, 0, Math.PI * 2); rCtx.stroke(); rCtx.restore();

  document.getElementById("clockHud").textContent = new Date().toLocaleTimeString("es-CO", { hour12: false });
  requestAnimationFrame(renderLoop);
}

renderLoop();
initHud().catch(console.error);
