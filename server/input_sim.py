import random
import sys
import time

import mss
import pyautogui
import pyperclip
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key

# Safety fail-safe disabled (we use custom ESC interrupt instead)
# PyAutoGUI's failsafe triggers when mouse moves to corner, which can interrupt legitimate automation
pyautogui.FAILSAFE = False

# Optimize PyAutoGUI speed
pyautogui.MINIMUM_DURATION = 0
pyautogui.MINIMUM_SLEEP = 0
pyautogui.PAUSE = 0


def _get_heuristic_scale():
    """
    Fallback method to estimate scale factor by comparing physical (mss) vs logical (pyautogui) resolution.
    """
    try:
        screen_width_logical = pyautogui.size().width
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            screen_width_physical = monitor["width"]

            raw_scale = screen_width_physical / screen_width_logical

            # Round to nearest integer if close (e.g. 1.999 -> 2.0)
            if abs(raw_scale - round(raw_scale)) < 0.1:
                return float(round(raw_scale))
            else:
                return raw_scale
    except Exception as e:
        print(f"Heuristic scale detection failed: {e}")
        return 1.0


def click_target(target, interrupt_flag=None):
    """
    Moves to target and clicks.
    target: {'x': int, 'y': int} (Physical coordinates from mss)
    Can be interrupted by setting interrupt_flag.
    """
    # Check for interrupt before starting
    if interrupt_flag and interrupt_flag.is_set():
        print("Click cancelled before starting")
        return

    # Adjust for Retina Display / High DPI
    # mss/screencapture captures physical pixels. pyautogui works in logical points.
    scale_factor = 1.0

    if sys.platform == "darwin":
        try:
            # METHOD 1: Native AppKit (Most Accurate for macOS)
            from AppKit import NSScreen

            scale_factor = NSScreen.mainScreen().backingScaleFactor()
        except Exception as e:
            print(f"Error with AppKit: {e}")
            # Fallback to heuristic
            scale_factor = _get_heuristic_scale()

    elif sys.platform == "win32":
        try:
            # METHOD 2: Windows Native API (ctypes)
            import ctypes

            # Set DPI Awareness to get actual physical pixels
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(
                    1
                )  # PROCESS_SYSTEM_DPI_AWARE
            except Exception:
                pass  # Might fail on older Windows, that's okay

            # Get scale factor
            # DEVICE_PRIMARY = 0
            scale_percent = ctypes.windll.shcore.GetScaleFactorForDevice(0)
            scale_factor = scale_percent / 100.0
        except Exception as e:
            print(f"Error with Windows API: {e}")
            scale_factor = _get_heuristic_scale()

    elif sys.platform.startswith("linux"):
        try:
            # METHOD 3: Linux X11 DPI
            import subprocess

            # Query X resources for DPI
            result = subprocess.run(["xrdb", "-query"], capture_output=True, text=True)
            dpi = 96.0  # Default
            for line in result.stdout.splitlines():
                if "Xft.dpi" in line:
                    dpi = float(line.split(":")[1].strip())
                    break

            scale_factor = dpi / 96.0
        except Exception as e:
            print(f"Error with Linux DPI: {e}")
            scale_factor = _get_heuristic_scale()

    else:
        # Fallback for unknown OS
        scale_factor = _get_heuristic_scale()

    dest_x = target["x"] / scale_factor
    dest_y = target["y"] / scale_factor

    # INSTANT CLICK APPROACH (Pixel-Perfect Accuracy)
    # Save current mouse position
    original_pos = pyautogui.position()

    # Check for interrupt before clicking
    if interrupt_flag and interrupt_flag.is_set():
        print("Click cancelled before teleport")
        return

    # Instant teleport to target (no Bezier curve)
    pyautogui.moveTo(dest_x, dest_y, duration=0)

    # Small delay for stability
    time.sleep(random.uniform(0.01, 0.02))

    # Final interrupt check
    if interrupt_flag and interrupt_flag.is_set():
        print("Click cancelled before click")
        # Restore position before returning
        pyautogui.moveTo(original_pos[0], original_pos[1], duration=0)
        return

    # Perform click
    pyautogui.mouseDown()
    time.sleep(random.uniform(0.02, 0.05))  # Human-like hold duration
    pyautogui.mouseUp()

    # Small delay before restoring position
    time.sleep(random.uniform(0.01, 0.02))

    # Restore original mouse position
    pyautogui.moveTo(original_pos[0], original_pos[1], duration=0)


def type_text_smart(text, interrupt_flag=None):
    """
    Types text using CLIPBOARD PASTE for perfect formatting preservation.

    This method preserves ALL formatting exactly:
    - Tabs, spaces, indentation
    - Line breaks
    - Special characters
    - Code structure

    Cross-platform compatible (Windows, macOS, Linux).
    Uses pynput for reliable Command key handling on macOS.
    Can be interrupted by setting interrupt_flag.

    TROUBLESHOOTING:
    - If paste fails, the site may be blocking paste events
    - Try clicking in the text field first to ensure focus
    - Check macOS accessibility permissions for the terminal
    """
    # Check for interrupt before starting
    if interrupt_flag and interrupt_flag.is_set():
        print("Typing cancelled before starting")
        return

    try:
        # Copy text to clipboard
        pyperclip.copy(text)

        # Verify clipboard content
        clipboard_verify = pyperclip.paste()
        if clipboard_verify != text:
            print(
                f"WARNING: Clipboard verification failed! Expected {len(text)} chars, got {len(clipboard_verify)}"
            )

        # Small delay to ensure clipboard is ready (cross-platform reliability)
        time.sleep(0.1)

        # Check for interrupt
        if interrupt_flag and interrupt_flag.is_set():
            print("Typing interrupted before paste")
            return

        # Paste using pynput (more reliable than pyautogui for Command key on macOS)
        kb = KeyboardController()

        if sys.platform == "darwin":
            # macOS: Cmd+V using pynput (Key.cmd works better than pyautogui)
            with kb.pressed(Key.cmd):
                kb.press("v")
                kb.release("v")
        else:
            # Windows/Linux: Ctrl+V using pynput
            with kb.pressed(Key.ctrl):
                kb.press("v")
                kb.release("v")

        # Longer delay after paste to allow browser to process
        time.sleep(0.2)

        print("[OK] Text paste command sent successfully")

    except Exception as e:
        print(f"Clipboard paste failed: {e}")
        print("Falling back to character-by-character typing...")

        # Fallback to old method if clipboard fails
        type_text_smart_fallback(text, interrupt_flag)


def type_text_keypress(text, interrupt_flag=None):
    """Types text by sending real keypresses (no clipboard paste).

    Use this for sites that block paste events.
    Line-aware to handle Monaco auto-indent: after Enter, selects and replaces
    editor-inserted indent with exact intended content.
    """
    if interrupt_flag and interrupt_flag.is_set():
        print("Typing cancelled before starting")
        return

    kb = KeyboardController()
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")

    time.sleep(0.05)

    for line_idx, line in enumerate(lines):
        if interrupt_flag and interrupt_flag.is_set():
            print(f"Typing interrupted at line {line_idx}/{len(lines)}")
            return

        if line_idx == 0:
            for ch_idx, ch in enumerate(line):
                if interrupt_flag and interrupt_flag.is_set():
                    print(f"Typing interrupted at line {line_idx}, char {ch_idx}")
                    return
                try:
                    if ch == "\t":
                        kb.press(Key.tab)
                        kb.release(Key.tab)
                        time.sleep(random.uniform(0.02, 0.05))
                    else:
                        kb.type(ch)
                        time.sleep(random.uniform(0.008, 0.02))
                except Exception as e:
                    print(f"Could not type char '{ch}': {e}")
                    time.sleep(random.uniform(0.01, 0.02))
        else:
            kb.press(Key.enter)
            kb.release(Key.enter)
            time.sleep(random.uniform(0.04, 0.08))

            if interrupt_flag and interrupt_flag.is_set():
                print(f"Typing interrupted after Enter at line {line_idx}")
                return

            if sys.platform == "darwin":
                with kb.pressed(Key.cmd):
                    kb.press(Key.left)
                    kb.release(Key.left)
            else:
                with kb.pressed(Key.shift):
                    kb.press(Key.home)
                    kb.release(Key.home)
            time.sleep(random.uniform(0.01, 0.02))

            if line.strip() == "":
                kb.type(" ")
                time.sleep(random.uniform(0.01, 0.02))
                kb.press(Key.backspace)
                kb.release(Key.backspace)
            else:
                for ch_idx, ch in enumerate(line):
                    if interrupt_flag and interrupt_flag.is_set():
                        print(f"Typing interrupted at line {line_idx}, char {ch_idx}")
                        return
                    try:
                        if ch == "\t":
                            kb.press(Key.tab)
                            kb.release(Key.tab)
                            time.sleep(random.uniform(0.02, 0.05))
                        else:
                            kb.type(ch)
                            time.sleep(random.uniform(0.008, 0.02))
                    except Exception as e:
                        print(f"Could not type char '{ch}': {e}")
                        time.sleep(random.uniform(0.01, 0.02))


def type_text_smart_fallback(text, interrupt_flag=None):
    """
    FALLBACK: Types text line-by-line with proper formatting support.
    Only used if clipboard paste fails.
    Line-aware to handle Monaco auto-indent: after Enter, selects and replaces
    editor-inserted indent with exact intended content.
    """
    kb = KeyboardController()
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")

    for line_idx, line in enumerate(lines):
        if interrupt_flag and interrupt_flag.is_set():
            print(f"Typing interrupted at line {line_idx}/{len(lines)}")
            return

        if line_idx == 0:
            leading_tabs = len(line) - len(line.lstrip("\t"))
            leading_spaces = len(line) - len(line.lstrip(" "))

            for _ in range(leading_tabs):
                pyautogui.press("tab")
                time.sleep(random.uniform(0.02, 0.04))

            if leading_spaces > 0:
                num_tabs = leading_spaces // 4
                remaining_spaces = leading_spaces % 4
                for _ in range(num_tabs):
                    pyautogui.press("tab")
                    time.sleep(random.uniform(0.02, 0.04))
                for _ in range(remaining_spaces):
                    pyautogui.press("space")
                    time.sleep(random.uniform(0.01, 0.02))

            content = line.lstrip(" \t")
            if content:
                try:
                    pyautogui.write(content, interval=0.02)
                except Exception as e:
                    print(f"Write failed for line, using char-by-char: {e}")
                    for char in content:
                        try:
                            if char in ["\t", "\n", "\r"]:
                                continue
                            pyautogui.write(char)
                            time.sleep(random.uniform(0.01, 0.03))
                        except Exception as char_error:
                            print(f"Could not type char '{char}': {char_error}")
                            pyautogui.press("space")
        else:
            pyautogui.press("enter")
            time.sleep(random.uniform(0.04, 0.08))

            if interrupt_flag and interrupt_flag.is_set():
                print(f"Typing interrupted after Enter at line {line_idx}")
                return

            if sys.platform == "darwin":
                with kb.pressed(Key.cmd):
                    kb.press(Key.left)
                    kb.release(Key.left)
            else:
                with kb.pressed(Key.shift):
                    kb.press(Key.home)
                    kb.release(Key.home)
            time.sleep(random.uniform(0.01, 0.02))

            if line.strip() == "":
                kb.type(" ")
                time.sleep(random.uniform(0.01, 0.02))
                kb.press(Key.backspace)
                kb.release(Key.backspace)
            else:
                leading_tabs = len(line) - len(line.lstrip("\t"))
                leading_spaces = len(line) - len(line.lstrip(" "))

                for _ in range(leading_tabs):
                    pyautogui.press("tab")
                    time.sleep(random.uniform(0.02, 0.04))

                if leading_spaces > 0:
                    num_tabs = leading_spaces // 4
                    remaining_spaces = leading_spaces % 4
                    for _ in range(num_tabs):
                        pyautogui.press("tab")
                        time.sleep(random.uniform(0.02, 0.04))
                    for _ in range(remaining_spaces):
                        pyautogui.press("space")
                        time.sleep(random.uniform(0.01, 0.02))

                content = line.lstrip(" \t")
                if content:
                    try:
                        pyautogui.write(content, interval=0.02)
                    except Exception as e:
                        print(f"Write failed for line, using char-by-char: {e}")
                        for char in content:
                            try:
                                if char in ["\t", "\n", "\r"]:
                                    continue
                                pyautogui.write(char)
                                time.sleep(random.uniform(0.01, 0.03))
                            except Exception as char_error:
                                print(f"Could not type char '{char}': {char_error}")
                                pyautogui.press("space")
