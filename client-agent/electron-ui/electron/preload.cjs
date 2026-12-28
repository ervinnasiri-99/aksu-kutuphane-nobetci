const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("aksuClient", {
  getEnv: () => ipcRenderer.invoke("aksu:get-env"),
  setMode: (mode, bounds) => ipcRenderer.send("aksu:set-mode", { mode, bounds }),
  resizeWidget: (width, height) => ipcRenderer.send("aksu:resize-widget", { width, height }),
  setWatchBanner: (banner) => ipcRenderer.send("aksu:watch-banner", banner),
  quit: () => ipcRenderer.send("aksu:quit"),
  onOpenAdminPin: (cb) => ipcRenderer.on("aksu:open-admin-pin", () => cb()),
  onWatchBannerData: (cb) => ipcRenderer.on("aksu:watch-banner-data", (_ev, data) => cb(data)),
});
