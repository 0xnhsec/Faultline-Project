"""Command execution layer.

Two planes (§13.2):
- `run_host()`  : read-only host commands run unprivileged (ip route, ...).
- `priv(op,...)` : goes through the narrow `_priv` helper (re-exec via sudo
  when not root). The helper only accepts typed ops — never shell strings.
- FakeRunner    : in-memory simulation for tests (no root, no host changes).
"""
from __future__ import annotations

import ipaddress
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

from .errors import FaultlineError


@dataclass
class Result:
    rc: int
    out: str = ""
    err: str = ""


class Runner:
    def run_host(self, args: list[str]) -> Result:  # pragma: no cover - interface
        raise NotImplementedError

    def priv(self, op: str, *args: str) -> Result:  # pragma: no cover - interface
        raise NotImplementedError

    def priv_interactive(self, op: str, *args: str) -> Result:
        """Like priv(), but stdio is inherited (used by the player shell:
        capturing output would swallow the prompt and look like a hang)."""
        return self.priv(op, *args)

    def which(self, name: str) -> str | None:
        return shutil.which(name)


class RealRunner(Runner):
    def run_host(self, args: list[str]) -> Result:
        p = subprocess.run(args, capture_output=True, text=True)
        return Result(p.returncode, p.stdout, p.stderr)

    def _priv_cmd(self, op: str, *args: str) -> list[str]:
        cmd = [sys.executable, "-m", "faultline_lab.cli", "_priv", op, *args]
        # Entry script must be importable when invoked as `python -m`;
        # fall back to the `faultline` script next to the package.
        if os.geteuid() != 0:
            sudo = shutil.which("sudo")
            if not sudo:
                raise FaultlineError(
                    "privileged operation required but neither root nor sudo is available"
                )
            # Locate entry script: prefer installed `faultline`, else repo script.
            script = shutil.which("faultline")
            if script:
                cmd = [script, "_priv", op, *args]
            else:
                repo_script = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "faultline"
                )
                if os.path.isfile(repo_script):
                    cmd = [repo_script, "_priv", op, *args]
            # Pass the resolved state dir explicitly: sudo strips most env,
            # and under sudo HOME=/root would resolve to the wrong state dir.
            from .paths import Paths
            cmd = [sudo, f"FAULTLINE_STATE={Paths.discover().root}", *cmd]
        return cmd

    def priv(self, op: str, *args: str) -> Result:
        cmd = self._priv_cmd(op, *args)
        p = subprocess.run(cmd, capture_output=True, text=True)
        return Result(p.returncode, p.stdout, p.stderr)

    def priv_interactive(self, op: str, *args: str) -> Result:
        """Inherit stdio: used for the player shell so the prompt is visible."""
        cmd = self._priv_cmd(op, *args)
        rc = subprocess.run(cmd).returncode
        return Result(rc)


@dataclass
class FakeLink:
    up: bool = False
    addrs: list[str] = field(default_factory=list)  # CIDRs


class FakeRunner(Runner):
    """Simulates lab state in memory. Used by tests; never touches the host."""

    def __init__(self) -> None:
        self.netns: dict[str, dict[str, FakeLink]] = {}  # ns -> iface -> link
        self.calls: list[tuple] = []
        self.host_snapshot = {
            "link": "lo UNKNOWN 00:00:00:00:00:00 <LOOPBACK,UP,LOWER_UP>\nwlan0 UP aa:bb <BROADCAST,MULTICAST,UP,LOWER_UP>",
            "addr": "lo UNKNOWN 127.0.0.1/8\nwlan0 UP 192.168.1.16/24",
            "route": "default via 192.168.1.1 dev wlan0 proto dhcp\n192.168.1.0/24 dev wlan0 proto kernel scope link src 192.168.1.16",
        }
        self.overlay_mounted: set[str] = set()

    # -- host plane ----------------------------------------------------
    def run_host(self, args: list[str]) -> Result:
        self.calls.append(("host", tuple(args)))
        if args[:2] == ["ip", "-br"] and len(args) >= 3 and args[2] in self.host_snapshot:
            return Result(0, self.host_snapshot[args[2]], "")
        if args[:1] == ["ip"] and "route" in args:
            return Result(0, self.host_snapshot["route"], "")
        return Result(0, "", "")

    def which(self, name: str) -> str | None:  # tests pretend tools exist
        return f"/usr/bin/{name}"

    # -- privileged plane (typed ops) ----------------------------------
    def priv(self, op: str, *args: str) -> Result:
        self.calls.append(("priv", op, args))
        handler = getattr(self, f"_op_{op}", None)
        if handler is None:
            return Result(2, "", f"fake runner: unknown op {op}")
        return handler(*args)

    def _ns(self, name: str) -> dict[str, FakeLink] | None:
        return self.netns.get(name)

    def _op_netns_add(self, name: str) -> Result:
        if name in self.netns:
            return Result(1, "", "File exists")
        self.netns[name] = {"lo": FakeLink(up=True)}
        return Result(0)

    def _op_netns_del(self, name: str) -> Result:
        self.netns.pop(name, None)
        return Result(0)

    def _op_netns_list(self) -> Result:
        return Result(0, "\n".join(sorted(self.netns)))

    def _op_veth_pair(self, a: str, b: str) -> Result:
        # created in host ns; endpoints are moved by `to_netns` afterwards
        self.netns.setdefault("", {})[a] = FakeLink()
        self.netns[""][b] = FakeLink()
        return Result(0)

    def _op_to_netns(self, ns: str, iface: str, new_name: str) -> Result:
        host = self.netns.get("", {})
        link = host.pop(iface, None)
        if link is None or ns not in self.netns:
            return Result(1, "", "no such link/ns")
        self.netns[ns][new_name] = link
        if not host:
            self.netns.pop("", None)
        return Result(0)

    def _op_lo_up(self, ns: str) -> Result:
        n = self._ns(ns)
        if n is None:
            return Result(1, "", "no ns")
        n["lo"].up = True
        return Result(0)

    def _op_link_set(self, ns: str, iface: str, state: str) -> Result:
        n = self._ns(ns)
        if n is None or iface not in n:
            return Result(1, "", "no iface")
        n[iface].up = state == "up"
        return Result(0)

    def _op_addr_add(self, ns: str, iface: str, cidr: str) -> Result:
        n = self._ns(ns)
        if n is None or iface not in n:
            return Result(1, "", "no iface")
        if cidr not in n[iface].addrs:
            n[iface].addrs.append(cidr)
        return Result(0)

    def _op_addr_flush(self, ns: str, iface: str) -> Result:
        n = self._ns(ns)
        if n is None or iface not in n:
            return Result(1, "", "no iface")
        n[iface].addrs = []
        return Result(0)

    def _op_show_addr(self, ns: str, iface: str = "") -> Result:
        n = self._ns(ns)
        if n is None:
            return Result(1, "", "no ns")
        lines = []
        for name, link in n.items():
            if iface and name != iface:
                continue
            flags = "UP,LOWER_UP" if link.up else "DOWN"
            lines.append(f"{name} {'UP' if link.up else 'DOWN'} <{flags}> " + " ".join(link.addrs))
        return Result(0, "\n".join(lines))

    def _op_show_link(self, ns: str, iface: str) -> Result:
        n = self._ns(ns)
        if n is None or iface not in n:
            return Result(1, "", "no iface")
        link = n[iface]
        state = "UP" if link.up else "DOWN"
        flags = "<BROADCAST,MULTICAST,UP,LOWER_UP>" if link.up else "<BROADCAST,MULTICAST>"
        return Result(0, f"{iface} {state} aa:bb {flags}")

    def _op_show_route(self, ns: str) -> Result:
        n = self._ns(ns)
        if n is None:
            return Result(1, "", "no ns")
        lines = []
        for name, link in n.items():
            for cidr in link.addrs:
                net = ipaddress.ip_interface(cidr).network
                lines.append(f"{net} dev {name} proto kernel scope link src {ipaddress.ip_interface(cidr).ip}")
        return Result(0, "\n".join(lines))

    def _op_show_neigh(self, ns: str) -> Result:
        return Result(0, "")

    def _op_ping(self, ns: str, target: str) -> Result:
        me = self._ns(ns)
        if me is None:
            return Result(1, "", "no ns")
        for other_name, other in self.netns.items():
            if other_name == ns or other_name == "":
                continue
            for link in other.values():
                for cidr in link.addrs:
                    if str(ipaddress.ip_interface(cidr).ip) != target:
                        continue
                    # reachable iff some local up iface shares the subnet & link on other side up
                    peer_net = ipaddress.ip_interface(cidr).network
                    for mylink in me.values():
                        if not (mylink.up and link.up):
                            continue
                        for mine in mylink.addrs:
                            if ipaddress.ip_interface(mine).network == peer_net:
                                return Result(0, "64 bytes from peer")
                    return Result(1, "", "unreachable")
        return Result(1, "", "no such peer")

    def _op_mount_overlay(self, lower: str, upper: str, work: str, merged: str) -> Result:
        self.overlay_mounted.add(merged)
        return Result(0)

    def _op_umount(self, merged: str) -> Result:
        self.overlay_mounted.discard(merged)
        return Result(0)

    def _op_enter(self, ns: str, merged: str, label: str) -> Result:
        return Result(0)

    def _op_rm_session(self, session_dir: str) -> Result:
        return Result(0)


def make_runner() -> Runner:
    if os.environ.get("FAULTLINE_FAKE_RUNNER") == "1":
        return FakeRunner()
    return RealRunner()
