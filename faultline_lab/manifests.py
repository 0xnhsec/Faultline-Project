"""Challenge manifests: load + schema validation (§9.1).

Safety note (§13.1): a manifest may only use *typed, enumerated* actions.
There is deliberately no free-form command field; anything else is rejected.
"""
from __future__ import annotations

import ipaddress
import json
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ManifestError, SafetyError
from .paths import NAME_RE, challenges_dirs

SCHEMA_VERSION = 1
SCENARIO_TYPES = {"fundamentals", "fault", "adversarial"}
VALIDATOR_TYPES = {"discovery_answer", "link_and_ping", "addr_and_ping"}
FAULT_TYPES = {"none", "link_down", "addr_missing", "addr_wrong"}
TOPOLOGY_TYPES = {"direct-veth"}

REQUIRED_FIELDS = [
    "schema", "id", "title", "campaign", "difficulty", "scenario_type",
    "description", "learning_objectives", "nodes", "topology",
    "initial_state", "objective", "validator", "time_limit_seconds",
    "cleanup_policy",
]


@dataclass
class Node:
    name: str
    role: str
    iface: str
    address: str | None  # CIDR or None
    netns: str


@dataclass
class Challenge:
    raw: dict
    id: str
    title: str
    campaign: str
    difficulty: str
    scenario_type: str
    description: str
    learning_objectives: list[str]
    nodes: list[Node]
    topology: dict
    initial_state: dict
    fault: dict
    objective: str
    validator: dict
    time_limit_seconds: int
    hints: list[str] = field(default_factory=list)
    cleanup_policy: str = "discard-session"
    version: str = "1"

    def node(self, name: str) -> Node:
        for n in self.nodes:
            if n.name == name:
                return n
        raise ManifestError(f"{self.id}: unknown node {name!r}")

    @property
    def victim(self) -> Node:
        return next(n for n in self.nodes if n.role == "victim")

    @property
    def peer(self) -> Node:
        return next(n for n in self.nodes if n.role == "peer")


def _req_str(raw: dict, key: str, cid: str) -> str:
    v = raw.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ManifestError(f"{cid}: field {key!r} must be a non-empty string")
    return v


def validate_manifest(raw: dict, source: str = "<manifest>") -> Challenge:
    if not isinstance(raw, dict):
        raise ManifestError(f"{source}: manifest must be a JSON object")
    for f in REQUIRED_FIELDS:
        if f not in raw:
            raise ManifestError(f"{source}: missing required field {f!r} (§9.1)")
    if raw["schema"] != SCHEMA_VERSION:
        raise ManifestError(f"{source}: unsupported schema {raw['schema']!r}, expected {SCHEMA_VERSION}")
    cid = _req_str(raw, "id", source)
    if not re_ok(cid):
        raise ManifestError(f"{source}: unsafe challenge id {cid!r}")

    scenario_type = _req_str(raw, "scenario_type", cid)
    if scenario_type not in SCENARIO_TYPES:
        raise ManifestError(f"{cid}: scenario_type must be one of {sorted(SCENARIO_TYPES)}")

    # nodes
    raw_nodes = raw["nodes"]
    if not isinstance(raw_nodes, list) or len(raw_nodes) < 2:
        raise ManifestError(f"{cid}: nodes must list at least victim and peer")
    nodes: list[Node] = []
    roles = set()
    for rn in raw_nodes:
        if not isinstance(rn, dict):
            raise ManifestError(f"{cid}: each node must be an object")
        for k in ("name", "role", "iface", "netns"):
            if k not in rn:
                raise ManifestError(f"{cid}: node missing {k!r}")
        if not NAME_RE.match(str(rn["name"])) or not NAME_RE.match(str(rn["netns"])):
            raise SafetyError(f"{cid}: unsafe node/netns name in {rn!r}")
        roles.add(rn["role"])
        addr = rn.get("address")
        if addr is not None:
            try:
                ipaddress.ip_interface(addr)
            except ValueError:
                raise ManifestError(f"{cid}: node {rn['name']} has invalid address {addr!r}")
        nodes.append(Node(rn["name"], rn["role"], rn["iface"], addr, rn["netns"]))
    if "victim" not in roles or "peer" not in roles:
        raise ManifestError(f"{cid}: nodes must include one 'victim' and one 'peer' in MVP")

    topology = raw["topology"]
    if not isinstance(topology, dict) or topology.get("type") not in TOPOLOGY_TYPES:
        raise ManifestError(f"{cid}: topology.type must be one of {sorted(TOPOLOGY_TYPES)} (MVP)")

    # fault / attacker action — typed enum only, never shell text (§13.1)
    fault = raw.get("fault_or_attacker_action") or {"type": "none"}
    if not isinstance(fault, dict) or fault.get("type") not in FAULT_TYPES:
        raise ManifestError(f"{cid}: fault_or_attacker_action.type must be one of {sorted(FAULT_TYPES)}")
    if scenario_type == "fault" and fault["type"] == "none":
        raise ManifestError(f"{cid}: scenario_type=fault requires a non-'none' fault action")
    if fault["type"] != "none":
        for k in ("node", "iface"):
            if k not in fault:
                raise ManifestError(f"{cid}: fault action needs {k!r}")
        if fault["type"] == "addr_wrong" and "address" not in fault:
            raise ManifestError(f"{cid}: addr_wrong fault needs 'address'")

    validator = raw["validator"]
    if not isinstance(validator, dict) or validator.get("type") not in VALIDATOR_TYPES:
        raise ManifestError(f"{cid}: validator.type must be one of {sorted(VALIDATOR_TYPES)}")
    for k in validator_required_keys(validator["type"]):
        if k not in validator:
            raise ManifestError(f"{cid}: validator {validator['type']!r} needs {k!r}")

    tlimit = raw["time_limit_seconds"]
    if not isinstance(tlimit, int) or tlimit <= 0:
        raise ManifestError(f"{cid}: time_limit_seconds must be a positive int")

    objectives = raw["learning_objectives"]
    if not isinstance(objectives, list) or not objectives:
        raise ManifestError(f"{cid}: learning_objectives must be a non-empty list")

    hints = raw.get("hints") or []
    if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
        raise ManifestError(f"{cid}: hints must be a list of strings")

    return Challenge(
        raw=raw, id=cid, title=_req_str(raw, "title", cid),
        campaign=_req_str(raw, "campaign", cid),
        difficulty=_req_str(raw, "difficulty", cid),
        scenario_type=scenario_type,
        description=_req_str(raw, "description", cid),
        learning_objectives=list(objectives), nodes=nodes, topology=topology,
        initial_state=raw["initial_state"] if isinstance(raw["initial_state"], dict) else {},
        fault=fault, objective=_req_str(raw, "objective", cid),
        validator=validator, time_limit_seconds=tlimit, hints=list(hints),
        cleanup_policy=_req_str(raw, "cleanup_policy", cid),
        version=str(raw.get("version", "1")),
    )


def re_ok(cid: str) -> bool:
    return bool(NAME_RE.match(cid)) and cid == cid.upper() or bool(NAME_RE.match(cid.lower()))


def cid_ok(cid: str) -> bool:
    # Challenge ids look like NET-001: uppercase letters, dash, digits.
    import re as _re
    return bool(_re.match(r"^[A-Z0-9][A-Z0-9-]{1,20}$", cid or ""))


def validator_required_keys(vtype: str) -> tuple[str, ...]:
    if vtype == "discovery_answer":
        return ("node", "iface", "answer_file")
    if vtype == "link_and_ping":
        return ("node", "iface", "peer_ip")
    return ("node", "iface", "peer_ip", "expected_network")


def load_challenges(dirs: list[Path] | None = None) -> dict[str, Challenge]:
    out: dict[str, Challenge] = {}
    for d in (dirs if dirs is not None else challenges_dirs()):
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.json")):
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise ManifestError(f"{f}: cannot parse manifest: {e}")
            ch = validate_manifest(raw, source=str(f))
            if not cid_ok(ch.id):
                raise ManifestError(f"{f}: unsafe/invalid challenge id {ch.id!r}")
            if ch.id in out:
                continue  # earlier directory wins (FAULTLINE_CHALLENGES overrides bundled)
            out[ch.id] = ch
    return out


def get_challenge(cid: str) -> Challenge:
    challenges = load_challenges()
    if cid not in challenges:
        avail = ", ".join(sorted(challenges)) or "(none)"
        from .errors import FaultlineError
        raise FaultlineError(f"unknown challenge {cid!r}. Available: {avail}")
    return challenges[cid]
