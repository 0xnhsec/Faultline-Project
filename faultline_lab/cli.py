"""faultline CLI (§12). Terminal 1 = Controller, Terminal 2 = Player.

`_priv` is the hidden privileged-helper entrypoint (§13.2) — see priv.py.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import hostguard
from .errors import FaultlineError
from .lab import Lab
from .manifests import get_challenge, load_challenges
from .notify import notify
from .paths import Paths, path_under
from .preflight import preflight_ok, run_preflight
from .priv import priv_main
from .runner import FakeRunner, make_runner
from .session import SessionStore, cleanup, doctor as doctor_fn, monitor, setup_session
from .validators import validate

ROOTFS_PACKAGES = ["base", "iproute2", "iputils", "procps-ng", "less", "nano"]


def _env() -> tuple[Paths, Lab, SessionStore]:
    paths = Paths.discover()
    runner = make_runner()
    return paths, Lab(runner, paths), SessionStore(paths)


def _fmt_remaining(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 60:02d}:{s % 60:02d}"


def cmd_preflight(args) -> int:
    paths, lab, _ = _env()
    checks = run_preflight(make_runner(), paths.root)
    for c in checks:
        mark = "OK " if c.ok else ("WARN" if c.ok is None else "FAIL")
        req = "" if c.required else " (optional)"
        print(f"[{mark}] {c.name}{req}: {c.detail}")
    ok = preflight_ok(checks)
    print("\npreflight:", "PASS" if ok else "FAIL (required check missing — see above)")
    return 0 if ok else 1


def cmd_init(args) -> int:
    paths, runner_lab, _ = _env()
    runner = make_runner()
    bash = paths.rootfs / "usr" / "bin" / "bash"
    if bash.is_file():
        print(f"rootfs already initialized: {paths.rootfs}")
        return 0
    if isinstance(runner, FakeRunner):
        bash.parent.mkdir(parents=True, exist_ok=True)
        bash.touch()
        print(f"[fake-runner] created stub rootfs at {paths.rootfs}")
        return 0
    pacstrap = shutil.which("pacstrap")
    if not pacstrap:
        print("error: `pacstrap` not found. Install arch-install-scripts: "
              "sudo pacman -S arch-install-scripts", file=sys.stderr)
        return 1
    paths.rootfs.mkdir(parents=True, exist_ok=True)
    cmd = [pacstrap, "-c", "-G", str(paths.rootfs), *ROOTFS_PACKAGES]
    if os.geteuid() != 0:
        sudo = shutil.which("sudo")
        if not sudo:
            print("error: root/sudo required for init", file=sys.stderr)
            return 1
        cmd = [sudo, "--", *cmd]
    print("bootstrapping Arch rootfs (may need network on first run):", " ".join(cmd))
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        return rc
    # rootfs is root-owned after pacstrap: write hostname via sudo tee.
    hostname = paths.rootfs / "etc" / "hostname"
    if os.geteuid() == 0:
        hostname.write_text("faultline-lab\n", encoding="utf-8")
    else:
        tee = subprocess.run([sudo, "--", "tee", str(hostname)],
                             input="faultline-lab\n", text=True,
                             stdout=subprocess.DEVNULL)
        if tee.returncode != 0:
            print("warning: could not write etc/hostname (cosmetic, continuing)", file=sys.stderr)
    print(f"rootfs ready: {paths.rootfs}")
    return 0


def cmd_list(args) -> int:
    challenges = load_challenges()
    if not challenges:
        print("no challenges found (check FAULTLINE_CHALLENGES / ./challenges)")
        return 0
    for cid in sorted(challenges):
        c = challenges[cid]
        print(f"{c.id:<8} {c.title}  [{c.campaign}, {c.difficulty}, {c.time_limit_seconds}s]")
    return 0


def cmd_show(args) -> int:
    c = get_challenge(args.challenge_id)
    print(f"{c.id} — {c.title}")
    print(f"Campaign: {c.campaign} | Difficulty: {c.difficulty} | Type: {c.scenario_type} | Time: {c.time_limit_seconds}s")
    print(f"\n{c.description}\n")
    print("Learning objectives:")
    for o in c.learning_objectives:
        print(f"  - {o}")
    print(f"\nObjective: {c.objective}")
    for h in c.hints:
        pass  # hints are revealed via `faultline hint` during a session
    if c.validator["type"] == "discovery_answer":
        print(f"\nAnswer mechanism: from the player shell, write your findings to "
              f"/{c.validator['answer_file'].lstrip('/')} "
              f"(interface, victim IPv4, peer IPv4), e.g.:\n"
              f"  echo \"eth0 198.51.100.10 198.51.100.20\" > /{c.validator['answer_file'].lstrip('/')}")
    print("\nTopology:")
    print(topology_text(c))
    return 0


def topology_text(c) -> str:
    v, p = c.victim, c.peer
    va = v.address or "(no address)"
    pa = p.address or "(no address)"
    return (f"  {v.name} ({v.role})            {p.name} ({p.role})\n"
            f"  {va:<24} {pa}\n"
            f"     {v.iface}  <====================>  {p.iface}\n"
            f"                veth pair — ISOLATED LAB ONLY")


def cmd_start(args) -> int:
    paths, lab, store = _env()
    runner = make_runner()
    c = get_challenge(args.challenge_id)
    allow_no = os.environ.get("FAULTLINE_NO_ROOTFS") == "1"
    session = setup_session(c, lab, runner, paths, store, allow_no_rootfs=allow_no)
    merged = Path(session.merged) if session.merged else None

    print("=" * 64)
    print(f"FAULTLINE — {c.id}: {c.title.upper()}")
    for n in c.nodes:
        print(f"{n.role.capitalize():<7} {n.name}  (netns {n.netns}, iface {n.iface}, addr {n.address or '—'})")
    print(f"Time:   {_fmt_remaining(c.time_limit_seconds)}   Status: RUNNING")
    print(f"\nObjective: {c.objective}")
    print(f"Topology:\n{topology_text(c)}")
    print(f"\nPlayer shell: run `faultline enter {c.victim.name}` in Terminal 2.")
    print("Controller is monitoring; solved/timeout auto-cleans up. Ctrl-C stops.")
    print("=" * 64, flush=True)

    def on_tick(sess, verdict, now):
        print(f"\r[{c.id}] {_fmt_remaining(sess.deadline - now)} remaining — {verdict.detail[:70]}",
              end="", flush=True)

    def _on_term(signum, frame):  # SIGTERM -> same graceful path as Ctrl-C
        raise KeyboardInterrupt
    try:
        signal.signal(signal.SIGTERM, _on_term)
    except (ValueError, OSError):
        pass
    result, detail = "error", ""
    try:
        m = monitor(c, lab, session, store, merged,
                    poll_interval=args.poll_interval, on_tick=on_tick)
        if m.verdict and m.verdict.solved:
            result, detail = "solved", m.verdict.detail
        elif m.timed_out:
            result, detail = "timeout", "time limit reached"
        else:
            result, detail = "stopped", "monitor stopped"
    except KeyboardInterrupt:
        result, detail = "stopped", "interrupted by controller (Ctrl-C)"
    except Exception as e:
        result, detail = "error", f"controller error: {e}"
    finally:
        print()
        elapsed = session.elapsed_seconds or 0.0
        info = cleanup(c, lab, runner, paths, store, session, result=result, verdict_detail=detail)
        msg = f"{c.id} {result.upper()} in {_fmt_remaining(elapsed)} — {detail}"
        print(msg)
        notify(f"Faultline {c.id}", msg)
        if info.get("host_changed"):
            print("WARNING: host network state changed during session:")
            for line in info["host_changed"]:
                print(f"  {line}")
        else:
            print("Host network state verified unchanged.")
    return 0 if result == "solved" else 1


def _active_or_error(store: SessionStore):
    s = store.load()
    if s is None:
        raise FaultlineError("no active challenge session (run `faultline start <ID>` in Terminal 1)")
    return s


def cmd_status(args) -> int:
    _, _, store = _env()
    s = store.load()
    if s is None:
        print("no active session")
        return 0
    now = time.time()
    print(f"{s.challenge_id}  session {s.session_id}")
    print(f"status: RUNNING  remaining {_fmt_remaining(s.deadline - now)}  "
          f"elapsed {_fmt_remaining(now - s.started_at)}  hints_used={s.hints_used}")
    return 0


def cmd_enter(args) -> int:
    paths, lab, store = _env()
    s = _active_or_error(store)
    c = get_challenge(s.challenge_id)
    node = c.node(args.node)
    merged = Path(s.merged) if s.merged else None
    if s.rootfs_mode == "none":
        print("warning: FAULTLINE_NO_ROOTFS dev mode — player shell shares host rootfs "
              "but network namespace is isolated.", file=sys.stderr)
    print(f"entering {node.name} (netns {node.netns}) — `exit` to leave", file=sys.stderr)
    runner = make_runner()
    # use the interactive path so the shell's prompt is visible
    return lab.enter_interactive(node.netns, merged, node.name)


def cmd_hint(args) -> int:
    _, _, store = _env()
    s = _active_or_error(store)
    c = get_challenge(s.challenge_id)
    if s.hints_used >= len(c.hints):
        print("no more hints for this challenge")
        return 0
    hint = c.hints[s.hints_used]
    s.hints_used += 1
    store.save(s)
    print(f"hint {s.hints_used}/{len(c.hints)}: {hint}")
    return 0


def cmd_stop(args) -> int:
    paths, lab, store = _env()
    runner = make_runner()
    s = store.load()
    if s is None:
        print("no active session — nothing to stop (cleanup is idempotent)")
        return 0
    c = None
    try:
        c = get_challenge(s.challenge_id)
    except FaultlineError:
        pass
    info = cleanup(c, lab, runner, paths, store, s, result="stopped", verdict_detail="manual stop")
    print(f"stopped {s.challenge_id} (session {s.session_id}); lab cleaned up.")
    if info.get("host_changed"):
        print("WARNING host changed:", *info["host_changed"], sep="\n  ")
    return 0


def cmd_reset(args) -> int:
    if sys.stdin.isatty() and not args.yes:
        ans = input("Reset lab state (stop active session + discard session layer)? [y/N] ")
        if ans.strip().lower() not in ("y", "yes"):
            print("aborted")
            return 0
    return cmd_stop(args)


def cmd_history(args) -> int:
    _, _, store = _env()
    rows = store.history()
    if not rows:
        print("no recorded results yet")
        return 0
    for r in rows:
        el = r.get("elapsed_seconds")
        print(f"{r['challenge_id']:<8} {r['result']:<8} "
              f"{_fmt_remaining(el) if el is not None else '--:--'}  hints={r.get('hints_used', 0)}  {r.get('validator', '')}")
    return 0


def cmd_doctor(args) -> int:
    paths, lab, store = _env()
    runner = make_runner()
    problems = doctor_fn(paths, runner)
    if args.clean:
        s = store.load()
        c = None
        if s:
            try:
                c = get_challenge(s.challenge_id)
            except FaultlineError:
                pass
        info = cleanup(c, lab, runner, paths, store, s, result="stopped",
                       verdict_detail="doctor --clean") if s else {"host_changed": []}
        # orphan netns + leftover dirs
        for ns in ("fl-victim", "fl-peer"):
            runner.priv("netns_del", ns)
        if paths.sessions.is_dir():
            for d in paths.sessions.iterdir():
                if d.is_dir():
                    runner.priv("rm_session", str(path_under(d, paths.root)))
        print("doctor --clean: stale lab state removed.")
        problems = doctor_fn(paths, runner)
    if not problems:
        print("doctor: OK — no stale sessions, namespaces, or mounts detected.")
        return 0
    print("doctor found:")
    for p in problems:
        print(f"  - {p}")
    return 1


def cmd_topology(args) -> int:
    _, _, store = _env()
    s = store.load()
    cid = args.challenge_id or (s.challenge_id if s else None)
    if not cid:
        print("usage: faultline topology [CHALLENGE_ID]  (or start a session first)")
        return 1
    print(topology_text(get_challenge(cid)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="faultline", description="Learn Linux Networking by Fixing What Breaks.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("preflight", help="read-only host compatibility checks")
    sub.add_parser("init", help="bootstrap the Arch lab rootfs (pacstrap)")
    sub.add_parser("list", help="list challenges")

    sp = sub.add_parser("show", help="show challenge details"); sp.add_argument("challenge_id")
    sp = sub.add_parser("start", help="start a challenge (Terminal 1 / controller)")
    sp.add_argument("challenge_id"); sp.add_argument("--poll-interval", type=float, default=1.0, help=argparse.SUPPRESS)

    sub.add_parser("status", help="show active session status")
    sp = sub.add_parser("enter", help="enter a lab node shell (Terminal 2 / player)"); sp.add_argument("node")
    sub.add_parser("hint", help="show the next hint for the active session")
    sub.add_parser("stop", help="stop active challenge and clean up")
    sp = sub.add_parser("reset", help="reset lab state"); sp.add_argument("--yes", action="store_true")
    sub.add_parser("history", help="show recorded results")
    sp = sub.add_parser("doctor", help="diagnose stale lab resources")
    sp.add_argument("--clean", action="store_true")
    sp = sub.add_parser("topology", help="print topology diagram")
    sp.add_argument("challenge_id", nargs="?")
    sp = sub.add_parser("_priv", help=argparse.SUPPRESS); sp.add_argument("op"); sp.add_argument("rest", nargs="*")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "_priv":
        return priv_main(argv[1:])
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "preflight": cmd_preflight, "init": cmd_init, "list": cmd_list, "show": cmd_show,
        "start": cmd_start, "status": cmd_status, "enter": cmd_enter, "hint": cmd_hint,
        "stop": cmd_stop, "reset": cmd_reset, "history": cmd_history,
        "doctor": cmd_doctor, "topology": cmd_topology, "_priv": lambda a: 2,
    }
    try:
        return handlers[args.cmd](args)
    except FaultlineError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
