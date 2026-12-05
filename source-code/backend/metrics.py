import os
import shutil
import subprocess
import time
from pathlib import Path
import psutil


def _service_state() -> dict:
    try:
        result = subprocess.run(["systemctl", "is-active", "ssh"], capture_output=True, text=True, timeout=2)
        return {"active": result.returncode == 0, "value": result.stdout.strip() or "unknown", "source": "systemctl"}
    except (FileNotFoundError, subprocess.SubprocessError):
        return {"active": False, "value": "unavailable", "source": "systemctl"}


def snapshot() -> dict:
    disk = shutil.disk_usage(Path.cwd())
    boot = psutil.boot_time()
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "memory_percent": psutil.virtual_memory().percent,
        "disk_percent": round(disk.used / disk.total * 100, 1),
        "uptime_seconds": max(0, int(time.time() - boot)),
        "hostname": os.uname().nodename,
        "ssh": _service_state(),
        "security_source": "live-host-checks",
    }

