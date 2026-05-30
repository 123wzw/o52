const { app, BrowserWindow, ipcMain, clipboard, nativeImage, Tray, Menu } = require("electron");
const path = require("path");
const WebSocket = require("ws");

const USER_ID = process.env.CLIPSYNC_USER_ID || "default_user";
const DEVICE_ID = process.env.CLIPSYNC_DEVICE_ID || require("os").hostname();
const WS_URL = process.env.CLIPSYNC_WS_URL || "ws://localhost:8000/ws";
const SYNC_INTERVAL = process.env.CLIPSYNC_SYNC_INTERVAL || 1000;

const MAX_TEXT_LENGTH = 1024 * 1024;
const INVALID_TEXT_THRESHOLD = 0.3;

function sanitizeText(text) {
  if (!text) return "";

  let clean = text;
  let invalidCount = 0;
  const totalChars = text.length;

  clean = clean.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]/g, (match) => {
    invalidCount++;
    return "\uFFFD";
  });

  if (totalChars > 0 && invalidCount / totalChars > INVALID_TEXT_THRESHOLD) {
    console.warn("[ClipSync] Text contains too many invalid characters, skipping");
    return null;
  }

  if (clean.length > MAX_TEXT_LENGTH) {
    console.warn("[ClipSync] Text too long, truncating");
    clean = clean.substring(0, MAX_TEXT_LENGTH) + "\n... [truncated]";
  }

  return clean;
}

function safeJsonStringify(obj) {
  try {
    return JSON.stringify(obj);
  } catch (e) {
    console.error("[ClipSync] JSON stringify failed:", e.message);
    return null;
  }
}

let mainWindow = null;
let tray = null;
let ws = null;
let lastClipboardText = "";
let lastClipboardImageHash = "";
let isConnected = false;
let reconnectAttempts = 0;
const MAX_RECONNECT_DELAY = 30000;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 900,
    height: 700,
    minWidth: 600,
    minHeight: 400,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
    title: "ClipSync",
    show: false,
  });

  mainWindow.loadFile(path.join(__dirname, "..", "renderer", "index.html"));

  mainWindow.on("close", (e) => {
    if (!app.isQuitting) {
      e.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.webContents.on("did-finish-load", () => {
    sendStatusToRenderer();
  });
}

function createTray() {
  tray = new Tray(nativeImage.createEmpty());
  const contextMenu = Menu.buildFromTemplate([
    { label: "Show ClipSync", click: () => mainWindow.show() },
    { type: "separator" },
    {
      label: isConnected ? "Connected" : "Disconnected",
      enabled: false,
    },
    { type: "separator" },
    {
      label: "Quit",
      click: () => {
        app.isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setToolTip("ClipSync");
  tray.setContextMenu(contextMenu);
  tray.on("click", () => mainWindow.show());
}

function connectWebSocket() {
  const url = `${WS_URL}/${USER_ID}/${DEVICE_ID}`;

  if (ws) {
    try {
      ws.removeAllListeners();
      ws.terminate();
    } catch (e) {
      // ignore
    }
  }

  ws = new WebSocket(url);

  ws.on("open", () => {
    isConnected = true;
    reconnectAttempts = 0;
    sendStatusToRenderer();
    console.log("[ClipSync] Connected to", url);
  });

  ws.on("message", (data) => {
    try {
      const msg = JSON.parse(data.toString());

      if (msg.action === "clip_update" && msg.device_id !== DEVICE_ID) {
        handleRemoteClip(msg);
      } else if (msg.action === "sync_ack") {
        mainWindow?.webContents.send("sync-ack", msg);
      } else if (msg.action === "heartbeat_ack") {
        // ok
      } else if (msg.action === "error") {
        console.warn("[ClipSync] Server error:", msg.message);
      }
    } catch (e) {
      console.error("[ClipSync] Parse error:", e.message);
    }
  });

  ws.on("close", (code, reason) => {
    console.log(`[ClipSync] Connection closed: ${code} ${reason}`);
    isConnected = false;
    sendStatusToRenderer();
    scheduleReconnect();
  });

  ws.on("error", (err) => {
    console.error("[ClipSync] WS error:", err.message);
    isConnected = false;
    sendStatusToRenderer();
  });

  ws.on("unexpected-response", (req, res) => {
    console.error("[ClipSync] Unexpected response:", res.statusCode);
    isConnected = false;
    sendStatusToRenderer();
    scheduleReconnect();
  });
}

function scheduleReconnect() {
  const delay = Math.min(
    1000 * Math.pow(2, reconnectAttempts),
    MAX_RECONNECT_DELAY
  );
  reconnectAttempts++;
  console.log(`[ClipSync] Reconnecting in ${delay}ms (attempt ${reconnectAttempts})`);
  setTimeout(() => {
    if (!isConnected) connectWebSocket();
  }, delay);
}

function handleRemoteClip(msg) {
  if (msg.content_type === "text" && msg.content) {
    lastClipboardText = msg.content;
    clipboard.writeText(msg.content);
    mainWindow?.webContents.send("clip-received", msg);
  } else if (msg.content_type === "image" && msg.metadata?.image_data) {
    const image = nativeImage.createFromDataURL(msg.metadata.image_data);
    clipboard.writeImage(image);
    mainWindow?.webContents.send("clip-received", msg);
  } else if (msg.content_type === "file_path" && msg.content) {
    lastClipboardText = msg.content;
    clipboard.writeText(msg.content);
    mainWindow?.webContents.send("clip-received", msg);
  }
}

function syncClipboard() {
  if (!ws || ws.readyState !== WebSocket.OPEN) return;

  const availableFormats = clipboard.availableFormats();

  try {
    if (availableFormats.some((f) => f.startsWith("image/"))) {
      const image = clipboard.readImage();
      if (!image.isEmpty()) {
        const hash = image.toBitmap().length.toString();
        if (hash !== lastClipboardImageHash) {
          lastClipboardImageHash = hash;
          const msg = {
            action: "sync",
            user_id: USER_ID,
            device_id: DEVICE_ID,
            content_type: "image",
            content: `[Image ${image.getSize().width}x${image.getSize().height}]`,
            metadata: {
              image_data: image.toDataURL(),
              width: image.getSize().width,
              height: image.getSize().height,
            },
          };
          const jsonStr = safeJsonStringify(msg);
          if (jsonStr) {
            try {
              ws.send(jsonStr);
              mainWindow?.webContents.send("clip-sent", msg);
            } catch (sendErr) {
              console.error("[ClipSync] Failed to send image clip:", sendErr.message);
            }
          }
        }
      }
    } else {
      const rawText = clipboard.readText();
      if (rawText && rawText !== lastClipboardText) {
        const cleanText = sanitizeText(rawText);
        if (cleanText === null) {
          console.warn("[ClipSync] Skipping invalid clipboard content");
          lastClipboardText = rawText;
          return;
        }

        lastClipboardText = rawText;

        const isFilePath = /^(\/[^\x00]+|[A-Za-z]:\\[^\x00]+)$/.test(cleanText.trim());
        const msg = {
          action: "sync",
          user_id: USER_ID,
          device_id: DEVICE_ID,
          content_type: isFilePath ? "file_path" : "text",
          content: cleanText,
          metadata: {},
        };
        const jsonStr = safeJsonStringify(msg);
        if (jsonStr) {
          try {
            ws.send(jsonStr);
            mainWindow?.webContents.send("clip-sent", msg);
          } catch (sendErr) {
            console.error("[ClipSync] Failed to send text clip:", sendErr.message);
          }
        }
      }
    }
  } catch (e) {
    console.error("[ClipSync] Clipboard sync error:", e.message);
  }
}

function sendStatusToRenderer() {
  mainWindow?.webContents.send("connection-status", {
    connected: isConnected,
    userId: USER_ID,
    deviceId: DEVICE_ID,
    wsUrl: WS_URL,
  });
}

let syncTimer = null;

app.whenReady().then(() => {
  createWindow();
  createTray();
  connectWebSocket();

  syncTimer = setInterval(syncClipboard, SYNC_INTERVAL);

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
    else mainWindow.show();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});

app.on("before-quit", () => {
  if (syncTimer) clearInterval(syncTimer);
  if (ws) ws.close();
});

ipcMain.handle("get-status", () => ({
  connected: isConnected,
  userId: USER_ID,
  deviceId: DEVICE_ID,
}));

ipcMain.handle("reconnect", () => {
  if (ws) ws.close();
  reconnectAttempts = 0;
  connectWebSocket();
});

ipcMain.handle("search-clips", async (_, query) => {
  const apiUrl =
    process.env.CLIPSYNC_API_URL || "http://localhost:8000";
  try {
    const resp = await fetch(
      `${apiUrl}/api/clips/search?user_id=${USER_ID}&q=${encodeURIComponent(query)}`
    );
    return await resp.json();
  } catch (e) {
    return { error: e.message };
  }
});

ipcMain.handle("analyze-melt-curve", async (_, data) => {
  const apiUrl = process.env.CLIPSYNC_API_URL || "http://localhost:8000";
  try {
    const resp = await fetch(`${apiUrl}/api/melt/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    return await resp.json();
  } catch (e) {
    return { error: e.message };
  }
});

ipcMain.handle("generate-melt-demo", async (_, params) => {
  const apiUrl = process.env.CLIPSYNC_API_URL || "http://localhost:8000";
  try {
    const resp = await fetch(`${apiUrl}/api/melt/demo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params || {}),
    });
    return await resp.json();
  } catch (e) {
    return { error: e.message };
  }
});
