"""Terminal + optional desktop notification (§7.3). Missing notify-send
must never break a challenge."""
from __future__ import annotations

import os
import shutil
import subprocess


def notify(title: str, body: str) -> None:
    print(f"\n[notify] {title}: {body}", flush=True)
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    exe = shutil.which("notify-send")
    if not exe:
        return
    try:
        subprocess.run([exe, title, body], timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass
