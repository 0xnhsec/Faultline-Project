"""Host-state guard (§14, §17): snapshot host networking before a session
and diff afterwards. Read-only; used to *prove* we never touched the host."""
from __future__ import annotations

import json
from pathlib import Path

from .runner import Runner


def snapshot(runner: Runner) -> dict[str, str]:
    return {
        "link": runner.run_host(["ip", "-br", "link"]).out.strip(),
        "addr": runner.run_host(["ip", "-br", "addr"]).out.strip(),
        "route": runner.run_host(["ip", "route"]).out.strip(),
    }


def save_snapshot(runner: Runner, path: Path) -> dict[str, str]:
    snap = snapshot(runner)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    return snap


def load_snapshot(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))


def diff(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Human-readable lines that changed; empty list == host untouched."""
    changed = []
    for key in ("link", "addr", "route"):
        b = set(before.get(key, "").splitlines())
        a = set(after.get(key, "").splitlines())
        for line in sorted(a - b):
            changed.append(f"+ {key}: {line}")
        for line in sorted(b - a):
            changed.append(f"- {key}: {line}")
    return changed


def verify_unchanged(runner: Runner, before_path: Path) -> list[str]:
    return diff(load_snapshot(before_path), snapshot(runner))
