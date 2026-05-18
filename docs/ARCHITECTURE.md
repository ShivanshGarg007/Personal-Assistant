# Architecture Documentation

## System Overview

The Stealth Automation Tool uses a **manual workflow** architecture with OpenCode model routing to enable intelligent question answering.

```
┌─────────────────────────────────────────────────────┐
│                  User Interface                      │
│              (Electron Overlay)                      │
└──────────────────┬──────────────────────────────────┘
                   │ ZeroMQ IPC
                   ↓
┌─────────────────────────────────────────────────────┐
│              Python Server (main.py)                 │
│                                                      │
│  Workflow:                                           │
│  1. User presses Alt+H → Capture screenshot(s)      │
│  2. User presses Alt+G → Analyze MCQ                │
│  3. User presses Alt+J → Solve subjective           │
│                                                      │
│  Features:                                           │
│  • Multi-screenshot support                          │
│  • Interrupt handling (Alt+R)                        │
│  • Global hotkey listening                           │
└──────────────────┬──────────────────────────────────┘
                   │
                   ↓
┌─────────────────────────────────────────────────────┐
│        OpenCode Server (Multi-Model Router)          │
│            (Vision Analysis)                         │
└─────────────────────────────────────────────────────┘
```

---

## Core Components

### 1. **Main Controller** (`main.py`)

**Purpose:** Orchestrates the manual workflow and handles user interactions.

**Key Features:**
- **Global hotkey listening** via `pynput`
- **Multi-screenshot support** - capture multiple screenshots before analysis
- **Interrupt handling** - Alt+R to stop and reset all operations
- **ZeroMQ IPC** - communicates with Electron UI

**Workflow:**
1. User captures screenshots (Alt+H) - supports multiple captures
2. User triggers analysis (Alt+G for MCQ, Alt+J for subjective)
3. Server processes all captured screenshots
4. Results are sent back to UI
5. User can interrupt anytime with Alt+R

---

### 2. **Vision Module** (`vision.py`)

**Purpose:** Screen capture and AI vision analysis.

**Key Functions:**
- `capture_screen()` - Single screenshot
- `analyze_mcq()` - MCQ detection with coordinates
- `solve_subjective()` - Subjective question solving
- `solve_coding()` - Coding question solver, always emits Java
- `solve_subjective_display()` - Subjective solver that returns a ~300-word prose answer for display
- `_optimize_image_for_model()` - Image resizing (60-70% token savings)

**Image Optimization:**
- Original: 2560x1440 → ~2500 tokens
- Optimized: 800x450 → ~800 tokens
- **Savings: 68%!**

---

### 3. **Input Simulator** (`input_sim.py`)

**Purpose:** Human-like input simulation for mouse and keyboard.

**Key Features:**
- **Bezier curve mouse movement** - natural, non-linear paths
- **Smart typing simulation** - variable speed with occasional errors
- **Interrupt support** - respects the global interrupt flag

**Functions:**
- `click_target()` - Moves mouse using Bezier curves and clicks
- `type_text_smart()` - Types text with human-like patterns

---

## Workflow Details

### MCQ Workflow:
```python
def on_manual_mcq():
    # User has already captured screenshots with Alt+H
    result = vision.analyze_mcq(manual_screenshots)
    if result:
        input_sim.click_target(result, interrupt_flag)
        clear_screenshots()  # Clean up after success
```

### Subjective Workflow:
```python
def on_manual_subjective():
    # User has already captured screenshots with Alt+H
    solution = vision.solve_subjective(manual_screenshots)
    if solution:
        input_sim.type_text_smart(solution, interrupt_flag)
        clear_screenshots()  # Clean up after success
```

### Coding Workflow (Java):
```python
def on_coding():
    # User has already captured screenshots with Alt+H
    solution = vision.solve_coding(manual_screenshots)  # always Java
    if solution:
        send_coding_answer(solution)   # display in overlay, no input simulation
        clear_screenshots()
```

### Subjective Display Workflow (~300 words):
```python
def on_subjective_display():
    # User has already captured screenshots with Alt+H
    answer = vision.solve_subjective_display(manual_screenshots)  # ~300-word prose
    if answer:
        send_subjective_answer(answer)  # display in overlay, no input simulation
        clear_screenshots()
```

---

## Token Optimization

**Image Resizing Strategy:**
```python
def _optimize_image_for_gemini(img, max_dimension=800):
    # Resize to max 800px while maintaining aspect ratio
    # Reduces tokens by 60-70%
```

**Coordinate Scaling:**
- Gemini analyzes resized image
- Coordinates scaled back to original size before clicking
- Maintains pixel-perfect accuracy

---

## Performance Metrics

### Token Usage
- **Single MCQ (unoptimized):** ~2500 tokens
- **Single MCQ (optimized):** ~800 tokens (68% savings)
- **Multi-screenshot analysis:** Supports multiple images for complex questions

### Latency
- **Image optimization:** <0.1s
- **Screenshot capture:** <0.5s
- **Gemini API call:** ~1-2s
- **Total workflow:** ~2-4s (user-controlled)

---

## Dependencies

### Python
- `requests` - OpenCode HTTP API communication
- `mss` - Screen capture
- `pyautogui` - Scrolling
- `pillow` - Image processing

### Node.js
- `electron` - Desktop app framework
- `zeromq` - IPC communication
