# Workflows

This document details the operational flows for the core features of the Stealth Automation Tool.

## 1. MCQ Automation (Alt+G)

This workflow is designed to identify and select the correct answer for a multiple-choice question on the screen.

```mermaid
sequenceDiagram
    participant User
    participant Backend as Python Server
    participant Vision as Vision Module
    participant AI as OpenCode Model
    participant Input as Input Sim
    participant UI as Electron UI

    User->>Backend: Press Alt+G
    Backend->>UI: Status: "Scanning..."
    Backend->>Vision: Capture Screen
    Vision-->>Backend: Image Data
    
    Backend->>UI: Status: "Analyzing..."
    Backend->>Vision: Analyze MCQ (Image)
    Vision->>AI: Prompt + Image (Model Profile)
    AI-->>Vision: JSON {options:[...]}
    Vision-->>Backend: MCQ answer(s)

    alt Answer Found
        Backend->>UI: MCQ answer displayed
        Backend->>UI: Status: "Done"
    else No Target
        Backend->>UI: Status: "No MCQ Found"
    end
    
    Backend->>UI: Status: "Ready"
```

## 2. Subjective Question Automation (Alt+J)

This workflow reads a problem statement and types out the solution, simulating human typing patterns.

```mermaid
sequenceDiagram
    participant User
    participant Backend as Python Server
    participant Vision as Vision Module
    participant AI as OpenCode Model
    participant Input as Input Sim
    participant UI as Electron UI

    User->>Backend: Press Alt+J
    Backend->>UI: Status: "Reading..."
    Backend->>Vision: Capture Screen
    Vision-->>Backend: Image Data
    
    Backend->>UI: Status: "Solving..."
    Backend->>Vision: Solve Subjective (Image)
    Vision->>AI: Prompt + Image
    AI-->>Vision: Solution Text
    Vision-->>Backend: Text

    alt Solution Generated
        Backend->>UI: Status: "Typing Mode"
        loop Character by Character
            Backend->>Input: Type Char (Random Delay)
            opt Occasional Error
                Input->>Input: Backspace + Correction
            end
        end
        Backend->>UI: Status: "Done"
    else Failure
        Backend->>UI: Status: "Failed to Solve"
    end
    
    Backend->>UI: Status: "Ready"
```

## 3. Coding Question Automation (Alt+Shift+C)

This workflow reads a coding problem from the captured screenshot(s) and displays a complete Java solution directly in the overlay. Unlike the subjective workflow, the solution is **never typed** into the focused application — it is shown as selectable text inside the overlay panel.

```mermaid
sequenceDiagram
    participant User
    participant Backend as Python Server
    participant Vision as Vision Module
    participant AI as OpenCode Model
    participant UI as Electron UI

    User->>Backend: Press Alt+Shift+C
    Backend->>UI: Status: "Coding..."
    Backend->>Vision: solve_coding(manual_screenshots)
    Vision->>AI: Java-only prompt + Image(s)
    AI-->>Vision: Java source
    Vision-->>Backend: Solution Text

    alt Solution Generated
        Backend->>UI: coding_answer:<java>
        Backend->>UI: Status: "Done"
        Backend->>Backend: clear_screenshots()
    else Failure
        Backend->>UI: Status: "Failed to Solve"
    end

    Backend->>UI: Status: session label
```

## 4. Subjective Display Automation (Alt+Shift+S)

This workflow reads a subjective question from the captured screenshot(s) and displays an approximately 300-word prose answer in the overlay. The answer is shown, not typed, so the user can read it without any input simulation happening in the focused application.

```mermaid
sequenceDiagram
    participant User
    participant Backend as Python Server
    participant Vision as Vision Module
    participant AI as OpenCode Model
    participant UI as Electron UI

    User->>Backend: Press Alt+Shift+S
    Backend->>UI: Status: "Solving..."
    Backend->>Vision: solve_subjective_display(manual_screenshots)
    Vision->>AI: 300-word prose prompt + Image(s)
    AI-->>Vision: Prose answer
    Vision-->>Backend: Answer Text

    alt Answer Generated
        Backend->>UI: subjective_answer:<text>
        Backend->>UI: Status: "Done"
        Backend->>Backend: clear_screenshots()
    else Failure
        Backend->>UI: Status: "Failed to Solve"
    end

    Backend->>UI: Status: session label
```

## 5. Stealth Mechanisms & Design

To ensure the tool remains undetected and functional, we employ a "Passive Observer" strategy.

### A. Passive Screen Capture (The "Eye")
*   **Technology:** We use `mss`, a high-performance Python library that reads the operating system's video buffer directly.
*   **Stealth Factor:** This is **completely external** to the browser.
    *   **No DOM Injection:** We do not inject any JavaScript into the webpage.
    *   **No Browser Events:** Unlike browser extensions, this method **does not trigger** `onScreenshot`, `onBlur`, or `visibilityChange` events on the exam website.
    *   **Full Context:** It captures the entire visible screen, ensuring the AI sees the full problem statement and all options exactly as you see them.

### B. Global Hotkeys (The "Trigger")
The application uses `pynput` to listen for keystrokes at the OS kernel level. This allows you to trigger the tool while keeping the exam window focused.
*   **Alt+G (MCQ Mode):**
    *   **Purpose:** Optimized for structured data.
    *   **Logic:** Extracts one or multiple option letters from captured screenshot(s).
*   **Alt+J (Subjective Mode):**
    *   **Purpose:** Optimized for unstructured text/code.
    *   **Logic:** Reads the problem statement and simulates keyboard typing for the solution.

### C. Visual Stealth
*   **Transparency:** The UI is a minimal, semi-transparent pill that blends in.
*   **Content Protection:** `setContentProtection(true)` is enabled on the Electron window. On macOS and Windows, this tells the OS to **exclude** the overlay from screen recordings (e.g., OBS, Discord, Proctoring software), making it invisible to anyone watching your screen remotely.

### D. Input Simulation (The "Hand")
*   **Bezier Curves:** Mouse movements follow non-linear, human-like paths rather than robotic straight lines.
*   **Variable Typing:** Typing speed varies naturally, and occasional errors are simulated and corrected to mimic human behavior.
