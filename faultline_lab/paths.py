"""State-directory layout and path/name validation (§13.1, §13.2)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from .errors import SafetyError

# Names that end up as netns names / interface names / node labels.
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")
IFACE_RE = re.compile(r"^[a-zA-Z0-9_.@-]{1,15}$")
NODE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")


def state_dir() -> Path:
    override = os.environ.get("FAULTLINE_STATE")
    if override:
        return Path(override).expanduser().resolve()
    # Under sudo, HOME becomes /root: fall back to the invoking user's home
    # (SUDO_USER) so the privileged helper agrees with the unprivileged CLI.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        sudo_user = os.environ.get("SUDO_USER")
        if sudo_user and sudo_user != "root":
            try:
                import pwd
                home = Path(pwd.getpwnam(sudo_user).pw_dir)
                return (home / ".local" / "state" / "faultline").resolve()
            except (KeyError, ImportError):
                pass
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return (base / "faultline").resolve()


@dataclass(frozen=True)
class Paths:
    root: Path

    @classmethod
    def discover(cls) -> "Paths":
        return cls(state_dir())

    @property
    def rootfs(self) -> Path:
        return self.root / "rootfs"

    @property
    def sessions(self) -> Path:
        return self.root / "sessions"

    @property
    def session_file(self) -> Path:
        return self.root / "session.json"

    @property
    def history_file(self) -> Path:
        return self.root / "history.jsonl"

    def session_dir(self, session_id: str) -> Path:
        validate_session_id(session_id)
        return self.sessions / session_id

    def ensure(self) -> None:
        for p in (self.root, self.sessions):
            p.mkdir(parents=True, exist_ok=True)


def validate_name(value: str, what: str = "name") -> str:
    if not NAME_RE.match(value or ""):
        raise SafetyError(f"unsafe {what}: {value!r}")
    return value


def validate_iface(value: str) -> str:
    if not IFACE_RE.match(value or ""):
        raise SafetyError(f"unsafe interface name: {value!r}")
    return value


def validate_node(value: str) -> str:
    if not NODE_RE.match(value or ""):
        raise SafetyError(f"unsafe node name: {value!r}")
    return value


def validate_session_id(value: str) -> str:
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$", value or "") or ".." in value:
        raise SafetyError(f"unsafe session id: {value!r}")
    return value


def path_under(path: Path, parent: Path) -> Path:
    """Resolve `path` and require it to live strictly under `parent`."""
    resolved = Path(path).absolute()
    parent_r = Path(parent).resolve()
    # lexists-style check without requiring the leaf to exist.
    try:
        resolved.resolve(strict=False).relative_to(parent_r)
    except ValueError:
        raise SafetyError(f"path escapes Faultline state dir: {path}")
    if resolved.resolve(strict=False) == parent_r:
        raise SafetyError(f"path is the state dir itself, refusing: {path}")
    return resolved.resolve(strict=False)


def challenges_dirs() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("FAULTLINE_CHALLENGES")
    if env:
        dirs.append(Path(env).expanduser())
    repo = Path(__file__).resolve().parent.parent / "challenges"
    dirs.append(repo)
    dirs.append(Path.home() / ".local" / "share" / "faultline" / "challenges")
    dirs.append(Path("/usr/share/faultline/challenges"))
    # de-dup, keep order
    seen: list[Path] = []
    for d in dirs:
        if d not in seen:
            seen.append(d)
    return seen
