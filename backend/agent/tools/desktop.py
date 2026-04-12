"""
Desktop GUI automation tools — cross-platform using PyAutoGUI.

PyAutoGUI works on:
  Windows — Win32 API (no extra config needed)
  Linux   — Xlib / X11 (requires python3-xlib or python-xlib)
  macOS   — Quartz / AppKit

Window management:
  Windows — pygetwindow (pip install pygetwindow)
  Linux   — falls back to subprocess xdotool

All tools fail gracefully if the required packages are not installed.
"""
import base64
import io
import logging
from typing import Any

from langchain_core.tools import tool

from ..os_info import IS_WINDOWS

logger = logging.getLogger(__name__)

# ── Optional dependency detection ─────────────────────────────────────────────

try:
    import pyautogui
    pyautogui.FAILSAFE = True   # move mouse to top-left corner to abort
    pyautogui.PAUSE = 0.05      # slight delay between actions for reliability
    _PYAUTOGUI = True
except ImportError:
    _PYAUTOGUI = False
    logger.warning("pyautogui not installed — desktop automation disabled. Run: pip install pyautogui")

try:
    import pygetwindow as gw
    _PYGETWINDOW = True
except ImportError:
    _PYGETWINDOW = False
    # Non-fatal on Linux where xdotool handles window management

try:
    from PIL import Image
    _PIL = True
except ImportError:
    _PIL = False


def _check_pyautogui() -> str | None:
    if not _PYAUTOGUI:
        return "pyautogui is not installed. Run: pip install pyautogui pillow"
    return None


# ── Tool implementations ───────────────────────────────────────────────────────

@tool
def get_active_window() -> dict[str, Any]:
    """
    Return the title, position, and size of the currently focused window.
    """
    if IS_WINDOWS:
        if not _PYGETWINDOW:
            return {"error": "pygetwindow not installed. Run: pip install pygetwindow"}
        try:
            win = gw.getActiveWindow()
            if win is None:
                return {"error": "No active window found"}
            return {
                "title": win.title,
                "left": win.left,
                "top": win.top,
                "width": win.width,
                "height": win.height,
            }
        except Exception as e:
            return {"error": str(e)}
    else:
        # Linux: use xdotool
        import asyncio, subprocess
        try:
            win_id = subprocess.check_output(["xdotool", "getactivewindow"], text=True).strip()
            title  = subprocess.check_output(["xdotool", "getwindowname", win_id], text=True).strip()
            return {"window_id": win_id, "title": title}
        except Exception as e:
            return {"error": str(e)}


@tool
def focus_window(title: str) -> bool:
    """
    Bring a window whose title contains `title` to the foreground.

    Args:
        title: Partial or full window title string (case-insensitive).
    """
    if IS_WINDOWS:
        if not _PYGETWINDOW:
            return False
        try:
            wins = gw.getWindowsWithTitle(title)
            if not wins:
                # Try case-insensitive partial match
                lower = title.lower()
                wins = [w for w in gw.getAllWindows() if lower in w.title.lower()]
            if wins:
                wins[0].activate()
                return True
            return False
        except Exception as e:
            logger.warning(f"focus_window: {e}")
            return False
    else:
        import subprocess
        try:
            subprocess.run(["xdotool", "search", "--name", title, "windowactivate", "--sync"], check=True)
            return True
        except Exception:
            return False


@tool
def type_keys(keys: str) -> bool:
    """
    Send a keyboard shortcut or key sequence to the active window.

    Windows/Mac format: 'ctrl+c', 'alt+f4', 'win+d', 'enter', 'ctrl+shift+esc'
    Linux/xdotool format also accepted: 'ctrl+c', 'Return', 'super'

    Args:
        keys: Key combination string (use '+' as separator for modifiers).
    """
    err = _check_pyautogui()
    if err:
        return False
    try:
        # Normalise: 'ctrl+shift+t' → ['ctrl', 'shift', 't']
        parts = [k.strip().lower() for k in keys.replace("+", " ").split()]
        # Map Linux xdotool names → pyautogui names
        key_map = {"return": "enter", "super": "win", "escape": "esc", "delete": "del"}
        parts = [key_map.get(p, p) for p in parts]

        if len(parts) == 1:
            pyautogui.press(parts[0])
        else:
            pyautogui.hotkey(*parts)
        return True
    except Exception as e:
        logger.warning(f"type_keys error: {e}")
        return False


@tool
def move_mouse(x: int, y: int) -> bool:
    """
    Move the mouse cursor to absolute screen coordinates.

    Args:
        x: Horizontal pixel position.
        y: Vertical pixel position.
    """
    err = _check_pyautogui()
    if err:
        return False
    try:
        pyautogui.moveTo(x, y, duration=0.15)
        return True
    except Exception as e:
        logger.warning(f"move_mouse error: {e}")
        return False


@tool
def click_mouse(button: str = "left") -> bool:
    """
    Click the mouse at its current position.

    Args:
        button: 'left' (default), 'middle', or 'right'.
    """
    err = _check_pyautogui()
    if err:
        return False
    btn = button.lower()
    if btn not in ("left", "middle", "right"):
        btn = "left"
    try:
        pyautogui.click(button=btn)
        return True
    except Exception as e:
        logger.warning(f"click_mouse error: {e}")
        return False


@tool
def desktop_screenshot() -> str:
    """
    Capture a full-screen screenshot.
    Returns a base64-encoded PNG string (or an error message string).
    """
    err = _check_pyautogui()
    if err:
        return f"Error: {err}"
    if not _PIL:
        return "Error: Pillow not installed. Run: pip install pillow"
    try:
        img = pyautogui.screenshot()  # returns PIL.Image.Image
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception as e:
        return f"Error taking screenshot: {e}"
