const {
  app,
  BrowserWindow,
  ipcMain,
  globalShortcut,
  screen,
} = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const zmq = require("zeromq");

let mainWindow;
let pythonProcess;
let sock;
let commandSock;
let contentProtectionInterval; // Interval for periodic content protection re-application

// Window position tracking
let currentX = 50;
let currentY = 50;
let screenWidth = 0;
let screenHeight = 0;
let windowWidth = 320;
let windowHeight = 280;
const step = 60; // Movement step size

function createWindow() {
  // Get screen dimensions
  const primaryDisplay = screen.getPrimaryDisplay();
  const workArea = primaryDisplay.workAreaSize;
  screenWidth = workArea.width;
  screenHeight = workArea.height;

  // Platform-specific window configuration
  const isWindows = process.platform === "win32";
  const isMac = process.platform === "darwin";

  const windowOptions = {
    width: windowWidth,
    height: windowHeight,
    x: currentX,
    y: currentY,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false,
    },
    focusable: true,
    hasShadow: false,
    skipTaskbar: true,
    show: false,
    backgroundColor: "#00000000", // Fully transparent background
    fullscreenable: false,
    paintWhenInitiallyHidden: true,
    enableLargerThanScreen: true,
    movable: true,
  };

  // Only use 'panel' type on macOS - on Windows it can interfere with content protection
  if (isMac) {
    windowOptions.type = "panel";
    windowOptions.titleBarStyle = "hidden";
  }

  mainWindow = new BrowserWindow(windowOptions);

  // === CROSS-PLATFORM STEALTH CONFIGURATION (FOFFU PATTERN) ===
  // Prevents window from appearing in screenshots, screen recordings, and screen shares

  // CRITICAL: Apply content protection IMMEDIATELY after window creation
  // This is the primary mechanism that prevents screen capture
  mainWindow.setContentProtection(true);

  // Set always on top with highest level
  mainWindow.setAlwaysOnTop(true, "screen-saver", 1);

  // Make visible on all workspaces
  mainWindow.setVisibleOnAllWorkspaces(true, {
    visibleOnFullScreen: true,
  });

  // Platform-specific stealth settings
  if (isMac) {
    // macOS: Maximum stealth configuration
    mainWindow.setHiddenInMissionControl(true);
    mainWindow.setWindowButtonVisibility(false);
    mainWindow.setBackgroundColor("#00000000");
    mainWindow.setSkipTaskbar(true);
    mainWindow.setHasShadow(false);
  } else if (isWindows) {
    // Windows: Additional settings for better stealth
    mainWindow.setSkipTaskbar(true);
    mainWindow.setHasShadow(false);
    mainWindow.setBackgroundColor("#00000000");

    // On Windows, re-apply content protection after a small delay
    // This helps ensure it takes effect properly
    setTimeout(() => {
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.setContentProtection(true);
      }
    }, 100);
  }

  // Prevent the window from being captured by screen recording
  mainWindow.webContents.setBackgroundThrottling(false);
  mainWindow.webContents.setFrameRate(60);

  mainWindow.loadFile("index.html");

  // Show window WITHOUT stealing focus - critical for stealth (FOFFU pattern)
  mainWindow.once("ready-to-show", () => {
    // CRITICAL: Re-apply content protection before showing
    // This ensures protection is active when window becomes visible
    mainWindow.setContentProtection(true);
    mainWindow.setAlwaysOnTop(true, "screen-saver", 1);
    mainWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });

    // On Windows, apply protection again after showing
    if (isWindows) {
      mainWindow.setContentProtection(true);
    }

    // Show without stealing focus - CRITICAL for stealth
    mainWindow.showInactive();

    // Final re-application of content protection after window is visible
    // This is a workaround for some Windows versions where protection
    // needs to be set after the window is actually shown
    setTimeout(() => {
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.setContentProtection(true);
        console.log("Content protection re-applied after show");
      }
    }, 50);
  });

  // Track window position
  mainWindow.on("move", () => {
    const bounds = mainWindow.getBounds();
    currentX = bounds.x;
    currentY = bounds.y;
  });

  // Track window size
  mainWindow.on("resize", () => {
    const bounds = mainWindow.getBounds();
    windowWidth = bounds.width;
    windowHeight = bounds.height;
  });

  // Re-apply content protection on focus (Windows workaround)
  mainWindow.on("focus", () => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.setContentProtection(true);
      console.log("Content protection re-applied on focus");
    }
  });

  // Re-apply content protection on show (Windows workaround)
  mainWindow.on("show", () => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.setContentProtection(true);
      console.log("Content protection re-applied on show");
    }
  });

  // Re-apply content protection when window is restored
  mainWindow.on("restore", () => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.setContentProtection(true);
      console.log("Content protection re-applied on restore");
    }
  });

  // Start with click-through enabled (since opacity starts at 0)
  mainWindow.setIgnoreMouseEvents(true, { forward: true });

  // Resize the overlay to fit dynamic content (e.g. a long Java solution).
  // Width is clamped to the screen, but height is NOT clamped: the window may
  // grow taller than the screen, and the user pans through it with
  // Alt+Shift+Up / Alt+Shift+Down. `enableLargerThanScreen: true` (set above)
  // is what makes the over-tall window legal.
  // Content protection is re-applied immediately after the resize so the
  // newly-shown area stays excluded from screen-share / screen-recorders.
  ipcMain.on("request-resize", (event, payload) => {
    if (!mainWindow || mainWindow.isDestroyed()) return;
    const minW = 320;
    const minH = 200;
    const desiredW = Math.max(minW, Math.ceil(payload?.width || minW));
    const desiredH = Math.max(minH, Math.ceil(payload?.height || minH));
    const maxW = Math.max(minW, screenWidth - 40);
    const newW = Math.min(desiredW, maxW);
    const newH = desiredH;
    mainWindow.setSize(newW, newH);
    windowWidth = newW;
    windowHeight = newH;
    // Re-apply content protection - critical on Windows where the
    // protection flag can be lost across size changes.
    mainWindow.setContentProtection(true);
    if (process.platform === "win32") {
      setTimeout(() => {
        if (mainWindow && !mainWindow.isDestroyed()) {
          mainWindow.setContentProtection(true);
        }
      }, 30);
    }
  });

  // Listen for click-through toggle from renderer
  ipcMain.on("set-click-through", (event, enabled) => {
    if (mainWindow) {
      if (enabled) {
        // Enable click-through: all mouse events pass through
        mainWindow.setIgnoreMouseEvents(true, { forward: true });
        console.log(`Click-through enabled`);
      } else {
        // Disable click-through: allow interaction but don't forward
        mainWindow.setIgnoreMouseEvents(false);
        console.log(`Click-through disabled`);
      }
    }
  });
}

async function runPythonBackend() {
  // Cross-platform Python path detection
  const isWindows = process.platform === "win32";
  const pythonExecutable = isWindows ? "python.exe" : "python";
  const venvPath = isWindows
    ? path.join(__dirname, "../server/.venv/Scripts", pythonExecutable)
    : path.join(__dirname, "../server/.venv/bin", pythonExecutable);

  const scriptPath = path.join(__dirname, "../server/main.py");

  console.log(`Starting Python server: ${venvPath} ${scriptPath}`);

  pythonProcess = spawn(venvPath, [scriptPath]);

  pythonProcess.stdout.on("data", (data) => {
    console.log(`Python: ${data}`);
  });

  pythonProcess.stderr.on("data", (data) => {
    console.error(`Python Error: ${data}`);
  });

  pythonProcess.on("close", (code) => {
    console.log(`Python process exited with code ${code}`);
  });

  // Setup ZeroMQ Subscriber for receiving status updates
  sock = new zmq.Subscriber();
  sock.connect("tcp://127.0.0.1:5555");
  sock.subscribe("status");
  sock.subscribe("screenshot");
  sock.subscribe("mcq_answer");
  sock.subscribe("coding_answer");
  sock.subscribe("subjective_answer");
  console.log("Connected to Python server via ZeroMQ (status)");

  // Setup ZeroMQ Publisher for sending commands
  commandSock = new zmq.Publisher();
  await commandSock.bind("tcp://127.0.0.1:5556");
  console.log("Command publisher bound to port 5556");

  for await (const frames of sock) {
    const message = frames[0].toString();
    console.log(`Received: ${message}`);
    if (mainWindow) {
      if (message.startsWith("status:")) {
        const status = message.replace("status:", "");
        mainWindow.webContents.send("update-status", status);

        // Hide loading on completion, error, or interrupt states
        if (
          status === "Ready" ||
          status === "Done" ||
          status === "Error" ||
          status === "Interrupted" ||
          status === "Refreshed" ||
          status.includes("Failed") ||
          status.includes("No ")
        ) {
          mainWindow.webContents.send("hide-loading");
        }
      } else if (message.startsWith("screenshot:")) {
        const screenshotPath = message.replace("screenshot:", "");
        mainWindow.webContents.send("update-screenshot", screenshotPath);
      } else if (message.startsWith("mcq_answer:")) {
        const answer = message.replace("mcq_answer:", "");
        mainWindow.webContents.send("update-mcq-answer", answer);
        // Hide loading when MCQ answer is received
        if (answer && answer.trim().length > 0) {
          mainWindow.webContents.send("hide-loading");
        }
      } else if (message.startsWith("coding_answer:")) {
        const code = message.slice("coding_answer:".length);
        mainWindow.webContents.send("update-coding-answer", code);
        if (code && code.trim().length > 0) {
          mainWindow.webContents.send("hide-loading");
        }
      } else if (message.startsWith("subjective_answer:")) {
        const answer = message.slice("subjective_answer:".length);
        mainWindow.webContents.send("update-subjective-answer", answer);
        if (answer && answer.trim().length > 0) {
          mainWindow.webContents.send("hide-loading");
        }
      }
    }
  }
}

// Window movement functions
function moveWindowLeft() {
  if (!mainWindow) return;
  currentX = Math.max(-(windowWidth / 2), currentX - step);
  mainWindow.setPosition(Math.round(currentX), Math.round(currentY));
  console.log(`Window moved left to: ${currentX}, ${currentY}`);
}

function moveWindowRight() {
  if (!mainWindow) return;
  currentX = Math.min(screenWidth - windowWidth / 2, currentX + step);
  mainWindow.setPosition(Math.round(currentX), Math.round(currentY));
  console.log(`Window moved right to: ${currentX}, ${currentY}`);
}

function moveWindowUp() {
  if (!mainWindow) return;
  const maxUpLimit = (-windowHeight * 2) / 3;
  const newY = currentY - step;
  if (newY >= maxUpLimit) {
    currentY = newY;
    mainWindow.setPosition(Math.round(currentX), Math.round(currentY));
    console.log(`Window moved up to: ${currentX}, ${currentY}`);
  }
}

function moveWindowDown() {
  if (!mainWindow) return;
  const maxDownLimit = screenHeight + (windowHeight * 2) / 3;
  const newY = currentY + step;
  if (newY <= maxDownLimit) {
    currentY = newY;
    mainWindow.setPosition(Math.round(currentX), Math.round(currentY));
    console.log(`Window moved down to: ${currentX}, ${currentY}`);
  }
}

function getAltShiftAccelerators(key) {
  if (process.platform === "win32") {
    return [`Alt+Shift+${key}`, `Control+Alt+Shift+${key}`];
  }

  return [`Alt+Shift+${key}`];
}

function registerAltShiftShortcut(key, handler) {
  for (const accelerator of getAltShiftAccelerators(key)) {
    const success = globalShortcut.register(accelerator, handler);
    if (!success) {
      console.warn(`Failed to register shortcut: ${accelerator}`);
    }
  }
}

// Register global shortcuts
function registerShortcuts() {
  // Screenshot hotkey (Alt+Shift+H)
  registerAltShiftShortcut("H", () => {
    console.log("Screenshot hotkey pressed");
    sendCommandToPython("screenshot");
  });

  // MCQ hotkey (Alt+Shift+G)
  registerAltShiftShortcut("G", () => {
    console.log("MCQ hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("show-loading");
    }
    sendCommandToPython("mcq");
  });

  // Subjective hotkey (Alt+Shift+J)
  registerAltShiftShortcut("J", () => {
    console.log("Subjective hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("show-loading");
    }
    sendCommandToPython("subjective");
  });

  // Subjective (keypress typing) hotkey (Alt+Shift+K)
  // Use this when paste is blocked; types character-by-character.
  registerAltShiftShortcut("K", () => {
    console.log("Subjective keypress hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("show-loading");
    }
    sendCommandToPython("subjective_keypress");
  });

  // Coding question hotkey (Alt+Shift+C) - Java solution displayed in overlay
  registerAltShiftShortcut("C", () => {
    console.log("Coding hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("show-loading");
    }
    sendCommandToPython("coding");
  });

  // Subjective display hotkey (Alt+Shift+S) - ~300-word answer shown in overlay
  registerAltShiftShortcut("S", () => {
    console.log("Subjective display hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("show-loading");
    }
    sendCommandToPython("subjective_display");
  });

  // Refresh hotkey (Alt+Shift+R)
  registerAltShiftShortcut("R", () => {
    console.log("Refresh hotkey pressed");
    sendCommandToPython("refresh");
  });

  // Backend toggle hotkey (Alt+Shift+P)
  registerAltShiftShortcut("P", () => {
    console.log("Backend toggle hotkey pressed");
    sendCommandToPython("toggle_backend");
  });

  // Increase opacity (Alt+Shift+])
  registerAltShiftShortcut("]", () => {
    console.log("Increase opacity hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("increase-opacity");
    }
  });

  // Decrease opacity (Alt+Shift+[)
  registerAltShiftShortcut("[", () => {
    console.log("Decrease opacity hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("decrease-opacity");
    }
  });

  // Toggle hide/unhide (Alt+Shift+B)
  registerAltShiftShortcut("B", () => {
    console.log("Toggle hide/unhide hotkey pressed");
    if (mainWindow) {
      mainWindow.webContents.send("toggle-hide");
    }
  });

  // Move window left (Alt+Shift+Left)
  registerAltShiftShortcut("Left", () => {
    console.log("Move window left hotkey pressed");
    moveWindowLeft();
  });

  // Move window right (Alt+Shift+Right)
  registerAltShiftShortcut("Right", () => {
    console.log("Move window right hotkey pressed");
    moveWindowRight();
  });

  // Move window up (Alt+Shift+Up)
  registerAltShiftShortcut("Up", () => {
    console.log("Move window up hotkey pressed");
    moveWindowUp();
  });

  // Move window down (Alt+Shift+Down)
  registerAltShiftShortcut("Down", () => {
    console.log("Move window down hotkey pressed");
    moveWindowDown();
  });

  // Session switching hotkeys (Alt+Shift+1...8)
  for (let i = 1; i <= 8; i++) {
    registerAltShiftShortcut(`${i}`, () => {
      console.log(`Session ${i} hotkey pressed`);
      sendCommandToPython(`session:${i}`);
    });
  }

  // NOTE: Alt+Shift+G and Alt+Shift+J above already cover image-based MCQ /
  // Subjective via captured screenshots. Clipboard-text variants were previously
  // re-registered here under the same accelerators, silently overriding the
  // image-mode handlers. Removed to restore image-mode behavior. If clipboard
  // text mode is wanted, bind it to different accelerators (e.g. Alt+Shift+;/').
}

// Send command to Python server
async function sendCommandToPython(command) {
  if (commandSock) {
    try {
      await commandSock.send(command);
      console.log(`Sent command to server: ${command}`);
    } catch (error) {
      console.error(`Error sending command: ${error}`);
    }
  }
}

app.whenReady().then(() => {
  createWindow();
  registerShortcuts();
  runPythonBackend().catch(console.error);

  // On Windows, periodically re-apply content protection as a safety net
  // Some screen capture software might try to bypass protection
  if (process.platform === "win32") {
    contentProtectionInterval = setInterval(() => {
      if (mainWindow && !mainWindow.isDestroyed()) {
        mainWindow.setContentProtection(true);
      }
    }, 1000); // Re-apply every second
  }

  app.on("activate", function () {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", function () {
  if (process.platform !== "darwin") app.quit();
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();

  // Clear content protection interval
  if (contentProtectionInterval) {
    clearInterval(contentProtectionInterval);
  }

  if (pythonProcess) {
    pythonProcess.kill();
  }
  if (sock) {
    sock.close();
  }
  if (commandSock) {
    commandSock.close();
  }
});
