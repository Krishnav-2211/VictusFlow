const { app, BrowserWindow, Tray, Menu, ipcMain, nativeImage, screen, clipboard, dialog } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");

const PROJECT_ROOT = path.resolve(__dirname, "..");

// Installed app: code is inside app.asar, the Python backend and bundled Whisper are in
// the resources folder, and the user's settings/history live in AppData.
// Running from source (npm start): everything is the project folder.
const IS_PACKAGED = app.isPackaged;
const RESOURCES_DIR = IS_PACKAGED ? process.resourcesPath : PROJECT_ROOT;
const DATA_DIR = IS_PACKAGED ? app.getPath("userData") : PROJECT_ROOT;

const SETTINGS_PATH = path.join(DATA_DIR, "config", "settings.json");
const DEFAULT_SETTINGS_PATH = path.join(RESOURCES_DIR, "config", "settings.default.json");
const PYTHON_EXE = path.join(PROJECT_ROOT, ".venv", "Scripts", "python.exe");
const BRIDGE_SCRIPT = path.join(PROJECT_ROOT, "backend_bridge.py");
const BACKEND_EXE = path.join(process.resourcesPath || "", "backend", "victusflow-backend.exe");

const VALID_THEMES = new Set(["ember", "carbon", "pulse"]);
const THEME_BG = {
  ember: "#17140f",
  carbon: "#0d1117",
  pulse: "#0a0f0d",
};

let currentTheme = "ember";
let dashboardWindow = null;
let overlayWindow = null;
let tray = null;
let pythonProc = null;
let isQuitting = false;
let reqCounter = 0;
const pendingRequests = new Map();

function readThemeFromDisk() {
  try {
    const source = fs.existsSync(SETTINGS_PATH) ? SETTINGS_PATH : DEFAULT_SETTINGS_PATH;
    const raw = JSON.parse(fs.readFileSync(source, "utf-8"));
    const t = String(raw.theme || "ember").toLowerCase().trim();
    return VALID_THEMES.has(t) ? t : "ember";
  } catch {
    return "ember";
  }
}

function getThemeIconPath(theme) {
  const safe = VALID_THEMES.has(theme) ? theme : "ember";
  return path.join(PROJECT_ROOT, "assets", "icons", `icon-${safe}.png`);
}

function getThemeIcon(theme) {
  return nativeImage.createFromPath(getThemeIconPath(theme));
}

function broadcast(channel, payload) {
  for (const win of [dashboardWindow, overlayWindow]) {
    if (win && !win.isDestroyed()) {
      win.webContents.send(channel, payload);
    }
  }
}

function applyThemeEverywhere(theme) {
  const safe = VALID_THEMES.has(theme) ? theme : "ember";
  currentTheme = safe;
  const icon = getThemeIcon(safe);
  if (tray) {
    tray.setImage(icon);
  }
  if (dashboardWindow && !dashboardWindow.isDestroyed()) {
    dashboardWindow.setIcon(icon);
  }
  broadcast("theme-changed", safe);
}

function sendBridgeCommand(cmd, extra = {}, timeoutMs = 10000) {
  return new Promise((resolve, reject) => {
    if (!pythonProc || pythonProc.killed) {
      reject(new Error("Python backend is not running."));
      return;
    }
    const reqId = ++reqCounter;
    pendingRequests.set(reqId, { resolve, reject });
    const line = JSON.stringify({ req_id: reqId, cmd, ...extra }) + "\n";
    pythonProc.stdin.write(line, "utf-8");

    setTimeout(() => {
      if (pendingRequests.has(reqId)) {
        pendingRequests.delete(reqId);
        reject(new Error(`Backend command '${cmd}' timed out.`));
      }
    }, timeoutMs);
  });
}

function startPythonBridge() {
  let exe;
  let args;
  if (IS_PACKAGED) {
    exe = BACKEND_EXE;
    args = [];
  } else {
    exe = fs.existsSync(PYTHON_EXE) ? PYTHON_EXE : "python";
    args = [BRIDGE_SCRIPT];
  }
  fs.mkdirSync(DATA_DIR, { recursive: true });
  pythonProc = spawn(exe, args, {
    cwd: DATA_DIR,
    env: {
      ...process.env,
      PYTHONUNBUFFERED: "1",
      PYTHONIOENCODING: "utf-8",
      VICTUSFLOW_APP_ROOT: RESOURCES_DIR,
      VICTUSFLOW_DATA_DIR: DATA_DIR,
    },
    stdio: ["pipe", "pipe", "pipe"],
    windowsHide: true,
  });

  let stdoutBuffer = "";
  pythonProc.stdout.on("data", (chunk) => {
    stdoutBuffer += chunk.toString("utf-8");
    const lines = stdoutBuffer.split(/\r?\n/);
    stdoutBuffer = lines.pop() || "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      let msg;
      try {
        msg = JSON.parse(trimmed);
      } catch {
        continue;
      }

      if (msg.req_id !== undefined && pendingRequests.has(msg.req_id)) {
        const { resolve, reject } = pendingRequests.get(msg.req_id);
        pendingRequests.delete(msg.req_id);
        if (msg.ok) resolve(msg.data);
        else reject(new Error(msg.error || "Backend error"));
        continue;
      }

      if (msg.event === "level") {
        if (overlayWindow && !overlayWindow.isDestroyed()) {
          overlayWindow.webContents.send("overlay:level", msg.v);
        }
        continue;
      }

      if (msg.event === "status") {
        broadcast("backend-status", msg);
        if (overlayWindow && !overlayWindow.isDestroyed()) {
          if (msg.state === "listening" || msg.state === "processing") {
            overlayWindow.showInactive();
          } else {
            overlayWindow.hide();
          }
        }
      } else if (msg.event === "transcript") {
        broadcast("transcript-added", msg);
      } else if (msg.event === "ready") {
        broadcast("backend-ready", msg);
      }
    }
  });

  pythonProc.stderr.on("data", (chunk) => {
    const text = chunk.toString("utf-8").trim();
    if (text) console.error("[Python]", text);
  });

  pythonProc.on("exit", (code) => {
    if (!isQuitting) {
      broadcast("backend-status", {
        state: "error",
        message: `Backend exited unexpectedly (code ${code}).`,
      });
    }
  });
}

function createDashboardWindow() {
  dashboardWindow = new BrowserWindow({
    width: 1040,
    height: 700,
    minWidth: 840,
    minHeight: 560,
    title: "VictusFlow",
    backgroundColor: THEME_BG[currentTheme] || THEME_BG.ember,
    icon: getThemeIcon(currentTheme),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  dashboardWindow.setMenuBarVisibility(false);
  dashboardWindow.loadFile(path.join(PROJECT_ROOT, "renderer", "dashboard", "index.html"));

  dashboardWindow.on("close", (event) => {
    if (!isQuitting) {
      event.preventDefault();
      dashboardWindow.hide();
    }
  });
}

function createOverlayWindow() {
  const { workArea } = screen.getPrimaryDisplay();
  const width = 260;
  const height = 64;
  const x = Math.round(workArea.x + (workArea.width - width) / 2);
  const y = Math.round(workArea.y + workArea.height - height - 24);

  overlayWindow = new BrowserWindow({
    width,
    height,
    x,
    y,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: false,
    resizable: false,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  overlayWindow.setIgnoreMouseEvents(true);
  overlayWindow.loadFile(path.join(PROJECT_ROOT, "renderer", "overlay", "overlay.html"));
}

function createTray() {
  tray = new Tray(getThemeIcon(currentTheme));
  tray.setToolTip("VictusFlow — Local Voice Typing");
  const contextMenu = Menu.buildFromTemplate([
    {
      label: "Open VictusFlow",
      click: () => {
        if (dashboardWindow) {
          dashboardWindow.show();
          dashboardWindow.focus();
        }
      },
    },
    { type: "separator" },
    {
      label: "Quit VictusFlow",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(contextMenu);
  tray.on("click", () => {
    if (dashboardWindow) {
      if (dashboardWindow.isVisible()) {
        dashboardWindow.focus();
      } else {
        dashboardWindow.show();
      }
    }
  });
}

ipcMain.on("get-initial-theme", (event) => {
  event.returnValue = currentTheme;
});

ipcMain.handle("get-settings", () => sendBridgeCommand("get_settings"));

ipcMain.handle("save-settings", async (_event, patch) => {
  const updated = await sendBridgeCommand("update_settings", { settings: patch });
  if (patch && typeof patch.theme === "string") {
    applyThemeEverywhere(patch.theme);
  }
  return updated;
});

ipcMain.handle("app-version", () => app.getVersion());
ipcMain.handle("whisper-status", () => sendBridgeCommand("whisper_status"));
ipcMain.handle("whisper-detect", () => sendBridgeCommand("detect_whisper", {}, 30000));
ipcMain.handle("whisper-test", () => sendBridgeCommand("test_whisper", {}, 30000));

ipcMain.handle("pick-file", async (_event, kind) => {
  const isModel = kind === "model";
  const result = await dialog.showOpenDialog(dashboardWindow, {
    title: isModel ? "Choose a Whisper model (ggml .bin)" : "Choose whisper-cli.exe",
    properties: ["openFile"],
    filters: isModel
      ? [{ name: "Whisper model (ggml .bin)", extensions: ["bin"] }, { name: "All files", extensions: ["*"] }]
      : [{ name: "whisper-cli.exe", extensions: ["exe"] }, { name: "All files", extensions: ["*"] }],
  });
  return result.canceled || result.filePaths.length === 0 ? null : result.filePaths[0];
});

ipcMain.handle("get-history", () => sendBridgeCommand("get_history"));
ipcMain.handle("delete-history", (_event, id) => sendBridgeCommand("delete_history", { id }));
ipcMain.handle("clear-history", () => sendBridgeCommand("clear_history"));
ipcMain.handle("list-devices", () => sendBridgeCommand("list_devices"));
ipcMain.handle("copy-text", (_event, text) => {
  clipboard.writeText(String(text || ""));
  return true;
});

app.setAppUserModelId("com.victusflow.app");

app.whenReady().then(() => {
  currentTheme = readThemeFromDisk();
  createDashboardWindow();
  createOverlayWindow();
  createTray();
  startPythonBridge();
});

app.on("before-quit", () => {
  isQuitting = true;
  if (pythonProc && !pythonProc.killed) {
    try {
      pythonProc.stdin.write(JSON.stringify({ req_id: 0, cmd: "shutdown" }) + "\n");
      setTimeout(() => {
        if (pythonProc && !pythonProc.killed) pythonProc.kill();
      }, 400);
    } catch {
      pythonProc.kill();
    }
  }
});
