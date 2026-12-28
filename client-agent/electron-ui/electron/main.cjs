const { app, BrowserWindow, ipcMain, screen } = require("electron");
const path = require("path");

const BRIDGE_URL = process.env.AKSU_BRIDGE_URL || "";
const KIOSK_MODE = process.env.AKSU_KIOSK_MODE === "1";

let mainWin = null;
let watchWin = null;
let currentMode = "lock"; // lock | widget | setup | tamper

function getLoadTarget(hash = "") {
  const devUrl = process.env.AKSU_DEV_URL;
  if (devUrl) return { type: "url", value: `${devUrl}${hash}` };
  return { type: "file", value: path.join(__dirname, "..", "dist", "index.html"), hash };
}

function loadInto(win, hash = "") {
  const target = getLoadTarget(hash);
  if (target.type === "url") {
    win.loadURL(target.value);
  } else {
    win.loadFile(target.value, hash ? { hash: hash.replace(/^#/, "") } : undefined);
  }
}

function createMainWindow() {
  const { width, height } = screen.getPrimaryDisplay().bounds;
  mainWin = new BrowserWindow({
    width,
    height,
    x: 0,
    y: 0,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: KIOSK_MODE,
    resizable: false,
    hasShadow: false,
    backgroundColor: "#00000000",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWin.setAlwaysOnTop(true, "screen-saver");
  if (KIOSK_MODE) {
    mainWin.setFullScreen(true);
    mainWin.on("close", (ev) => {
      if (currentMode === "lock" || currentMode === "tamper") {
        ev.preventDefault();
        mainWin.webContents.send("aksu:open-admin-pin");
      }
    });
  }

  loadInto(mainWin);
}

function setWindowMode(mode, bounds) {
  if (!mainWin || mainWin.isDestroyed()) return;
  currentMode = mode;
  const primary = screen.getPrimaryDisplay();

  if (mode === "lock" || mode === "tamper") {
    mainWin.setIgnoreMouseEvents(false);
    mainWin.setResizable(false);
    if (KIOSK_MODE) {
      mainWin.setFullScreen(true);
    } else {
      mainWin.setBounds(primary.bounds);
    }
    mainWin.setAlwaysOnTop(true, "screen-saver");
    mainWin.focus();
  } else if (mode === "widget") {
    if (mainWin.isFullScreen()) mainWin.setFullScreen(false);
    const w = (bounds && bounds.width) || 340;
    const h = (bounds && bounds.height) || 148;
    const x = primary.workArea.x + primary.workArea.width - w - 16;
    const y = primary.workArea.y + 16;
    mainWin.setBounds({ x, y, width: w, height: h });
    mainWin.setAlwaysOnTop(true, "floating");
  } else if (mode === "setup") {
    if (mainWin.isFullScreen()) mainWin.setFullScreen(false);
    const w = 520;
    const h = 620;
    const x = primary.workArea.x + Math.round((primary.workArea.width - w) / 2);
    const y = primary.workArea.y + Math.round((primary.workArea.height - h) / 2);
    mainWin.setBounds({ x, y, width: w, height: h });
    mainWin.setAlwaysOnTop(false);
    mainWin.focus();
  }
}

function updateWatchBanner(banner) {
  if (!banner) {
    if (watchWin && !watchWin.isDestroyed()) {
      watchWin.close();
    }
    watchWin = null;
    return;
  }
  const primary = screen.getPrimaryDisplay();
  const w = 620;
  const h = 88;
  const x = primary.workArea.x + Math.round((primary.workArea.width - w) / 2);
  const y = primary.workArea.y + 14;

  if (!watchWin || watchWin.isDestroyed()) {
    watchWin = new BrowserWindow({
      width: w,
      height: h,
      x,
      y,
      frame: false,
      transparent: true,
      alwaysOnTop: true,
      skipTaskbar: true,
      focusable: false,
      resizable: false,
      hasShadow: false,
      backgroundColor: "#00000000",
      webPreferences: {
        preload: path.join(__dirname, "preload.cjs"),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
      },
    });
    watchWin.setAlwaysOnTop(true, "screen-saver");
    watchWin.setIgnoreMouseEvents(true, { forward: true });
    loadInto(watchWin, "#watch-banner");
    watchWin.webContents.once("did-finish-load", () => {
      if (watchWin && !watchWin.isDestroyed()) {
        watchWin.webContents.send("aksu:watch-banner-data", banner);
      }
    });
  } else {
    watchWin.webContents.send("aksu:watch-banner-data", banner);
  }
}

app.whenReady().then(() => {
  ipcMain.handle("aksu:get-env", () => ({
    bridgeUrl: BRIDGE_URL,
    kioskMode: KIOSK_MODE,
  }));

  ipcMain.on("aksu:set-mode", (_ev, payload) => {
    if (payload && payload.mode) {
      setWindowMode(payload.mode, payload.bounds);
    }
  });

  ipcMain.on("aksu:resize-widget", (_ev, { width, height }) => {
    if (!mainWin || mainWin.isDestroyed() || currentMode !== "widget") return;
    const cur = mainWin.getBounds();
    const primary = screen.getPrimaryDisplay().workArea;
    const nx = Math.min(cur.x, primary.x + primary.width - width - 12);
    const ny = Math.min(cur.y, primary.y + primary.height - height - 12);
    mainWin.setBounds({ x: Math.max(primary.x, nx), y: Math.max(primary.y, ny), width, height });
  });

  ipcMain.on("aksu:watch-banner", (_ev, banner) => {
    updateWatchBanner(banner);
  });

  ipcMain.on("aksu:quit", () => {
    currentMode = "exiting";
    app.quit();
  });

  createMainWindow();
});

app.on("window-all-closed", () => {
  app.quit();
});
