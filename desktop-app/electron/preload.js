const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("aksuDesktop", {
  getConfig: () => ipcRenderer.invoke("aksu:get-config"),
  saveServerUrl: (url) => ipcRenderer.invoke("aksu:save-server-url", url),
  retryConnect: () => ipcRenderer.invoke("aksu:retry"),
});
