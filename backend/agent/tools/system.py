"""
System monitoring tools backed by psutil.

Cross-platform: works on Windows, Linux, and macOS.
Disk stats use the primary drive automatically (C:\\ on Windows, / on Linux).
"""
import logging
import time
from typing import Any

from langchain_core.tools import tool

from ..os_info import PRIMARY_DISK, SYSTEM

logger = logging.getLogger(__name__)

_PRIMARY_DISK = PRIMARY_DISK

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False
    logger.warning("psutil not installed — system monitoring disabled")


def _require_psutil():
    if not _PSUTIL_AVAILABLE:
        raise RuntimeError("psutil is not installed. Run: pip install psutil")


# ── Tool implementations ───────────────────────────────────────────────────────

@tool
def get_stats() -> dict[str, Any]:
    """
    Return a system resource snapshot: CPU %, RAM, disk usage, and uptime.
    On Windows the disk stats reflect the C:\\ drive; on Linux, the / mount.
    """
    _require_psutil()
    try:
        mem  = psutil.virtual_memory()
        disk = psutil.disk_usage(_PRIMARY_DISK)
        uptime = time.time() - psutil.boot_time()

        return {
            "cpu_percent":      psutil.cpu_percent(interval=0.5),
            "memory_used_gb":   round(mem.used  / 1e9, 2),
            "memory_total_gb":  round(mem.total / 1e9, 2),
            "memory_percent":   mem.percent,
            "disk_used_gb":     round(disk.used  / 1e9, 2),
            "disk_total_gb":    round(disk.total / 1e9, 2),
            "disk_percent":     disk.percent,
            "disk_path":        _PRIMARY_DISK,
            "uptime_seconds":   round(uptime),
            "platform":         SYSTEM,
        }
    except Exception as e:
        return {"error": str(e)}


@tool
def list_processes(sort_by: str = "cpu") -> list[dict[str, Any]]:
    """
    Return the top 10 processes sorted by CPU or memory usage.

    Args:
        sort_by: 'cpu' (default) or 'memory'.
    """
    _require_psutil()
    try:
        procs = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
            try:
                info = proc.info
                procs.append({
                    "pid":            info["pid"],
                    "name":           info["name"],
                    "cpu_percent":    round(info.get("cpu_percent") or 0.0, 2),
                    "memory_percent": round(info.get("memory_percent") or 0.0, 2),
                    "status":         info.get("status", "unknown"),
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        key = "cpu_percent" if sort_by == "cpu" else "memory_percent"
        procs.sort(key=lambda p: p[key], reverse=True)
        return procs[:10]
    except Exception as e:
        return [{"error": str(e)}]


@tool
async def kill_process(pid: int) -> bool:
    """
    Terminate a process by PID. Always asks for confirmation first.

    Args:
        pid: The process ID to terminate.
    """
    from ..context import request_confirmation

    _require_psutil()
    try:
        proc = psutil.Process(pid)
        name = proc.name()
    except psutil.NoSuchProcess:
        return False

    approved = await request_confirmation(
        f"⚠️ Kill process **{name}** (PID {pid})? This will terminate it immediately."
    )
    if not approved:
        return False

    try:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except psutil.TimeoutExpired:
            proc.kill()
        return True
    except Exception as e:
        logger.error(f"kill_process({pid}) failed: {e}")
        return False


@tool
def get_network_info() -> dict[str, Any]:
    """Return all network interfaces and their IP addresses."""
    _require_psutil()
    try:
        result: dict[str, list[str]] = {}
        for iface, addrs in psutil.net_if_addrs().items():
            ips = [a.address for a in addrs if a.family.name in ("AF_INET", "AF_INET6")]
            if ips:
                result[iface] = ips
        return result
    except Exception as e:
        return {"error": str(e)}
