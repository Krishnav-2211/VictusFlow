const BAR_WEIGHTS = [0.45, 0.75, 1.0, 0.75, 0.45];
const MIN_HEIGHT = 4;
const MAX_HEIGHT = 22;

let targetLevel = 0;
let smoothedLevel = 0;
let isListening = false;
let rafId = null;

function getBars() {
  return Array.from(document.querySelectorAll("#overlay-pill .bar"));
}

function resetBars() {
  targetLevel = 0;
  smoothedLevel = 0;
  for (const bar of getBars()) {
    bar.style.height = `${MIN_HEIGHT}px`;
  }
}

function stopAnimation() {
  if (rafId !== null) {
    cancelAnimationFrame(rafId);
    rafId = null;
  }
  resetBars();
}

function tick() {
  if (!isListening) {
    rafId = null;
    return;
  }

  smoothedLevel =
    targetLevel > smoothedLevel
      ? smoothedLevel + (targetLevel - smoothedLevel) * 0.6
      : smoothedLevel + (targetLevel - smoothedLevel) * 0.12;

  const bars = getBars();
  if (smoothedLevel < 0.05) {
    for (const bar of bars) {
      bar.style.height = `${MIN_HEIGHT}px`;
    }
  } else {
    bars.forEach((bar, i) => {
      const weight = BAR_WEIGHTS[i] ?? 0.6;
      const jitter = 0.9 + Math.random() * 0.2;
      const scaled = Math.min(1, smoothedLevel * weight * jitter);
      const px = MIN_HEIGHT + scaled * (MAX_HEIGHT - MIN_HEIGHT);
      bar.style.height = `${px.toFixed(1)}px`;
    });
  }

  rafId = requestAnimationFrame(tick);
}

function startAnimation() {
  if (rafId === null) {
    rafId = requestAnimationFrame(tick);
  }
}

if (window.victusAPI) {
  document.documentElement.dataset.theme = window.victusAPI.initialTheme || "ember";

  window.victusAPI.onThemeChanged((theme) => {
    document.documentElement.dataset.theme = theme;
  });

  window.victusAPI.onStatus((status) => {
    const dot = document.getElementById("overlay-dot");
    const label = document.getElementById("overlay-label");
    const wave = document.querySelector(".wave");

    if (status.state === "listening") {
      isListening = true;
      dot.className = "dot";
      wave.className = "wave";
      label.textContent = status.locked ? "Hands-free..." : "Listening...";
      startAnimation();
    } else if (status.state === "processing") {
      isListening = false;
      stopAnimation();
      dot.className = "dot processing";
      wave.className = "wave processing";
      label.textContent = status.message && status.message.startsWith("Transforming")
        ? status.message
        : "Transcribing...";
    } else {
      isListening = false;
      stopAnimation();
      dot.className = "dot";
      wave.className = "wave";
    }
  });
}

if (window.overlay && window.overlay.onLevel) {
  window.overlay.onLevel((v) => {
    if (isListening && typeof v === "number" && Number.isFinite(v)) {
      targetLevel = Math.max(0, Math.min(1, v));
    }
  });
}
