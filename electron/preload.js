const { contextBridge, ipcRenderer } = require("electron");

// Apply saved theme synchronously before first paint to prevent flash
const initialTheme = ipcRenderer.sendSync("get-initial-theme");
if (initialTheme && typeof document !== "undefined" && document.documentElement) {
  document.documentElement.dataset.theme = initialTheme;
}

contextBridge.exposeInMainWorld("overlay", {
  onLevel: (cb) => ipcRenderer.on("overlay:level", (_e, v) => cb(v)),
});

contextBridge.exposeInMainWorld("victusAPI", {
  initialTheme,
  getSettings: () => ipcRenderer.invoke("get-settings"),
  saveSettings: (patch) => ipcRenderer.invoke("save-settings", patch),
  getAppVersion: () => ipcRenderer.invoke("app-version"),
  getWhisperStatus: () => ipcRenderer.invoke("whisper-status"),
  detectWhisper: () => ipcRenderer.invoke("whisper-detect"),
  testWhisper: () => ipcRenderer.invoke("whisper-test"),
  pickFile: (kind) => ipcRenderer.invoke("pick-file", kind),
  getHistory: () => ipcRenderer.invoke("get-history"),
  deleteHistory: (id) => ipcRenderer.invoke("delete-history", id),
  clearHistory: () => ipcRenderer.invoke("clear-history"),
  listDevices: () => ipcRenderer.invoke("list-devices"),
  copyText: (text) => ipcRenderer.invoke("copy-text", text),
  onThemeChanged: (cb) => ipcRenderer.on("theme-changed", (_e, theme) => cb(theme)),
  onStatus: (cb) => ipcRenderer.on("backend-status", (_e, status) => cb(status)),
  onTranscript: (cb) => ipcRenderer.on("transcript-added", (_e, payload) => cb(payload)),
  onReady: (cb) => ipcRenderer.on("backend-ready", (_e, payload) => cb(payload)),
});
