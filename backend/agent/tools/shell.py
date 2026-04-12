"""
Shell tools — file I/O and subprocess execution.

Cross-platform:
  Windows — commands run through PowerShell (pwsh.exe or powershell.exe)
  Linux   — commands run through bash

Security:
  - Dangerous-pattern gate requires user confirmation before executing
    destructive Windows or Unix commands.
  - Timeout kills the subprocess if it runs too long.
  - Never uses shell=True with raw user input.
"""
import asyncio
import logging
import time
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from ..context import request_confirmation
from ..os_info import HOME_DIR, IS_WINDOWS, SHELL_ARGS

logger = logging.getLogger(__name__)

# ── Dangerous patterns — checked on both platforms ────────────────────────────
# Unix patterns kept because the agent may still suggest them and they should
# be caught even on Windows (WSL, Git Bash, etc.)
DANGEROUS_PATTERNS: list[str] = [
    # Windows-specific destructive commands
    "del ",
    "del/",          # del/f, del/s variants without space
    "rd /s",
    "rmdir /s",
    "format ",
    "diskpart",
    "reg delete",
    "bcdedit",
    "cipher /w",     # wipes free space
    "sfc /scannow",  # system file checker (needs admin)
    # Unix patterns (still relevant in Git Bash / WSL)
    "rm -r",
    "rm -f",
    "dd ",
    "mkfs",
    "sudo ",
    "chmod 777",
    "> /dev/",
    "shred",
    "wipefs",
    ":(){:|:&};:",   # fork bomb
]


async def _confirm_if_dangerous(command: str) -> bool:
    lower = command.lower()
    if not any(p in lower for p in DANGEROUS_PATTERNS):
        return True
    return await request_confirmation(
        f"⚠️ Potentially destructive command detected:\n```\n{command}\n```\n"
        "Do you want to proceed?"
    )


def _expand_path(command: str) -> str:
    """Replace ~ with the real home directory so PowerShell subprocesses find the file."""
    home = str(HOME_DIR)
    command = command.replace("~\\", home + "\\")
    command = command.replace("~/",  home + "/")
    if command == "~" or command.startswith("~ "):
        command = home + command[1:]
    return command


def _shell_args(command: str) -> list[str]:
    """Build the argv list using the shell detected at startup."""
    return SHELL_ARGS + [command]


# ── Tool implementations ───────────────────────────────────────────────────────

@tool
async def run_command(command: str, timeout: int = 30, cwd: str | None = None) -> dict[str, Any]:
    """
    Execute a shell command and return stdout, stderr, exit_code, and duration.
    On Windows commands run in PowerShell; on Linux they run in bash.
    The working directory defaults to the user's home directory, so you can
    run 'python script.py' directly without needing a full path.

    Args:
        command: The shell command to execute. Use plain filenames like
                 'python script.py' — no need for ~\\ prefix.
        timeout: Max seconds to wait before killing the process (default 30).
        cwd:     Working directory. Defaults to the user's home directory.
    """
    if not await _confirm_if_dangerous(command):
        return {"stdout": "", "stderr": "Command rejected by user.", "exit_code": -1, "duration": 0.0}

    # Expand ~ so 'python ~\script.py' becomes 'python C:\Users\name\script.py'
    command = _expand_path(command)

    # Resolve working directory
    work_dir = str(Path(cwd).expanduser().resolve()) if cwd else str(HOME_DIR)

    start = time.monotonic()
    args = _shell_args(command)

    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=work_dir,
        )
        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(), timeout=float(timeout)
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            return {"stdout": "", "stderr": f"Timed out after {timeout}s.", "exit_code": -1, "duration": timeout}

        return {
            "stdout": stdout_bytes.decode("utf-8", errors="replace"),
            "stderr": stderr_bytes.decode("utf-8", errors="replace"),
            "exit_code": proc.returncode,
            "duration": round(time.monotonic() - start, 3),
            "cwd": work_dir,
        }
    except Exception as e:
        logger.error(f"run_command error: {e}")
        return {"stdout": "", "stderr": str(e), "exit_code": -1, "duration": round(time.monotonic() - start, 3), "cwd": work_dir}


@tool
def read_file(path: str) -> str:
    """
    Read and return the text content of a file.

    Args:
        path: Absolute or relative path (supports ~ expansion on all platforms).
    """
    try:
        return Path(path).expanduser().read_text(encoding="utf-8", errors="replace")
    except Exception as e:
        return f"Error reading file: {e}"


@tool
async def write_file(path: str, content: str) -> bool:
    """
    Write text content to a file, creating parent directories as needed.
    Asks for confirmation before overwriting an existing file.

    Args:
        path: Destination file path.
        content: Text content to write.
    """
    p = Path(path).expanduser()
    if p.exists():
        if not await request_confirmation(f"⚠️ File `{path}` already exists. Overwrite it?"):
            return False
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return True
    except Exception as e:
        logger.error(f"write_file error: {e}")
        return False


@tool
def list_directory(path: str = "~") -> list[dict[str, Any]]:
    """
    List directory contents with name, size, type, and modification time.

    Args:
        path: Directory path to list (default: home directory).
    """
    try:
        p = Path(path).expanduser().resolve()
        entries = []
        for entry in sorted(p.iterdir(), key=lambda e: (e.is_file(), e.name.lower())):
            try:
                stat = entry.stat()
                entries.append({
                    "name": entry.name,
                    "path": str(entry),
                    "type": "file" if entry.is_file() else "directory",
                    "size": stat.st_size if entry.is_file() else None,
                    "modified": stat.st_mtime,
                })
            except PermissionError:
                entries.append({"name": entry.name, "path": str(entry), "type": "unknown", "error": "permission denied"})
        return entries
    except Exception as e:
        return [{"error": str(e)}]


@tool
def search_files(path: str, pattern: str) -> str:
    """
    Recursively find files matching a glob pattern under a directory.
    Returns a newline-separated list of matching paths, or a message if none found.

    Args:
        path: Root directory to search.
        pattern: Glob pattern (e.g. '*.py', '**/*.json', '*.log', 'Pratik*').
    """
    try:
        base = Path(path).expanduser().resolve()
        matches = [str(m) for m in sorted(base.rglob(pattern))[:200]]
        if not matches:
            return f"No files found matching '{pattern}' in {base}"
        return "\n".join(matches)
    except Exception as e:
        return f"Error: {e}"
