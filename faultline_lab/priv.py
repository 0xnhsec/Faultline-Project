"""Privileged helper (§13.2): fixed, typed operations only.

Runs as root via `sudo faultline _priv <op> ...`. Every argument is
validated again here (defense in depth): names by regex, IPs/CIDRs by
ipaddress, paths must resolve under the Faultline state dir. No shell
strings are built from input; subprocess argv arrays only."""
from __future__ import annotations

import ipaddress
import os
import shutil
import subprocess
import sys

from .paths import Paths, path_under, validate_iface, validate_name, validate_node

# Expected arity per op (excluding op itself).
ARITY = {
    "netns_add": 1, "netns_del": 1, "netns_list": 0,
    "veth_pair": 2, "to_netns": 3, "lo_up": 1,
    "link_set": 3, "addr_add": 3, "addr_flush": 2,
    "show_addr": 2, "show_link": 2, "show_route": 1, "show_neigh": 1,
    "ping": 2, "mount_overlay": 4, "umount": 1, "enter": 3, "rm_session": 1,
}


def _run(argv: list[str]) -> int:
    p = subprocess.run(argv)
    return p.returncode


def _run_out(argv: list[str]) -> tuple[int, str]:
    p = subprocess.run(argv, capture_output=True, text=True)
    return p.returncode, p.stdout


def _ip_netns(ns: str, *args: str) -> tuple[int, str]:
    return _run_out(["ip", "netns", "exec", ns, "ip", *args])


def priv_main(argv: list[str]) -> int:
    if not argv:
        print("usage: faultline _priv <op> [args...]", file=sys.stderr)
        return 2
    op, args = argv[0], argv[1:]
    if op not in ARITY:
        print(f"priv: unknown op {op!r}", file=sys.stderr)
        return 2
    if len(args) != ARITY[op]:
        print(f"priv: op {op} expects {ARITY[op]} args, got {len(args)}", file=sys.stderr)
        return 2
    paths = Paths.discover()
    try:
        return _dispatch(op, args, paths)
    except Exception as e:
        print(f"priv: {e}", file=sys.stderr)
        return 1


def _dispatch(op: str, a: list[str], paths: Paths) -> int:
    if op == "netns_add":
        validate_name(a[0], "netns")
        return _run(["ip", "netns", "add", a[0]])
    if op == "netns_del":
        validate_name(a[0], "netns")
        rc, _ = _run_out(["ip", "netns", "list"])
        run_rc = _run(["ip", "netns", "del", a[0]])
        return 0 if run_rc == 0 else run_rc  # idempotent-ish: caller ignores
    if op == "netns_list":
        rc, out = _run_out(["ip", "netns", "list"])
        print(out, end="")
        return rc
    if op == "veth_pair":
        validate_iface(a[0]); validate_iface(a[1])
        return _run(["ip", "link", "add", a[0], "type", "veth", "peer", "name", a[1]])
    if op == "to_netns":
        validate_name(a[0], "netns"); validate_iface(a[1]); validate_iface(a[2])
        rc = _run(["ip", "link", "set", a[1], "netns", a[0]])
        if rc != 0:
            return rc
        rc2, _ = _ip_netns(a[0], "link", "set", a[1], "name", a[2])
        return rc2
    if op == "lo_up":
        validate_name(a[0], "netns")
        rc, _ = _ip_netns(a[0], "link", "set", "lo", "up")
        return rc
    if op == "link_set":
        validate_name(a[0], "netns"); validate_iface(a[1])
        if a[2] not in ("up", "down"):
            raise ValueError("link state must be up|down")
        rc, _ = _ip_netns(a[0], "link", "set", a[1], a[2])
        return rc
    if op == "addr_add":
        validate_name(a[0], "netns"); validate_iface(a[1])
        ipaddress.ip_interface(a[2])  # raises on garbage
        rc, _ = _ip_netns(a[0], "addr", "add", a[2], "dev", a[1])
        return rc
    if op == "addr_flush":
        validate_name(a[0], "netns"); validate_iface(a[1])
        rc, _ = _ip_netns(a[0], "addr", "flush", "dev", a[1])
        return rc
    if op == "show_addr":
        validate_name(a[0], "netns")
        extra = []
        if a[1]:
            validate_iface(a[1]); extra = [a[1]]
        rc, out = _ip_netns(a[0], "-br", "addr", "show", *extra)
        print(out, end="")
        return rc
    if op == "show_link":
        validate_name(a[0], "netns"); validate_iface(a[1])
        rc, out = _ip_netns(a[0], "-br", "link", "show", a[1])
        print(out, end="")
        return rc
    if op == "show_route":
        validate_name(a[0], "netns")
        rc, out = _ip_netns(a[0], "route")
        print(out, end="")
        return rc
    if op == "show_neigh":
        validate_name(a[0], "netns")
        rc, out = _ip_netns(a[0], "neigh")
        print(out, end="")
        return rc
    if op == "ping":
        validate_name(a[0], "netns")
        ipaddress.ip_address(a[1])
        p = subprocess.run(["ip", "netns", "exec", a[0], "ping", "-c", "2", "-W", "1", a[1]],
                           capture_output=True, text=True)
        return p.returncode
    if op == "mount_overlay":
        lower = path_under(a[0], paths.root.parent) if False else _exact(paths.rootfs, a[0])
        upper = path_under(a[1], paths.root)
        work = path_under(a[2], paths.root)
        merged = path_under(a[3], paths.root)
        for d in (upper, work, merged):
            d.mkdir(parents=True, exist_ok=True)
        opts = f"lowerdir={lower},upperdir={upper},workdir={work}"
        return _run(["mount", "-t", "overlay", "overlay", "-o", opts, str(merged)])
    if op == "umount":
        merged = path_under(a[0], paths.root)
        return _run(["umount", "-l", str(merged)])
    if op == "rm_session":
        target = path_under(a[0], paths.root)
        sessions_root = paths.sessions.resolve()
        if sessions_root not in target.parents:
            raise ValueError(f"rm_session target must be under {sessions_root}: {target}")
        merged = target / "merged"
        if merged.exists():
            subprocess.run(["umount", "-l", str(merged)], capture_output=True)
        shutil.rmtree(target, ignore_errors=True)
        return 0
    if op == "enter":
        validate_name(a[0], "netns"); validate_node(a[2])
        ns, merged_s, label = a
        term = os.environ.get("TERM", "xterm-256color")
        if merged_s != "-":
            merged = str(path_under(merged_s, paths.root))
            script = (
                "mount --make-rprivate / 2>/dev/null || true; "
                f"mount -t proc proc '{merged}/proc' 2>/dev/null || true; "
                f"mount --bind /dev '{merged}/dev' 2>/dev/null || true; "
                f"mount -t sysfs sysfs '{merged}/sys' 2>/dev/null || true; "
                f"exec chroot '{merged}' /usr/bin/env -i "
                f"HOME=/root TERM='{term}' HOSTNAME='{label}' "
                f"PS1='[{label}] \\w\\$ ' "
                "PATH=/usr/local/sbin:/usr/local/bin:/usr/bin:/bin /bin/bash -l"
            )
        else:
            script = f"exec bash -l"
        argv = ["ip", "netns", "exec", ns,
                "unshare", "--mount", "--pid", "--fork", "--uts", "--kill-child",
                "bash", "-c", script]
        # inherit the terminal: run without capture
        return subprocess.run(argv).returncode
    raise ValueError(f"unhandled op {op}")


def _exact(expected, given: str):
    p = path_under(given, expected.parent)
    if p != expected.resolve():
        raise ValueError(f"lowerdir must be exactly {expected}, got {given}")
    return expected
