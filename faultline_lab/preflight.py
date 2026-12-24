"""Read-only host preflight (FR-002, P0). Must not change anything."""
from __future__ import annotations

import platform
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .runner import Runner

REQUIRED_TOOLS = ["ip", "ping", "unshare", "nsenter", "mount", "bash"]
INIT_TOOLS = ["pacstrap"]  # required only for `faultline init`
OPTIONAL_TOOLS = ["systemd-nspawn", "notify-send", "sudo"]


@dataclass
class Check:
    name: str
    ok: bool | None  # None = warning/unknown
    detail: str
    required: bool = True


def kernel_config_flag(flag: str) -> bool | None:
    """Best-effort: /proc/config.gz else /boot/config-<rel>."""
    candidates = []
    p = Path("/proc/config.gz")
    if p.exists():
        candidates.append(p)
    rel = platform.release()
    candidates.append(Path(f"/boot/config-{rel}"))
    for c in candidates:
        try:
            text = c.read_text(encoding="utf-8", errors="ignore") if c.suffix != ".gz" \
                else __import__("gzip").open(c, "rt", errors="ignore").read()
        except OSError:
            continue
        m = re.search(rf"^{flag}=(.+)$", text, re.M)
        if m:
            return m.group(1) in ("y", "m")
    return None


def run_preflight(runner: Runner, state_root: Path) -> list[Check]:
    checks: list[Check] = []
    checks.append(Check("kernel", True, platform.release()))
    checks.append(Check("python", True, platform.python_version()))

    for tool in REQUIRED_TOOLS:
        path = runner.which(tool)
        checks.append(Check(f"tool:{tool}", path is not None, path or "MISSING"))
    for tool in INIT_TOOLS:
        path = runner.which(tool)
        checks.append(Check(f"tool:{tool} (init only)", path is not None,
                            path or "MISSING — needed for `faultline init` (arch-install-scripts)",
                            required=False))
    for tool in OPTIONAL_TOOLS:
        path = runner.which(tool)
        checks.append(Check(f"tool:{tool} (optional)", bool(path), path or "absent", required=False))

    for flag, label in (("CONFIG_NET_NS", "network namespaces"),
                        ("CONFIG_VETH", "veth"),
                        ("CONFIG_OVERLAY_FS", "OverlayFS")):
        val = kernel_config_flag(flag)
        checks.append(Check(f"kernel:{label}", val if val is not None else None,
                            "y/m" if val else ("not in config" if val is False else "unknown"),
                            required=True))

    # disk space at state dir (create nothing)
    probe = state_root
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        stat = probe.stat()
        import os as _os
        usage = shutil.disk_usage(probe)
        free_gb = usage.free / 1e9
        checks.append(Check("disk:state-dir", free_gb >= 2.0,
                            f"{free_gb:.1f} GiB free at {probe} (rootfs init needs ~1-2 GiB)"))
    except OSError as e:
        checks.append(Check("disk:state-dir", None, f"cannot stat {probe}: {e}", required=False))

    rootfs_ready = (state_root / "rootfs" / "usr" / "bin" / "bash").exists()
    checks.append(Check("rootfs:baseline", rootfs_ready,
                        "initialized" if rootfs_ready else "not initialized — run `faultline init`",
                        required=False))
    return checks


def preflight_ok(checks: list[Check]) -> bool:
    return all(c.ok for c in checks if c.required and c.ok is not None) and \
        not any(c.required and c.ok is False for c in checks)
