import os
import re
import threading
import time

import pyautogui


# Corner index mapping:
# 0 -> Top-Left (A)
# 1 -> Top-Right (B)
# 2 -> Bottom-Left (C)
# 3 -> Bottom-Right (D)
_OPTION_TO_INDEX = {
    "A": 0,
    "B": 1,
    "C": 2,
    "D": 3,
}

_active_corner_index = None
_active_until = 0.0
_lock = threading.Lock()
_loop_started = False

DEAD_ZONE = int(os.getenv("CORNER_BOUNCE_DEAD_ZONE", "50"))
PUSH_BACK = int(os.getenv("CORNER_BOUNCE_PUSH_BACK", "100"))
POLL_INTERVAL = float(os.getenv("CORNER_BOUNCE_POLL_INTERVAL", "0.01"))
DEFAULT_TIMEOUT_SEC = int(os.getenv("CORNER_BOUNCE_TIMEOUT", "30"))


def _extract_first_option(option_text):
    if not option_text:
        return None

    match = re.search(r"[A-D]", str(option_text).upper())
    if not match:
        return None
    return match.group(0)


def _get_push_target(corner_index):
    x, y = pyautogui.position()
    screen_w, screen_h = pyautogui.size()

    if corner_index == 0:
        if x < DEAD_ZONE and y < DEAD_ZONE:
            return (PUSH_BACK, PUSH_BACK)
    elif corner_index == 1:
        if x > (screen_w - DEAD_ZONE) and y < DEAD_ZONE:
            return (screen_w - PUSH_BACK, PUSH_BACK)
    elif corner_index == 2:
        if x < DEAD_ZONE and y > (screen_h - DEAD_ZONE):
            return (PUSH_BACK, screen_h - PUSH_BACK)
    elif corner_index == 3:
        if x > (screen_w - DEAD_ZONE) and y > (screen_h - DEAD_ZONE):
            return (screen_w - PUSH_BACK, screen_h - PUSH_BACK)

    return None


def _bouncer_loop():
    pyautogui.FAILSAFE = False

    global _active_corner_index, _active_until
    while True:
        try:
            now = time.time()
            with _lock:
                corner_index = _active_corner_index
                active_until = _active_until

                if corner_index is not None and now >= active_until:
                    _active_corner_index = None
                    corner_index = None

            if corner_index is not None:
                target = _get_push_target(corner_index)
                if target is not None:
                    tx, ty = target
                    screen_w, screen_h = pyautogui.size()
                    tx = min(max(tx, 1), max(screen_w - 1, 1))
                    ty = min(max(ty, 1), max(screen_h - 1, 1))
                    pyautogui.moveTo(tx, ty, duration=0)

            time.sleep(POLL_INTERVAL)
        except Exception:
            time.sleep(POLL_INTERVAL)


def start_bouncer():
    global _loop_started
    with _lock:
        if _loop_started:
            return
        _loop_started = True

    thread = threading.Thread(target=_bouncer_loop, daemon=True)
    thread.start()


def activate_corner_by_index(index, timeout_sec=DEFAULT_TIMEOUT_SEC):
    if index not in (0, 1, 2, 3):
        raise ValueError("index must be 0, 1, 2, or 3")

    start_bouncer()

    with _lock:
        global _active_corner_index, _active_until
        _active_corner_index = index
        _active_until = time.time() + max(float(timeout_sec), 0.0)


def activate_corner(option, timeout_sec=DEFAULT_TIMEOUT_SEC):
    key = _extract_first_option(option)
    if key is None:
        return False

    activate_corner_by_index(_OPTION_TO_INDEX[key], timeout_sec=timeout_sec)
    return True


def deactivate():
    with _lock:
        global _active_corner_index, _active_until
        _active_corner_index = None
        _active_until = 0.0
