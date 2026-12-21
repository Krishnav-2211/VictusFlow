/* VictusFlow Dashboard Controller */

const NAV_TITLES = {
  home: "Home",
  insights: "Insights",
  dictionary: "Dictionary",
  snippets: "Snippets",
  style: "Style",
  scratchpad: "Scratchpad",
  settings: "Settings",
};

let currentSettings = null;
let historyEntries = [];

function loadLocal(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveLocal(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota errors
  }
}

function switchView(view) {
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("active", v.id === `view-${view}`);
  });
  document.getElementById("page-title").textContent = NAV_TITLES[view] || "VictusFlow";
}

function applyThemeUI(themeId) {
  const safe = ["ember", "carbon", "pulse"].includes(themeId) ? themeId : "ember";
  document.documentElement.dataset.theme = safe;

  const select = document.getElementById("theme-select");
  if (select && select.value !== safe) select.value = safe;

  document.querySelectorAll(".theme-swatch").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.themeId === safe);
  });
}

function setStatus(state, message) {
  const dot = document.getElementById("status-dot");
  const text = document.getElementById("status-text");
  dot.className = "status-dot";
  if (["listening", "processing", "error"].includes(state)) {
    dot.classList.add(state);
  }
  text.textContent = message || (state === "idle" ? "Ready" : state);
}

function formatTime(iso) {
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function createHistoryCard(entry) {
  const item = document.createElement("div");
  item.className = "item-card";

  const meta = document.createElement("div");
  meta.className = "item-meta";
  meta.innerHTML = `<span>${formatTime(entry.timestamp)} • ${entry.duration_seconds}s • ${entry.word_count}w</span><span class="pill-tag">${entry.mode || "raw"}</span>`;

  const body = document.createElement("div");
  body.className = "item-body";
  body.textContent = entry.text;

  const actions = document.createElement("div");
  actions.className = "item-actions";

  const copyBtn = document.createElement("button");
  copyBtn.className = "btn";
  copyBtn.textContent = "Copy";
  copyBtn.onclick = async () => {
    await window.victusAPI.copyText(entry.text);
    copyBtn.textContent = "Copied!";
    setTimeout(() => (copyBtn.textContent = "Copy"), 1100);
  };

  const delBtn = document.createElement("button");
  delBtn.className = "btn danger";
  delBtn.textContent = "Delete";
  delBtn.onclick = async () => {
    await window.victusAPI.deleteHistory(entry.id);
    historyEntries = historyEntries.filter((e) => e.id !== entry.id);
    renderHomeAndInsights();
  };

  actions.append(copyBtn, delBtn);
  item.append(meta, body, actions);
  return item;
}

function renderHomeAndInsights() {
  const count = historyEntries.length;
  const words = historyEntries.reduce((sum, e) => sum + (e.word_count || 0), 0);
  const totalSec = historyEntries.reduce((sum, e) => sum + (e.duration_seconds || 0), 0);

  document.getElementById("stat-count").textContent = String(count);
  document.getElementById("stat-words").textContent = String(words);

  if (currentSettings) {
    const llmOn = currentSettings.llm && currentSettings.llm.enabled && currentSettings.llm.mode !== "raw";
    document.getElementById("stat-mode").textContent = llmOn ? "Format" : "Raw";
  }

  const query = (document.getElementById("history-search").value || "").toLowerCase().trim();
  const recentContainer = document.getElementById("recent-list");
  const filtered = query
    ? historyEntries.filter((e) => (e.text || "").toLowerCase().includes(query))
    : historyEntries;

  if (filtered.length === 0) {
    recentContainer.className = "empty-state";
    recentContainer.textContent = query ? "No matching dictations." : "No dictations yet.";
  } else {
    recentContainer.className = "";
    recentContainer.innerHTML = "";
    for (const entry of filtered.slice(0, 25)) {
      recentContainer.appendChild(createHistoryCard(entry));
    }
  }

  document.getElementById("insight-duration").textContent = `${totalSec.toFixed(1)}s`;
  document.getElementById("insight-avg").textContent = count ? String(Math.round(words / count)) : "0";
  document.getElementById("insight-wpm").textContent = totalSec > 0 ? String(Math.round((words / totalSec) * 60)) : "0";

  const barsEl = document.getElementById("insights-bars");
  barsEl.innerHTML = "";
  const recent7 = historyEntries.slice(0, 7).reverse();
  const maxWords = Math.max(1, ...recent7.map((e) => e.word_count || 0));
  for (let i = 0; i < 7; i++) {
    const entry = recent7[i];
    const col = document.createElement("div");
    col.className = "bar-col";
    const bar = document.createElement("div");
    bar.className = i % 2 === 0 ? "bar alt" : "bar";
    const pct = entry ? Math.max(10, Math.round(((entry.word_count || 0) / maxWords) * 100)) : 8;
    bar.style.height = `${pct}%`;
    const lbl = document.createElement("span");
    lbl.className = "bar-label";
    lbl.textContent = entry ? `${entry.word_count || 0}w` : "-";
    col.append(bar, lbl);
    barsEl.appendChild(col);
  }
}

/* UI-Only Features: Dictionary, Snippets, Style, Scratchpad */
function renderDictionary() {
  const items = loadLocal("vf_dictionary", []);
  const el = document.getElementById("dict-list");
  if (!items.length) {
    el.className = "empty-state";
    el.textContent = "No dictionary entries yet.";
    return;
  }
  el.className = "";
  el.innerHTML = "";
  items.forEach((entry, idx) => {
    const card = document.createElement("div");
    card.className = "item-card";
    card.innerHTML = `<div class="item-meta"><strong>${entry.word}</strong><span>${entry.misheard || ""}</span></div>`;
    const del = document.createElement("button");
    del.className = "btn danger";
    del.textContent = "Remove";
    del.onclick = () => {
      items.splice(idx, 1);
      saveLocal("vf_dictionary", items);
      renderDictionary();
    };
    card.appendChild(del);
    el.appendChild(card);
  });
}

function renderSnippets() {
  const items = loadLocal("vf_snippets", []);
  const el = document.getElementById("snip-list");
  if (!items.length) {
    el.className = "empty-state";
    el.textContent = "No snippets yet.";
    return;
  }
  el.className = "";
  el.innerHTML = "";
  items.forEach((snip, idx) => {
    const card = document.createElement("div");
    card.className = "item-card";
    const meta = document.createElement("div");
    meta.className = "item-meta";
    meta.innerHTML = `<span class="pill-tag">${snip.trigger}</span>`;
    const body = document.createElement("div");
    body.className = "item-body";
    body.textContent = snip.content;
    const actions = document.createElement("div");
    actions.className = "item-actions";
    const copy = document.createElement("button");
    copy.className = "btn";
    copy.textContent = "Copy";
    copy.onclick = async () => {
      await window.victusAPI.copyText(snip.content);
      copy.textContent = "Copied!";
      setTimeout(() => (copy.textContent = "Copy"), 1100);
    };
    const del = document.createElement("button");
    del.className = "btn danger";
    del.textContent = "Delete";
    del.onclick = () => {
      items.splice(idx, 1);
      saveLocal("vf_snippets", items);
      renderSnippets();
    };
    actions.append(copy, del);
    card.append(meta, body, actions);
    el.appendChild(card);
  });
}

function renderStyles() {
  const items = loadLocal("vf_styles", [
    { app: "VS Code", tone: "Technical & Concise" },
    { app: "Discord / Chat", tone: "Casual" },
  ]);
  const el = document.getElementById("style-list");
  if (!items.length) {
    el.className = "empty-state";
    el.textContent = "No style profiles yet.";
    return;
  }
  el.className = "";
  el.innerHTML = "";
  items.forEach((prof, idx) => {
    const card = document.createElement("div");
    card.className = "item-card";
    card.innerHTML = `<div class="item-meta"><strong>${prof.app}</strong><span class="pill-tag">${prof.tone}</span></div>`;
    const del = document.createElement("button");
    del.className = "btn danger";
    del.textContent = "Remove";
    del.onclick = () => {
      items.splice(idx, 1);
      saveLocal("vf_styles", items);
      renderStyles();
    };
    card.appendChild(del);
    el.appendChild(card);
  });
}

function setupScratchpad() {
  const area = document.getElementById("scratch");
  const meta = document.getElementById("scratch-meta");
  const updateMeta = (savedText = "Saved") => {
    const words = area.value.trim() ? area.value.trim().split(/\s+/).length : 0;
    meta.textContent = `${words} words • ${savedText}`;
  };

  area.value = localStorage.getItem("vf_scratchpad") || "";
  updateMeta();

  area.addEventListener("input", () => {
    localStorage.setItem("vf_scratchpad", area.value);
    updateMeta("Saved");
  });

  document.getElementById("scratch-copy").addEventListener("click", async () => {
    await window.victusAPI.copyText(area.value);
    updateMeta("Copied!");
    setTimeout(() => updateMeta("Saved"), 1200);
  });

  document.getElementById("scratch-clear").addEventListener("click", () => {
    area.value = "";
    localStorage.setItem("vf_scratchpad", "");
    updateMeta("Cleared");
  });
}

function populateSettings(settings, devices = []) {
  currentSettings = settings;
  applyThemeUI(settings.theme || "ember");
  fillWhisperInputs(settings);

  const hotkey = (settings.hotkey && settings.hotkey.default) || "ctrl+shift+space";
  document.getElementById("sidebar-hotkey").textContent = hotkey.toUpperCase().replace(/\+/g, " + ");

  if (settings.hotkey) {
    document.getElementById("double-tap-lock").checked = settings.hotkey.double_tap_lock !== false;
  }
  if (settings.transforms) {
    document.getElementById("transforms-enabled").checked = settings.transforms.enabled !== false;
  }
  if (settings.whisper) {
    document.getElementById("whisper-language").value = settings.whisper.language || "auto";
  }
  if (settings.llm) {
    document.getElementById("llm-enabled").checked = Boolean(settings.llm.enabled);
    document.getElementById("llm-mode").value = settings.llm.mode || "format";
  }
  if (settings.transcription) {
    document.getElementById("auto-insert").checked = Boolean(settings.transcription.auto_insert);
    document.getElementById("restore-clipboard").checked = Boolean(settings.transcription.restore_clipboard);
  }

  const devSelect = document.getElementById("audio-device");
  devSelect.innerHTML = '<option value="">System Default</option>';
  for (const d of devices) {
    const opt = document.createElement("option");
    opt.value = String(d.index);
    opt.textContent = d.name;
    devSelect.appendChild(opt);
  }
  if (settings.audio && settings.audio.device !== null && settings.audio.device !== undefined) {
    devSelect.value = String(settings.audio.device);
  }
}

function setPathStatus(id, check) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = check.message;
  el.className = "path-status " + (check.ok ? (check.warning ? "warn" : "ok") : "bad");
}

function renderWhisperStatus(status) {
  if (!status) return;
  setPathStatus("whisper-exe-status", status.executable);
  setPathStatus("whisper-model-status", status.model);
  document.getElementById("whisper-banner").hidden = Boolean(status.ready);
}

function fillWhisperInputs(settings) {
  const whisper = (settings && settings.whisper) || {};
  document.getElementById("whisper-exe").value = whisper.executable || "";
  document.getElementById("whisper-model").value = whisper.model || "";
}

async function refreshWhisperStatus() {
  try {
    renderWhisperStatus(await window.victusAPI.getWhisperStatus());
  } catch (err) {
    document.getElementById("whisper-action-result").textContent = String(err.message || err);
  }
}

async function saveWhisperPaths() {
  const result = document.getElementById("whisper-action-result");
  result.textContent = "";
  result.className = "path-status";
  try {
    await savePatch({
      whisper: {
        executable: document.getElementById("whisper-exe").value,
        model: document.getElementById("whisper-model").value,
      },
    });
    fillWhisperInputs(currentSettings);
    await refreshWhisperStatus();
  } catch (err) {
    result.textContent = String(err.message || err);
    result.className = "path-status bad";
  }
}

async function pickWhisperFile(kind, inputId) {
  const picked = await window.victusAPI.pickFile(kind);
  if (!picked) return;
  document.getElementById(inputId).value = picked;
  await saveWhisperPaths();
}

async function detectWhisper() {
  const btn = document.getElementById("whisper-detect");
  const result = document.getElementById("whisper-action-result");
  btn.disabled = true;
  btn.textContent = "Searching...";
  result.className = "path-status";
  result.textContent = "";
  try {
    const found = await window.victusAPI.detectWhisper();
    currentSettings = found.settings;
    fillWhisperInputs(currentSettings);
    renderWhisperStatus(found.status);
    if (found.status.ready) {
      result.textContent = "Whisper engine and model found.";
      result.className = "path-status ok";
    } else {
      result.textContent = "Not everything was found automatically. Use Browse for the missing item.";
      result.className = "path-status warn";
    }
  } catch (err) {
    result.textContent = String(err.message || err);
    result.className = "path-status bad";
  } finally {
    btn.disabled = false;
    btn.textContent = "Auto-detect";
  }
}

async function testWhisper() {
  const btn = document.getElementById("whisper-test");
  const result = document.getElementById("whisper-action-result");
  btn.disabled = true;
  result.className = "path-status";
  result.textContent = "Testing...";
  try {
    const outcome = await window.victusAPI.testWhisper();
    result.textContent = outcome.message;
    result.className = "path-status " + (outcome.ok ? "ok" : "bad");
  } catch (err) {
    result.textContent = String(err.message || err);
    result.className = "path-status bad";
  } finally {
    btn.disabled = false;
  }
}

async function savePatch(patch) {
  currentSettings = await window.victusAPI.saveSettings(patch);
  renderHomeAndInsights();
}

function setupEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("open-scratchpad-btn").addEventListener("click", () => {
    switchView("scratchpad");
    document.getElementById("scratch").focus();
  });

  window.victusAPI.getAppVersion().then((version) => {
    document.getElementById("app-version").textContent = "v" + version;
  }).catch(() => {});

  document.getElementById("whisper-exe").addEventListener("change", saveWhisperPaths);
  document.getElementById("whisper-model").addEventListener("change", saveWhisperPaths);
  document.getElementById("whisper-exe-browse").addEventListener("click", () => pickWhisperFile("executable", "whisper-exe"));
  document.getElementById("whisper-model-browse").addEventListener("click", () => pickWhisperFile("model", "whisper-model"));
  document.getElementById("whisper-detect").addEventListener("click", detectWhisper);
  document.getElementById("whisper-test").addEventListener("click", testWhisper);
  document.getElementById("whisper-banner-btn").addEventListener("click", () => switchView("settings"));

  document.getElementById("theme-select").addEventListener("change", (e) => {
    applyThemeUI(e.target.value);
    savePatch({ theme: e.target.value });
  });

  document.querySelectorAll(".theme-swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyThemeUI(btn.dataset.themeId);
      savePatch({ theme: btn.dataset.themeId });
    });
  });

  document.getElementById("whisper-language").addEventListener("change", (e) => {
    savePatch({ whisper: { language: e.target.value } });
  });

  document.getElementById("audio-device").addEventListener("change", (e) => {
    savePatch({ audio: { device: e.target.value === "" ? null : Number(e.target.value) } });
  });

  document.getElementById("double-tap-lock").addEventListener("change", (e) => {
    savePatch({ hotkey: { double_tap_lock: e.target.checked } });
  });

  document.getElementById("transforms-enabled").addEventListener("change", (e) => {
    savePatch({ transforms: { enabled: e.target.checked } });
  });

  document.getElementById("llm-enabled").addEventListener("change", (e) => {
    savePatch({ llm: { enabled: e.target.checked } });
  });

  document.getElementById("llm-mode").addEventListener("change", (e) => {
    savePatch({ llm: { mode: e.target.value } });
  });

  document.getElementById("auto-insert").addEventListener("change", (e) => {
    savePatch({ transcription: { auto_insert: e.target.checked } });
  });

  document.getElementById("restore-clipboard").addEventListener("change", (e) => {
    savePatch({ transcription: { restore_clipboard: e.target.checked } });
  });

  document.getElementById("history-search").addEventListener("input", renderHomeAndInsights);

  document.getElementById("clear-history-btn").addEventListener("click", async () => {
    await window.victusAPI.clearHistory();
    historyEntries = [];
    renderHomeAndInsights();
  });

  document.getElementById("dict-add").addEventListener("click", () => {
    const word = document.getElementById("dict-word").value.trim();
    const misheard = document.getElementById("dict-misheard").value.trim();
    if (!word) return;
    const items = loadLocal("vf_dictionary", []);
    items.unshift({ word, misheard });
    saveLocal("vf_dictionary", items);
    document.getElementById("dict-word").value = "";
    document.getElementById("dict-misheard").value = "";
    renderDictionary();
  });

  document.getElementById("snip-add").addEventListener("click", () => {
    const trigger = document.getElementById("snip-trigger").value.trim();
    const content = document.getElementById("snip-content").value.trim();
    if (!trigger || !content) return;
    const items = loadLocal("vf_snippets", []);
    items.unshift({ trigger, content });
    saveLocal("vf_snippets", items);
    document.getElementById("snip-trigger").value = "";
    document.getElementById("snip-content").value = "";
    renderSnippets();
  });

  document.getElementById("style-add").addEventListener("click", () => {
    const app = document.getElementById("style-app").value.trim();
    const tone = document.getElementById("style-tone").value.trim();
    if (!app || !tone) return;
    const items = loadLocal("vf_styles", []);
    items.unshift({ app, tone });
    saveLocal("vf_styles", items);
    document.getElementById("style-app").value = "";
    document.getElementById("style-tone").value = "";
    renderStyles();
  });

  window.victusAPI.onThemeChanged((theme) => applyThemeUI(theme));
  window.victusAPI.onStatus((status) => setStatus(status.state, status.message));
  window.victusAPI.onTranscript((payload) => {
    if (payload && payload.entry) {
      historyEntries.unshift(payload.entry);
      renderHomeAndInsights();
    }
  });
  window.victusAPI.onReady(async (payload) => {
    const devices = await window.victusAPI.listDevices().catch(() => []);
    if (payload.settings) populateSettings(payload.settings, devices);
    if (payload.whisper) renderWhisperStatus(payload.whisper);
    if (Array.isArray(payload.history)) historyEntries = payload.history;
    renderHomeAndInsights();
    setStatus("idle", "Ready");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  applyThemeUI(window.victusAPI.initialTheme || "ember");
  setupScratchpad();
  renderDictionary();
  renderSnippets();
  renderStyles();
  renderHomeAndInsights();
  setupEvents();
});
