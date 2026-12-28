const { app, BrowserWindow, Menu, Tray, ipcMain, nativeImage, shell } = require("electron");
const fs = require("fs");
const path = require("path");

const APP_TITLE = "Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi";
const BUNDLED_CONFIG = path.join(__dirname, "config.json");

let mainWindow = null;
let tray = null;
let isQuitting = false;
let lastError = "";

function userConfigPath() {
  return path.join(app.getPath("userData"), "config.json");
}

function readJsonSafe(filePath) {
  try {
    if (fs.existsSync(filePath)) {
      return JSON.parse(fs.readFileSync(filePath, "utf8"));
    }
  } catch {
    // ignore corrupt config
  }
  return {};
}

function getServerUrl() {
  if (process.env.AKSU_PANEL_URL && process.env.AKSU_PANEL_URL.trim()) {
    return process.env.AKSU_PANEL_URL.trim().replace(/\/+$/, "");
  }
  const userCfg = readJsonSafe(userConfigPath());
  if (userCfg.serverUrl && userCfg.serverUrl.trim()) {
    return userCfg.serverUrl.trim().replace(/\/+$/, "");
  }
  const bundled = readJsonSafe(BUNDLED_CONFIG);
  if (bundled.serverUrl && bundled.serverUrl.trim()) {
    return bundled.serverUrl.trim().replace(/\/+$/, "");
  }
  return "";
}

function saveServerUrl(url) {
  const cleaned = String(url || "").trim().replace(/\/+$/, "");
  if (!/^https?:\/\/[^/\s]+/i.test(cleaned)) {
    throw new Error("Geçerli bir https:// veya http:// sunucu adresi girin.");
  }
  const cfgPath = userConfigPath();
  fs.mkdirSync(path.dirname(cfgPath), { recursive: true });
  fs.writeFileSync(cfgPath, JSON.stringify({ serverUrl: cleaned }, null, 2), "utf8");
  return cleaned;
}

function createTrayIcon() {
  const pngPath = path.join(__dirname, "aksu-logo.png");
  if (fs.existsSync(pngPath)) {
    const img = nativeImage.createFromPath(pngPath);
    if (!img.isEmpty()) return img;
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">
    <rect width="32" height="32" rx="7" fill="#0b0e11"/>
    <rect x="2" y="2" width="28" height="28" rx="6" fill="none" stroke="#00b8d9" stroke-width="2"/>
    <text x="16" y="21" text-anchor="middle" font-family="Segoe UI,Arial" font-size="14" font-weight="700" fill="#00b8d9">A</text>
  </svg>`;
  return nativeImage.createFromDataURL(
    "data:image/svg+xml;base64," + Buffer.from(svg).toString("base64")
  );
}

function loadConsoleOrOffline() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  const url = getServerUrl();
  if (!url) {
    lastError = "";
    mainWindow.loadFile(path.join(__dirname, "offline.html"));
    return;
  }
  lastError = "";
  mainWindow.setTitle(`${APP_TITLE}  [${url}]`);
  mainWindow.loadURL(url).catch((err) => {
    lastError = err ? String(err.message || err) : "Sunucuya erişilemedi";
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.loadFile(path.join(__dirname, "offline.html"));
    }
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    title: APP_TITLE,
    width: 1400,
    height: 880,
    minWidth: 1080,
    minHeight: 700,
    backgroundColor: "#0a0b0d",
    autoHideMenuBar: true,
    icon: createTrayIcon(),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  Menu.setApplicationMenu(null);

  mainWindow.webContents.on("did-fail-load", (_ev, code, desc, validatedUrl) => {
    if (validatedUrl && validatedUrl.startsWith("file://")) return;
    if (code === -3) return; // aborted navigation
    lastError = `${desc} (${code})`;
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.loadFile(path.join(__dirname, "offline.html"));
    }
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    // Report CSV/PDF downloads open in external browser/download cleanly
    if (/^https?:\/\//i.test(url)) {
      shell.openExternal(url);
    }
    return { action: "deny" };
  });

  mainWindow.webContents.on("before-input-event", (event, input) => {
    if (input.control && input.shift && input.key.toLowerCase() === "u") {
      event.preventDefault();
      lastError = "";
      mainWindow.loadFile(path.join(__dirname, "offline.html"));
    } else if (input.key === "F5" || (input.control && input.key.toLowerCase() === "r")) {
      event.preventDefault();
      loadConsoleOrOffline();
    }
  });

  mainWindow.on("close", (ev) => {
    if (!isQuitting && tray) {
      ev.preventDefault();
      mainWindow.hide();
    }
  });

  loadConsoleOrOffline();
}

function setupTray() {
  tray = new Tray(createTrayIcon());
  tray.setToolTip(APP_TITLE);
  const contextMenu = Menu.buildFromTemplate([
    {
      label: "Paneli Aç",
      click: () => {
        if (mainWindow) {
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    { label: "Yenile", click: () => loadConsoleOrOffline() },
    {
      label: "Sunucu Adresini Değiştir",
      click: () => {
        if (mainWindow) {
          lastError = "";
          mainWindow.loadFile(path.join(__dirname, "offline.html"));
          mainWindow.show();
          mainWindow.focus();
        }
      },
    },
    { type: "separator" },
    {
      label: "Çıkış",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(contextMenu);
  tray.on("double-click", () => {
    if (mainWindow) {
      mainWindow.show();
      mainWindow.focus();
    }
  });
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.show();
      mainWindow.focus();
    }
  });

  app.whenReady().then(() => {
    ipcMain.handle("aksu:get-config", () => ({
      serverUrl: getServerUrl(),
      lastError,
    }));
    ipcMain.handle("aksu:save-server-url", (_ev, url) => {
      const saved = saveServerUrl(url);
      loadConsoleOrOffline();
      return { ok: true, serverUrl: saved };
    });
    ipcMain.handle("aksu:retry", () => {
      loadConsoleOrOffline();
      return { ok: true };
    });

    createWindow();
    setupTray();
  });
}
