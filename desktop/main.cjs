const { app, BrowserWindow, shell } = require("electron");
const path = require("node:path");

const APP_URL = process.env.ASTRA_WEB_URL;
const DEV_URL = process.env.ASTRA_DEV_URL;

function allowedAppUrl(raw) {
  if (!raw) return false;
  try {
    const url = new URL(raw);
    return url.protocol === "https:" && !url.username && !url.password;
  } catch {
    return false;
  }
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 980,
    minHeight: 680,
    show: false,
    backgroundColor: "#0b0d10",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false
    }
  });

  win.once("ready-to-show", () => win.show());
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) shell.openExternal(url);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (event, target) => {
    const isAllowed = allowedAppUrl(target) || (DEV_URL && target === DEV_URL);
    if (!isAllowed) event.preventDefault();
  });

  if (DEV_URL && app.isPackaged === false) {
    await win.loadURL(DEV_URL);
  } else if (allowedAppUrl(APP_URL)) {
    await win.loadURL(APP_URL);
  } else {
    await win.loadFile(path.join(__dirname, "setup-required.html"));
  }
}

app.whenReady().then(createWindow);
app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
