"""
OS detection — single source of truth.

Detected once at import time (the OS never changes while the process runs).
Every module that needs platform-specific behaviour imports from here instead
of calling platform.system() on its own.
"""
import os
import platform
import shutil
from pathlib import Path

# ── Platform identity ─────────────────────────────────────────────────────────
SYSTEM    = platform.system()      # "Windows" | "Linux" | "Darwin"
RELEASE   = platform.release()     # "10", "11", "22.04", "23.6.0" …
MACHINE   = platform.machine()     # "AMD64", "x86_64", "arm64" …
IS_WINDOWS = SYSTEM == "Windows"
IS_LINUX   = SYSTEM == "Linux"
IS_MAC     = SYSTEM == "Darwin"

# ── User & filesystem ─────────────────────────────────────────────────────────
HOME_DIR = Path.home()
HOME_STR = str(HOME_DIR)           # C:\Users\PRATIK  /  /home/pratik

try:
    USERNAME = os.getlogin()
except Exception:
    USERNAME = (
        os.environ.get("USERNAME")      # Windows
        or os.environ.get("USER")       # Linux / macOS
        or "user"
    )

# ── Shell executable & invocation ─────────────────────────────────────────────
if IS_WINDOWS:
    _ps      = shutil.which("pwsh") or shutil.which("powershell")
    SHELL_EXE  = _ps or "powershell.exe"
    SHELL_NAME = "PowerShell 7" if _ps and "pwsh" in _ps else "PowerShell 5"
    SHELL_ARGS = [SHELL_EXE, "-NoProfile", "-NonInteractive", "-Command"]
    PATH_SEP   = "\\"
    PRIMARY_DISK = "C:\\"
    NULL_DEVICE  = "NUL"

elif IS_MAC:
    SHELL_EXE  = shutil.which("zsh") or shutil.which("bash") or "bash"
    SHELL_NAME = "zsh" if "zsh" in SHELL_EXE else "bash"
    SHELL_ARGS = [SHELL_EXE, "-c"]
    PATH_SEP   = "/"
    PRIMARY_DISK = "/"
    NULL_DEVICE  = "/dev/null"

else:  # Linux
    SHELL_EXE  = shutil.which("bash") or "bash"
    SHELL_NAME = "bash"
    SHELL_ARGS = [SHELL_EXE, "-c"]
    PATH_SEP   = "/"
    PRIMARY_DISK = "/"
    NULL_DEVICE  = "/dev/null"


def summary() -> dict:
    """Return a dict with all detected values — useful for logging and /health."""
    return {
        "os":           SYSTEM,
        "release":      RELEASE,
        "machine":      MACHINE,
        "username":     USERNAME,
        "home":         HOME_STR,
        "shell":        SHELL_NAME,
        "shell_exe":    SHELL_EXE,
        "primary_disk": PRIMARY_DISK,
    }
