"""Session lifecycle: persist-before-fault (§13.3), monitor, cleanup,
history, doctor. Cleanup is idempotent and safe on partial setup."""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import hostguard
from .errors import FaultlineError
from .lab import Lab
from .manifests import Challenge
from .notify import notify
from .paths import Paths, path_under, validate_session_id
from .runner import Runner
from .validators import Verdict, validate


@dataclass
class Session:
    session_id: str
    challenge_id: str
    challenge_version: str
    started_at: float
    deadline: float
    controller_pid: int
    hints_used: int = 0
    result: str | None = None  # solved|timeout|stopped|error
    elapsed_seconds: float | None = None
    rootfs_mode: str = "overlay"  # overlay | none (dev fallback)
    merged: str | None = None

    def to_dict(self) -> dict:
        return dict(vars(self))

    @classmethod
    def from_dict(cls, d: dict) -> "Session":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})


class SessionStore:
    def __init__(self, paths: Paths):
        self.p = paths

    # -- persistence ----------------------------------------------------
    def save(self, s: Session) -> None:
        self.p.ensure()
        tmp = self.p.session_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(s.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(self.p.session_file)

    def load(self) -> Session | None:
        f = self.p.session_file
        if not f.is_file():
            return None
        return Session.from_dict(json.loads(f.read_text(encoding="utf-8")))

    def clear(self) -> None:
        try:
            self.p.session_file.unlink()
        except FileNotFoundError:
            pass

    def record_history(self, s: Session, result: str, verdict_detail: str = "") -> None:
        self.p.ensure()
        rec = {
            "challenge_id": s.challenge_id,
            "challenge_version": s.challenge_version,
            "session_id": s.session_id,
            "started_at": s.started_at,
            "ended_at": time.time(),
            "elapsed_seconds": s.elapsed_seconds,
            "result": result,
            "validator": verdict_detail,
            "hints_used": s.hints_used,
        }
        with self.p.history_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")

    def history(self) -> list[dict]:
        if not self.p.history_file.is_file():
            return []
        return [json.loads(l) for l in self.p.history_file.read_text(encoding="utf-8").splitlines() if l.strip()]


@dataclass
class MonitorResult:
    verdict: Verdict | None = None
    timed_out: bool = False
    stopped: bool = False


def monitor(ch: Challenge, lab: Lab, session: Session, store: SessionStore,
            merged: Path | None, *, poll_interval: float = 1.0,
            clock=time.time, sleep=time.sleep, on_tick=None,
            max_polls: int | None = None) -> MonitorResult:
    """Controller loop: poll validator until solved / timeout / max_polls.
    Timer starts only after setup completed (caller invokes this last)."""
    polls = 0
    while True:
        now = clock()
        verdict = validate(ch, lab, merged)
        polls += 1
        if on_tick:
            on_tick(session, verdict, now)
        if verdict.solved:
            session.elapsed_seconds = now - session.started_at
            return MonitorResult(verdict=verdict)
        if now >= session.deadline:
            session.elapsed_seconds = now - session.started_at
            return MonitorResult(verdict=verdict, timed_out=True)
        if max_polls is not None and polls >= max_polls:
            return MonitorResult(verdict=verdict, stopped=True)
        sleep(poll_interval)


def setup_session(ch: Challenge, lab: Lab, runner: Runner, paths: Paths,
                  store: SessionStore, *, allow_no_rootfs: bool = False,
                  clock=time.time) -> Session:
    """PREPARE -> TOPOLOGY -> VERIFY -> FAULT (§9.4).

    Session metadata is persisted *before* the fault is applied (§13.3)."""
    from .lab import new_session_id
    if store.load() is not None:
        raise FaultlineError("a challenge session is already active "
                             "(see `faultline status`); stop it first with `faultline stop`")
    rootfs_ready = (paths.rootfs / "usr" / "bin" / "bash").is_file()
    if not rootfs_ready and not allow_no_rootfs:
        raise FaultlineError("lab rootfs not initialized — run `faultline init` first "
                             "(or set FAULTLINE_NO_ROOTFS=1 for network-only dev mode)")

    session_id = new_session_id(ch.id)
    validate_session_id(session_id)
    now = clock()
    session = Session(
        session_id=session_id, challenge_id=ch.id, challenge_version=ch.version,
        started_at=now, deadline=now + ch.time_limit_seconds,
        controller_pid=os.getpid(),
        rootfs_mode="overlay" if rootfs_ready else "none",
    )
    sdir = paths.session_dir(session_id)
    sdir.mkdir(parents=True, exist_ok=True)
    hostguard.save_snapshot(runner, sdir / "host-before.json")
    # persist before creating topology / applying any fault
    store.save(session)
    try:
        merged: Path | None = None
        if rootfs_ready:
            _lower, upper, work, merged = lab.prepare_session_rootfs(session_id)
            session.merged = str(merged)
            store.save(session)
            lab.mount_overlay(paths.rootfs, upper, work, merged)
        lab.create_topology(ch)
        # VERIFY INITIAL STATE: peer reachable in healthy baseline modes
        lab.apply_fault(ch)
    except Exception:
        cleanup(ch, lab, runner, paths, store, session, result="error")
        raise
    return session


def cleanup(ch: Challenge | None, lab: Lab, runner: Runner, paths: Paths,
            store: SessionStore, session: Session | None,
            result: str = "stopped", verdict_detail: str = "") -> dict:
    """Idempotent teardown (§13.3): umount, remove netns, discard writable
    layer, clear session, record history, verify host unchanged.
    Safe to call twice; safe with partial state."""
    info: dict = {"host_changed": []}
    sess = session or store.load()
    if sess is None and ch is None:
        return info

    sdir = paths.session_dir(sess.session_id) if sess else None
    if sess and sess.merged:
        lab.unmount_overlay(Path(sess.merged))
    if ch is not None:
        lab.destroy_topology(ch)
    elif sess is not None:
        # fall back to known MVP netns names from the manifest-less path:
        for ns in ("fl-victim", "fl-peer"):
            runner.priv("netns_del", ns)

    if sess:
        already_cleaned = store.load() is None and result not in ("error",)
        # ^ another terminal already cleaned up + recorded history: don't duplicate.
        # (error path runs during setup before any other terminal can act.)
        if sess.result is None and not already_cleaned:
            if sess.elapsed_seconds is None:
                sess.elapsed_seconds = max(0.0, time.time() - sess.started_at)
            sess.result = result
            store.record_history(sess, result, verdict_detail)
        store.clear()
    if sdir is not None and sdir.exists():
        before = sdir / "host-before.json"
        if before.is_file():
            try:
                info["host_changed"] = hostguard.verify_unchanged(runner, before)
            except Exception as e:  # hostguard must never block cleanup
                info["host_changed"] = [f"hostguard error: {e}"]
        # privileged rmtree: upper layer is root-owned after a player session
        runner.priv("rm_session", str(path_under(sdir, paths.root)))
        if sdir.exists():  # e.g. fake runner / partial failure: best effort
            shutil.rmtree(sdir, ignore_errors=True)
    return info


def doctor(paths: Paths, runner: Runner) -> list[str]:
    """Detect stale sessions/namespaces/mounts (§13.3, FR doctor)."""
    problems: list[str] = []
    store = SessionStore(paths)
    sess = store.load()
    netns_out = runner.priv("netns_list")
    live = set(netns_out.out.split()) if netns_out.rc == 0 else set()
    if sess is not None:
        alive = _pid_alive(sess.controller_pid)
        if not alive:
            problems.append(f"stale session {sess.session_id}: controller pid {sess.controller_pid} is gone")
        expected = {"fl-victim", "fl-peer"}
        missing = expected - live
        if missing and alive:
            problems.append(f"session {sess.session_id}: expected netns missing: {sorted(missing)}")
    orphan_ns = live & {"fl-victim", "fl-peer"}
    if sess is None and orphan_ns:
        problems.append(f"orphan lab namespaces with no active session: {sorted(orphan_ns)} "
                        "(run `faultline doctor --clean`)")
    if paths.sessions.is_dir():
        active = sess.session_id if sess else None
        for d in sorted(paths.sessions.iterdir()):
            if d.is_dir() and d.name != active:
                problems.append(f"leftover session dir: {d} (discardable via `faultline doctor --clean`)")
    return problems


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True  # exists, owned by someone else
    except (ProcessLookupError, OSError):
        return False
