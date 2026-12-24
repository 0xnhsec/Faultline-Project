"""Lab topology engine (§8.4, P2): netns + veth + overlay, all via typed
privileged ops. No host interface is ever touched; both veth ends live
inside lab namespaces (§8.4/§13.1)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .errors import FaultlineError
from .manifests import Challenge
from .paths import Paths, path_under, validate_iface, validate_name
from .runner import Runner


def _must(result, what: str) -> None:
    if result.rc != 0:
        raise FaultlineError(f"{what} failed (rc={result.rc}): {result.err.strip()}")


class Lab:
    def __init__(self, runner: Runner, paths: Paths):
        self.r = runner
        self.p = paths

    # -- baseline topology ---------------------------------------------
    def create_topology(self, ch: Challenge) -> None:
        for node in ch.nodes:
            validate_name(node.netns, "netns")
            _must(self.r.priv("netns_add", node.netns), f"create netns {node.netns}")
        victim, peer = ch.victim, ch.peer
        va, pa = f"fl{victim.name[-4:]}", f"fl{peer.name[-4:]}"
        # stage names in host ns, briefly; both ends are moved into lab
        # namespaces before any address is configured (§8.4).
        _must(self.r.priv("veth_pair", va, pa), "create veth pair")
        _must(self.r.priv("to_netns", victim.netns, va, victim.iface), "move victim veth")
        _must(self.r.priv("to_netns", peer.netns, pa, peer.iface), "move peer veth")
        for node in ch.nodes:
            _must(self.r.priv("lo_up", node.netns), f"lo up on {node.name}")
            _must(self.r.priv("link_set", node.netns, node.iface, "up"), f"link up {node.name}")
            if node.address:
                _must(self.r.priv("addr_add", node.netns, node.iface, node.address),
                      f"addr {node.address} on {node.name}")

    def apply_fault(self, ch: Challenge) -> None:
        f = ch.fault
        if f["type"] == "none":
            return
        node = ch.node(f["node"])
        validate_iface(f["iface"])
        if f["type"] == "link_down":
            _must(self.r.priv("link_set", node.netns, f["iface"], "down"),
                  f"inject link_down on {node.name}")
        elif f["type"] == "addr_missing":
            _must(self.r.priv("addr_flush", node.netns, f["iface"]),
                  f"inject addr_missing on {node.name}")
        elif f["type"] == "addr_wrong":
            _must(self.r.priv("addr_flush", node.netns, f["iface"]),
                  f"inject addr_wrong (flush) on {node.name}")
            _must(self.r.priv("addr_add", node.netns, f["iface"], f["address"]),
                  f"inject addr_wrong ({f['address']}) on {node.name}")

    def destroy_topology(self, ch: Challenge) -> None:
        """Idempotent: safe to run twice, safe on partial setup (§13.3)."""
        for node in ch.nodes:
            self.r.priv("netns_del", node.netns)

    # -- overlay session rootfs (§8.6) ----------------------------------
    def prepare_session_rootfs(self, session_id: str) -> tuple[Path, Path, Path, Path]:
        """Returns (lower, upper, work, merged). Lower is the read-only
        baseline; upper/work/merged live under the session dir."""
        self.p.ensure()
        sdir = self.p.session_dir(session_id)
        upper = path_under(sdir / "upper", self.p.root)
        work = path_under(sdir / "work", self.p.root)
        merged = path_under(sdir / "merged", self.p.root)
        for d in (upper, work, merged):
            d.mkdir(parents=True, exist_ok=True)
        return self.p.rootfs, upper, work, merged

    def mount_overlay(self, lower: Path, upper: Path, work: Path, merged: Path) -> None:
        _must(self.r.priv("mount_overlay", str(lower), str(upper), str(work), str(merged)),
              "mount overlay session rootfs")

    def unmount_overlay(self, merged: Path) -> None:
        self.r.priv("umount", str(merged))

    def enter(self, netns: str, merged: Path | None, label: str) -> int:
        validate_name(netns, "netns")
        merged_s = str(merged) if merged else "-"
        res = self.r.priv_interactive("enter", netns, merged_s, label)
        return res.rc

    def enter_interactive(self, netns: str, merged: Path | None, label: str) -> int:
        validate_name(netns, "netns")
        merged_s = str(merged) if merged else "-"
        res = self.r.priv_interactive("enter", netns, merged_s, label)
        return res.rc

    # -- reads used by validators ---------------------------------------
    def show_addr(self, netns: str, iface: str = "") -> str:
        res = self.r.priv("show_addr", netns, iface)
        _must(res, f"show addr in {netns}")
        return res.out

    def show_link(self, netns: str, iface: str) -> str:
        res = self.r.priv("show_link", netns, iface)
        _must(res, f"show link {iface} in {netns}")
        return res.out

    def show_route(self, netns: str) -> str:
        res = self.r.priv("show_route", netns)
        _must(res, f"show route in {netns}")
        return res.out

    def ping(self, netns: str, target: str) -> bool:
        return self.r.priv("ping", netns, target).rc == 0


def new_session_id(challenge_id: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{challenge_id.lower()}-{ts}"
