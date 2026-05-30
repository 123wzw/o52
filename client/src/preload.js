const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("clipSync", {
  getStatus: () => ipcRenderer.invoke("get-status"),
  reconnect: () => ipcRenderer.invoke("reconnect"),
  searchClips: (query) => ipcRenderer.invoke("search-clips", query),
  analyzeMeltCurve: (data) => ipcRenderer.invoke("analyze-melt-curve", data),
  generateMeltDemo: (params) => ipcRenderer.invoke("generate-melt-demo", params),

  onConnectionStatus: (callback) => {
    ipcRenderer.on("connection-status", (_, data) => callback(data));
  },
  onClipSent: (callback) => {
    ipcRenderer.on("clip-sent", (_, data) => callback(data));
  },
  onClipReceived: (callback) => {
    ipcRenderer.on("clip-received", (_, data) => callback(data));
  },
  onSyncAck: (callback) => {
    ipcRenderer.on("sync-ack", (_, data) => callback(data));
  },
});
