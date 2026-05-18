<h1 align="center">
  Stealth Automation Tool
</h1>

<p align="center">
  <strong>Cross-Platform • OS-Level Automation • Undetectable Overlay</strong>
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#setup">Setup</a> •
  <a href="#usage">Usage</a> •
  <a href="docs/ARCHITECTURE.md">Architecture</a>
</p>

<br>

## Overview
A powerful, "air-gapped" automation assistant that sits quietly on top of your screen. It uses **Computer Vision** and **OpenCode-routed models** (Gemini, OpenRouter, and more) to analyze content and **Human-like Input Simulation** to interact with applications, all while remaining completely invisible to browser-based detection scripts.

## Features
*   **Multi-Screenshot Capture:** Capture multiple screenshots for complex, long-form questions.
*   **AI-Powered Analysis:** Uses OpenCode model routing for MCQ detection and subjective solving.
*   **MCQ Answer Display:** Shows correct answer option (A, B, C, D) in a minimal UI instead of auto-clicking.
*   **Comprehension Support:** Detects and displays multiple answers for comprehension-based MCQs (e.g., "A, C, B, D").
*   **Token Optimized:** 60-70% reduction in API costs through smart image resizing.
*   **Passive Capture:** Reads OS video buffer directly (no DOM injection).
*   **Stealth Mode:** `setContentProtection` hides the overlay from screen recorders (OBS, Discord, etc.).
*   **Opacity Control:** Fully adjustable UI opacity (0-100%) with invisible default state.
*   **Click-Through Mode:** Toggle between interactive and pass-through modes.
*   **No Focus Stealing:** Uses `showInactive()` to never steal focus from active applications.
*   **Human-like Input:** Simulates natural typing patterns for subjective answers.
*   **Interrupt Control:** Alt+R to stop and reset all operations instantly.
*   **Window Movement:** Move overlay anywhere on screen with arrow keys.
*   **Cross-Platform:** Works seamlessly on macOS, Windows, and Linux.

## Tech Stack
*   **Interface:** Electron (Transparent Overlay)
*   **Server:** Python (Logic & AI)
*   **Communication:** ZeroMQ (Ultra-low latency IPC)
*   **AI:** OpenCode server + configurable providers/models (Google Gemini, OpenRouter, etc.)

## Setup

### Quick Start (Recommended)

#### macOS / Linux
```bash
# Clone the repository
git clone https://github.com/itisrohit/autoc.git
cd autoc

# One-command setup (using shell script)
./setup.sh




# Configure your model profiles and API key(s)
cd server
cp .env.example .env
# Edit .env and set LLM_PROFILE_1..8 plus provider keys.
# Optional: add GEMINI_API_KEY_1..8 for direct Gemini mode.

# Run the app
cd ../interface
npm run dev
```

#### Windows
```cmd
# Clone the repository
git clone https://github.com/itisrohit/autoc.git
cd autoc

# One-command setup
setup.bat

# Configure your model profiles and API key(s)
cd server
copy .env.example .env
# Edit .env and set LLM_PROFILE_1..8 plus provider keys.
# Optional: add GEMINI_API_KEY_1..8 for direct Gemini mode.

# Run the app
cd ..\interface
npm run dev
```

### Manual Setup
<details>
<summary>Click to expand manual installation steps</summary>

#### 1. Prerequisites
*   Python 3.10+
*   Node.js & npm
*   OpenCode CLI
*   At least one provider API key (Google Gemini/OpenRouter/etc.)

#### 2. Server Setup (Cross-Platform)
**macOS / Linux:**
```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Configure Environment
cp .env.example .env
# Edit .env and set LLM_PROFILE_1..8 plus provider keys.
# Optional: add GEMINI_API_KEY_1..8 for direct Gemini mode.
```

**Windows:**
```cmd
cd server
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt

# Configure Environment
copy .env.example .env
# Edit .env and set LLM_PROFILE_1..8 plus provider keys.
# Optional: add GEMINI_API_KEY_1..8 for direct Gemini mode.
```

#### 3. Interface Setup (All Platforms)
```bash
cd interface
npm install
```

#### 4. Run (All Platforms)
```bash
cd interface
npm run dev
```
</details>

## Usage

### Running the App

**macOS / Linux:**
```bash
# Using Make
make dev

# OR using npm directly
cd interface && npm run dev
```

**Windows:**
```cmd
cd interface
npm run dev
```

### Available Make Commands (macOS / Linux only)
```bash
make help           # Show all available commands
make install        # Complete setup (server + interface)
make dev            # Run the app in development mode
make clean          # Clean build artifacts
```

### Global Hotkeys

On Windows, the right Alt key (`AltGr`) is also supported for these shortcuts.

#### Core Functions
| Hotkey | Mode | Description |
| :--- | :--- | :--- |
| **`Alt+H`** | **Capture** | Take a screenshot. Press multiple times for multi-page questions! |
| **`Alt+G`** | **MCQ Mode** | Analyzes all captured screenshots and displays the correct answer option (e.g., A, B, C). |
| **`Alt+J`** | **Subjective** | Analyzes all captured screenshots and types out the solution. |
| **`Alt+K`** | **Subjective (No Paste)** | Analyzes captured screenshot(s) and types character-by-character (use when paste is blocked). |
| **`Alt+C`** | **Coding (Java)** | Analyzes captured screenshot(s) as a coding question and displays the complete Java solution inside the overlay. |
| **`Alt+S`** | **Subjective (Display)** | Analyzes captured screenshot(s) and displays a ~300-word prose answer inside the overlay (no typing). |
| **`Alt+R`** | **Refresh** | Interrupt all operations and clear all screenshots. |
| **`Alt+P`** | **Backend Toggle** | Toggle between OpenCode mode and direct Gemini mode. |

#### Session Switching
| Hotkey | Function | Description |
| :--- | :--- | :--- |
| **`Alt+1`** | **Session 1** | OpenCode mode: `LLM_PROFILE_1`. Gemini mode: `GEMINI_API_KEY_1`. |
| **`Alt+2`** | **Session 2** | OpenCode mode: `LLM_PROFILE_2`. Gemini mode: `GEMINI_API_KEY_2`. |
| **`Alt+3`** | **Session 3** | OpenCode mode: `LLM_PROFILE_3`. Gemini mode: `GEMINI_API_KEY_3`. |

#### UI Controls
| Hotkey | Function | Description |
| :--- | :--- | :--- |
| **`Alt+]`** | **Increase Opacity** | Make UI more visible (increases by 10%). |
| **`Alt+[`** | **Decrease Opacity** | Make UI less visible (decreases by 10%). |
| **`Alt+B`** | **Toggle Hide** | Toggle between invisible (opacity 0, click-through) and last visible state. |

#### Window Movement
| Hotkey | Function | Description |
| :--- | :--- | :--- |
| **`Alt+←`** | **Move Left** | Move overlay window left by 60px. |
| **`Alt+→`** | **Move Right** | Move overlay window right by 60px. |
| **`Alt+↑`** | **Move Up** | Move overlay window up by 60px. |
| **`Alt+↓`** | **Move Down** | Move overlay window down by 60px. |

### How It Works
1. **First Run - Adjust Visibility**:
   - The overlay starts completely invisible (opacity = 0)
   - Press **`Alt+]`** multiple times to increase opacity until you can see it
   - Use **`Alt+←/→/↑/↓`** to position the overlay where you want it
   - Press **`Alt+B`** to instantly hide (opacity 0, click-through enabled)

2. **Capture Screenshots** (Alt+H):
   - Press once for single-page questions
   - Press multiple times for comprehension passages or long questions
   - Screenshot thumbnails appear in the overlay
   - Each screenshot is stored until analysis

3. **Analyze MCQs** (Alt+G):
   - Analyzes all captured screenshots
   - Displays correct answer option in a small UI capsule
   - **Single MCQ:** Shows "A" or "B" or "C", etc.
   - **Comprehension (multiple MCQs):** Shows "A, C, B, D" (in order)
   - Screenshots automatically clear after analysis
   - Answer stays visible until you press Alt+R

4. **Type Solutions** (Alt+J):
   - Analyzes all captured screenshots
   - Generates and types out the complete solution
   - Uses natural typing patterns
   - Screenshots automatically clear after typing starts

5. **Quick Hide/Show** (Alt+B):
   - When visible: Press to instantly hide (opacity 0, clicks pass through)
   - When hidden: Press to restore last opacity level
   - Perfect for quickly showing/hiding during use

6. **Reset Everything** (Alt+R):
    - Stops any ongoing operation
    - Clears all captured screenshots
    - Clears MCQ answer display
    - Resets to ready state

7. **Backend + Session Support** (Alt+P, Alt+1/2/3):
    - Press **`Alt+P`** to toggle backend: OpenCode <-> Gemini.
    - Configure OpenCode sessions in `.env` with `LLM_PROFILE_1..8`.
    - Configure direct Gemini sessions with `GEMINI_API_KEY_1..8`.
    - Press **`Alt+1..8`** to switch sessions for whichever backend is active.
    - A brief indicator appears as `O1/O2/...` (OpenCode) or `G1/G2/...` (Gemini).

---
<p align="center">
  <i>Built for educational purposes only. Use responsibly.</i>
</p>
