"""State-based validators (§9.3). They inspect lab state from the
controller side and never mutate it. Command history is irrelevant."""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path

from .lab import Lab
from .manifests import Challenge


@dataclass
class Verdict:
    solved: bool
    detail: str


ADDR_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b")


def parse_addrs(show_addr_out: str, iface: str) -> list[ipaddress.IPv4Interface]:
    """Parse `ip -br addr`-style lines for one interface."""
    out: list[ipaddress.IPv4Interface] = []
    for line in show_addr_out.splitlines():
        parts = line.split()
        if not parts or parts[0] != iface:
            continue
        for tok in parts:
            try:
                ip = ipaddress.ip_interface(tok)
            except ValueError:
                continue
            if isinstance(ip, ipaddress.IPv4Interface):
                out.append(ip)
    return out


def link_is_up(show_link_out: str) -> bool:
    return bool(re.search(r"\bUP\b", show_link_out)) and "DOWN" not in show_link_out.split("<")[0]


def validate(ch: Challenge, lab: Lab, merged: Path | None) -> Verdict:
    v = ch.validator
    node = ch.node(v["node"])
    netns, iface = node.netns, v["iface"]
    vtype = v["type"]

    if vtype == "link_and_ping":
        link_out = lab.show_link(netns, iface)
        if not link_is_up(link_out):
            return Verdict(False, f"{iface} on {node.name} is not UP")
        addrs = parse_addrs(lab.show_addr(netns, iface), iface)
        if not addrs:
            return Verdict(False, f"{iface} on {node.name} has no IPv4 address")
        if not lab.ping(netns, v["peer_ip"]):
            return Verdict(False, f"{node.name} cannot reach peer {v['peer_ip']}")
        return Verdict(True, f"{node.name} link UP, addressed, peer {v['peer_ip']} reachable")

    if vtype == "addr_and_ping":
        expected_net = ipaddress.ip_network(v["expected_network"])
        addrs = parse_addrs(lab.show_addr(netns, iface), iface)
        good = [a for a in addrs if a.network == expected_net and a.ip != ipaddress.ip_address(v["peer_ip"])]
        if not good:
            return Verdict(False, f"{node.name} needs an IPv4 in {expected_net} (not the peer's address)")
        if not lab.ping(netns, v["peer_ip"]):
            return Verdict(False, f"address present but peer {v['peer_ip']} unreachable")
        return Verdict(True, f"{node.name} has {good[0]} and reaches {v['peer_ip']}")

    if vtype == "discovery_answer":
        if merged is None:
            return Verdict(False, "no session rootfs to read the answer file from (run `faultline init`)")
        answer_path = Path(merged) / v["answer_file"].lstrip("/")
        if not answer_path.is_file():
            return Verdict(False, f"answer file /{v['answer_file'].lstrip('/')} not found in the lab; "
                                   "write your findings there from the player shell")
        text = answer_path.read_text(encoding="utf-8", errors="ignore")
        ips = [ipaddress.ip_address(m) for m in ADDR_RE.findall(text)
               if "/" not in m or True]
        ips = []
        for m in ADDR_RE.findall(text):
            try:
                ips.append(ipaddress.ip_address(m.split("/")[0]))
            except ValueError:
                pass
        # Ground truth = actual current lab state, not hardcoded values.
        actual_iface_addrs = parse_addrs(lab.show_addr(netns, iface), iface)
        peer_node = ch.peer
        peer_addrs = parse_addrs(lab.show_addr(peer_node.netns, peer_node.iface), peer_node.iface)
        iface_ok = re.search(rf"\b{re.escape(iface)}\b", text) is not None
        victim_ok = any(a.ip in ips for a in actual_iface_addrs)
        peer_ok = any(a.ip in ips for a in peer_addrs)
        missing = [label for label, ok in
                   (("interface name", iface_ok), ("victim IPv4", victim_ok), ("peer IPv4", peer_ok))
                   if not ok]
        if missing:
            return Verdict(False, "answer incomplete: missing " + ", ".join(missing))
        return Verdict(True, f"discovery answer correct (iface {iface}, victim + peer IPv4)")

    return Verdict(False, f"unknown validator type {vtype!r}")
