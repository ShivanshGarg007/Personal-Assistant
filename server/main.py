import datetime
import glob
import os
import threading
import time
from pathlib import Path

import corner_bouncer
import input_sim
import vision
import zmq
from dotenv import load_dotenv
import pyperclip

# Load environment variables
SERVER_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=SERVER_DIR / ".env")

# Global interrupt flag
interrupt_flag = threading.Event()

# Global manual screenshot storage - supports multiple screenshots
manual_screenshots = []

# === Backend and Session Support ===
# Sessions 1-8 map to OpenCode profiles and/or Gemini API keys.
BACKEND_OPENCODE = "opencode"
BACKEND_GEMINI = "gemini"

current_session = 1
current_backend = BACKEND_OPENCODE


def get_model_profiles():
    """Load all available model profiles from environment."""
    profiles = {}
    for i in range(1, 9):  # Sessions 1-8
        profile = os.getenv(f"LLM_PROFILE_{i}")
        if profile:
            profiles[i] = profile.strip()

    if 1 not in profiles:
        profiles[1] = "google/gemini-2.5-flash"

    return profiles


def get_current_model_profile():
    """Get the model profile for the current session."""
    profiles = get_model_profiles()
    return profiles.get(current_session)


def get_gemini_api_keys():
    """Load all available Gemini API keys from environment."""
    keys = {}
    for i in range(1, 9):
        key = os.getenv(f"GEMINI_API_KEY_{i}")
        if key:
            keys[i] = key.strip()

    if 1 not in keys:
        fallback = os.getenv("GEMINI_API_KEY")
        if fallback:
            keys[1] = fallback.strip()

    return keys


def get_current_gemini_key():
    """Get the Gemini API key for the current session."""
    keys = get_gemini_api_keys()
    return keys.get(current_session)


def get_available_sessions(backend):
    """Return configured session numbers for a backend."""
    if backend == BACKEND_GEMINI:
        return sorted(get_gemini_api_keys().keys())
    return sorted(get_model_profiles().keys())


def get_session_status_label():
    """Compact status label showing backend and session."""
    prefix = "G" if current_backend == BACKEND_GEMINI else "O"
    return f"{prefix}{current_session}"


def restore_session_status(delay=1):
    """Restore status indicator to active backend/session."""
    if delay > 0:
        time.sleep(delay)
    send_status(get_session_status_label())


def switch_session(session_num):
    """Switch to a different session (1-8)."""
    global current_session
    if session_num < 1 or session_num > 8:
        print(f"Invalid session number: {session_num}")
        return False

    available_sessions = get_available_sessions(current_backend)
    if session_num not in available_sessions:
        if current_backend == BACKEND_GEMINI:
            print(f"No Gemini API key configured for session {session_num}")
            send_status(f"No Key: S{session_num}")
        else:
            print(f"No model profile configured for session {session_num}")
            send_status(f"No Profile: S{session_num}")
        restore_session_status()
        return False

    current_session = session_num
    print(f"Switched to {current_backend} session {current_session}")
    send_status(get_session_status_label())
    return True


def toggle_backend():
    """Toggle active backend between OpenCode and Gemini."""
    global current_backend, current_session

    next_backend = (
        BACKEND_GEMINI if current_backend == BACKEND_OPENCODE else BACKEND_OPENCODE
    )
    available_sessions = get_available_sessions(next_backend)

    if not available_sessions:
        if next_backend == BACKEND_GEMINI:
            print("No Gemini key configured")
            send_status("No Gemini Key")
        else:
            print("No OpenCode profile configured")
            send_status("No OpenCode Profile")
        restore_session_status()
        return False

    current_backend = next_backend
    if current_session not in available_sessions:
        current_session = min(available_sessions)

    backend_label = "OpenCode" if current_backend == BACKEND_OPENCODE else "Gemini"
    print(f"Switched to {backend_label} session {current_session}")
    send_status(get_session_status_label())
    return True


def get_active_request_kwargs():
    """Return kwargs for vision calls based on active backend/session."""
    if current_backend == BACKEND_GEMINI:
        api_key = get_current_gemini_key()
        if not api_key:
            send_status(f"No Key: S{current_session}")
            restore_session_status()
            return None

        return {
            "backend_mode": BACKEND_GEMINI,
            "api_key": api_key,
        }

    model_profile = get_current_model_profile()
    if not model_profile:
        send_status(f"No Profile: S{current_session}")
        restore_session_status()
        return None

    return {
        "backend_mode": BACKEND_OPENCODE,
        "model_profile": model_profile,
    }


def clear_screenshots():
    """Clear all manual screenshots from memory and disk."""
    global manual_screenshots

    # Delete screenshot files
    for screenshot_path in manual_screenshots:
        try:
            if os.path.exists(screenshot_path):
                os.remove(screenshot_path)
                print(f"Deleted screenshot: {screenshot_path}")
        except Exception as e:
            print(f"Could not delete {screenshot_path}: {e}")

    # Clear the list (use .clear() to modify the global list in-place)
    manual_screenshots.clear()

    # Notify UI to clear screenshots only
    send_screenshot("")  # Send empty string to clear UI

    print("[OK] All screenshots cleared (memory + disk + UI)")


# IPC Setup
context = zmq.Context()
socket = context.socket(zmq.PUB)
socket.bind("tcp://127.0.0.1:5555")


def send_status(status):
    """Send status update to Electron overlay."""
    try:
        socket.send_string(f"status:{status}")
        print(f"Status sent: {status}")
    except Exception as e:
        print(f"Error sending status: {e}")


def send_screenshot(image_path):
    """Send screenshot path to Electron overlay for preview."""
    try:
        # Send path as-is (already absolute from caller)
        if image_path:
            socket.send_string(f"screenshot:{image_path}")
            print(f"Screenshot sent: {image_path}")
        else:
            socket.send_string(f"screenshot:")
            print("Screenshot cleared")
    except Exception as e:
        print(f"Error sending screenshot: {e}")


def send_mcq_answer(option):
    """Send MCQ answer option to Electron overlay for display."""
    try:
        socket.send_string(f"mcq_answer:{option}")
        print(f"MCQ answer sent: {option}")

        if option and str(option).strip():
            activated = corner_bouncer.activate_corner(option)
            if activated:
                print(f"Corner bouncer activated for option: {option}")
            else:
                corner_bouncer.deactivate()
                print(f"No A-D option found in answer: {option}")
        else:
            corner_bouncer.deactivate()
    except Exception as e:
        print(f"Error sending MCQ answer: {e}")


def send_coding_answer(code):
    """Send coding answer (Java source) to Electron overlay for display."""
    try:
        socket.send_string(f"coding_answer:{code}")
        if code:
            print(f"Coding answer sent ({len(code)} chars)")
        else:
            print("Coding answer cleared")
    except Exception as e:
        print(f"Error sending coding answer: {e}")


def send_subjective_answer(text):
    """Send subjective display answer (~300-word prose) to Electron overlay."""
    try:
        socket.send_string(f"subjective_answer:{text}")
        if text:
            print(f"Subjective answer sent ({len(text)} chars)")
        else:
            print("Subjective answer cleared")
    except Exception as e:
        print(f"Error sending subjective answer: {e}")


def on_manual_screenshot():
    """Handle Manual Screenshot (Cmd+H) - Supports multiple captures."""
    global manual_screenshots
    print("Manual Screenshot Triggered")
    send_status("Capturing...")

    try:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        screenshot_path = f"capture_{timestamp}.png"

        abs_screenshot_path = os.path.abspath(screenshot_path)

        result = vision.capture_screen_to_path(abs_screenshot_path)
        if result:
            manual_screenshots.append(abs_screenshot_path)
            send_screenshot(abs_screenshot_path)
            send_status(f"Screenshot {len(manual_screenshots)} Saved")
            print(
                f"Screenshot saved: {abs_screenshot_path} (Total: {len(manual_screenshots)})"
            )
            restore_session_status()
        else:
            send_status("Capture Failed")
            restore_session_status()
    except Exception as e:
        print(f"Screenshot error: {e}")
        import traceback

        traceback.print_exc()
        send_status("Error")
        restore_session_status()


def on_manual_mcq():
    """Handle Manual MCQ (Cmd+G) - Use all manual screenshots."""
    global manual_screenshots
    print("Manual MCQ Triggered")

    if not manual_screenshots:
        send_status("No Screenshot")
        restore_session_status()
        return

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Analyzing...")

    try:
        print(
            f"Analyzing {len(manual_screenshots)} screenshot(s) with session {current_session}:"
        )
        for idx, path in enumerate(manual_screenshots, 1):
            exists = os.path.exists(path)
            print(f"  [{idx}] {path} - Exists: {exists}")

        result = vision.analyze_mcq(manual_screenshots, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if result and "_error" in result:
            print(f"MCQ backend error: {result['_error']}")
            if current_backend == BACKEND_GEMINI:
                send_status("Gemini Error")
            else:
                send_status("Model Backend Down")
            restore_session_status()
            return

        if result and "option" in result:
            option = result["option"]
            print(f"MCQ Analysis successful: {option}")

            send_mcq_answer(option)
            send_status(get_session_status_label())

            time.sleep(0.5)
            clear_screenshots()
        else:
            print("MCQ Analysis returned no result")
            send_status("No MCQ Found")
            restore_session_status()

    except Exception as e:
        print(f"MCQ error: {e}")
        import traceback

        traceback.print_exc()
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_manual_subjective():
    """Handle Manual Subjective (Cmd+J) - Use all manual screenshots."""
    global manual_screenshots
    print("Manual Subjective Triggered")

    if not manual_screenshots:
        send_status("No Screenshot")
        restore_session_status()
        return

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Solving...")

    try:
        solution = vision.solve_subjective(manual_screenshots, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if solution:
            clear_screenshots()

            send_status("Typing Mode")
            input_sim.type_text_smart(solution, interrupt_flag)
            send_status("Done")
            restore_session_status()
        else:
            send_status("Failed to Solve")
            restore_session_status()

    except Exception as e:
        print(f"Subjective error: {e}")
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_coding():
    """Handle Coding Question (Alt+Shift+C) - solve as Java, display result in UI."""
    global manual_screenshots
    print("Coding Question Triggered")

    if not manual_screenshots:
        send_status("No Screenshot")
        restore_session_status()
        return

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Coding...")

    try:
        solution = vision.solve_coding(manual_screenshots, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if solution:
            send_coding_answer(solution)
            send_status("Done")
            time.sleep(0.3)
            clear_screenshots()
            restore_session_status()
        else:
            send_status("Failed to Solve")
            restore_session_status()

    except Exception as e:
        print(f"Coding error: {e}")
        import traceback

        traceback.print_exc()
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_subjective_display():
    """Handle Subjective Display (Alt+Shift+S) - solve and display ~300-word answer in UI."""
    global manual_screenshots
    print("Subjective Display Triggered")

    if not manual_screenshots:
        send_status("No Screenshot")
        restore_session_status()
        return

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Solving...")

    try:
        answer = vision.solve_subjective_display(manual_screenshots, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if answer:
            send_subjective_answer(answer)
            send_status("Done")
            time.sleep(0.3)
            clear_screenshots()
            restore_session_status()
        else:
            send_status("Failed to Solve")
            restore_session_status()

    except Exception as e:
        print(f"Subjective display error: {e}")
        import traceback

        traceback.print_exc()
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_subjective_keypress():
    """Handle Subjective Keypress (Cmd+K) - Use all manual screenshots.

    Use this when paste is blocked; types the solution character-by-character.
    """
    global manual_screenshots
    print("Subjective Keypress Triggered")

    if not manual_screenshots:
        send_status("No Screenshot")
        restore_session_status()
        return

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Solving...")

    try:
        solution = vision.solve_subjective(manual_screenshots, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if not solution:
            send_status("Failed to Solve")
            restore_session_status()
            return

        clear_screenshots()

        send_status("Typing Mode")
        input_sim.type_text_keypress(solution, interrupt_flag)
        send_status("Done")
        restore_session_status()

    except Exception as e:
        print(f"Subjective keypress error: {e}")
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_refresh():
    """Handle Refresh (Cmd+R) - Reset everything and interrupt operations."""
    global manual_screenshots
    print("[REFRESH] Interrupting all operations")

    interrupt_flag.set()

    send_status("Refreshing...")
    time.sleep(0.5)

    try:
        send_mcq_answer("")
        send_coding_answer("")
        send_subjective_answer("")

        clear_screenshots()

        for f in glob.glob("capture*.png"):
            try:
                if not os.path.exists(f):
                    continue
                os.remove(f)
                print(f"Deleted orphaned file: {f}")
            except Exception as e:
                print(f"Could not delete {f}: {e}")

        interrupt_flag.clear()

        send_status("Refreshed")
        restore_session_status()

    except Exception as e:
        print(f"Refresh error: {e}")
        send_status("Error")
        restore_session_status()


def on_mcq_text():
    """Handle MCQ from clipboard text (Ctrl+Shift+G)."""
    print("MCQ Text Triggered")

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Reading Clipboard...")

    try:
        clipboard_text = pyperclip.paste()

        if not clipboard_text or not clipboard_text.strip():
            send_status("Clipboard Empty")
            restore_session_status()
            return

        print(f"Clipboard text length: {len(clipboard_text)} chars")
        send_status("Analyzing Text...")

        result = vision.analyze_mcq_text(clipboard_text, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if result and "_error" in result:
            print(f"MCQ text backend error: {result['_error']}")
            if current_backend == BACKEND_GEMINI:
                send_status("Gemini Error")
            else:
                send_status("Model Backend Down")
            restore_session_status()
            return

        if result and "option" in result:
            option = result["option"]
            print(f"MCQ Text Analysis successful: {option}")

            send_mcq_answer(option)
            send_status(get_session_status_label())
        else:
            print("MCQ Text Analysis returned no result")
            send_status("No Answer Found")
            restore_session_status()

    except Exception as e:
        print(f"MCQ Text error: {e}")
        import traceback

        traceback.print_exc()
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def on_subjective_text():
    """Handle Subjective from clipboard text (Ctrl+Shift+J)."""
    print("Subjective Text Triggered")

    request_kwargs = get_active_request_kwargs()
    if not request_kwargs:
        return

    interrupt_flag.clear()
    send_status("Reading Clipboard...")

    try:
        clipboard_text = pyperclip.paste()

        if not clipboard_text or not clipboard_text.strip():
            send_status("Clipboard Empty")
            restore_session_status()
            return

        print(f"Clipboard text length: {len(clipboard_text)} chars")
        send_status("Solving Text...")

        solution = vision.solve_subjective_text(clipboard_text, **request_kwargs)

        if interrupt_flag.is_set():
            send_status("Interrupted")
            restore_session_status()
            return

        if solution:
            send_status("Typing Mode")
            input_sim.type_text_smart(solution, interrupt_flag)
            send_status("Done")
            restore_session_status()
        else:
            send_status("Failed to Solve")
            restore_session_status()

    except Exception as e:
        print(f"Subjective Text error: {e}")
        message = str(e).lower()
        if current_backend == BACKEND_OPENCODE and "opencode" in message:
            send_status("Model Backend Down")
        elif current_backend == BACKEND_GEMINI and "gemini" in message:
            send_status("Gemini Error")
        else:
            send_status("Error")
        restore_session_status()


def start_command_listener():
    """Listen for commands from Electron interface."""
    command_socket = context.socket(zmq.SUB)
    command_socket.connect("tcp://127.0.0.1:5556")
    command_socket.subscribe("")

    print("Command listener started on port 5556")

    while True:
        try:
            message = command_socket.recv_string()
            print(f"Received command: {message}")

            if message == "screenshot":
                threading.Thread(target=on_manual_screenshot, daemon=True).start()
            elif message == "mcq":
                threading.Thread(target=on_manual_mcq, daemon=True).start()
            elif message == "subjective":
                threading.Thread(target=on_manual_subjective, daemon=True).start()
            elif message == "subjective_keypress":
                threading.Thread(target=on_subjective_keypress, daemon=True).start()
            elif message == "coding":
                threading.Thread(target=on_coding, daemon=True).start()
            elif message == "subjective_display":
                threading.Thread(target=on_subjective_display, daemon=True).start()
            elif message == "mcq_text":
                threading.Thread(target=on_mcq_text, daemon=True).start()
            elif message == "subjective_text":
                threading.Thread(target=on_subjective_text, daemon=True).start()
            elif message == "refresh":
                threading.Thread(target=on_refresh, daemon=True).start()
            elif message == "toggle_backend":
                toggle_backend()
            elif message.startswith("session:"):
                try:
                    session_num = int(message.split(":")[1])
                    switch_session(session_num)
                except (ValueError, IndexError) as e:
                    print(f"Invalid session command: {message}, error: {e}")
        except Exception as e:
            print(f"Error in command listener: {e}")
            time.sleep(0.1)


if __name__ == "__main__":
    print("=== Server Started ===")

    time.sleep(2)

    profiles = get_model_profiles()
    gemini_keys = get_gemini_api_keys()

    if not profiles and not gemini_keys:
        send_status("Error: No Config")
        print("Error: No OpenCode profiles or Gemini API keys configured")
        while True:
            time.sleep(1)

    print(f"OpenCode sessions: {sorted(profiles.keys())}")
    print(f"Gemini sessions: {sorted(gemini_keys.keys())}")

    if profiles:
        current_backend = BACKEND_OPENCODE
        current_session = min(profiles.keys())
    else:
        current_backend = BACKEND_GEMINI
        current_session = min(gemini_keys.keys())

    print(f"Starting with backend={current_backend}, session={current_session}")
    send_status(get_session_status_label())

    try:
        start_command_listener()
    except Exception as e:
        print(f"Error starting command listener: {e}")
        send_status("Permission Error")
        while True:
            time.sleep(1)
