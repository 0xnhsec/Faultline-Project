# Faultline Project

**Learn Linux Networking by Fixing What Breaks.**

A local, terminal-first Linux networking playground for CachyOS/Arch:
Faultline builds an isolated lab (network namespaces + veth, no VM) on
your existing host and presents realistic networking failures to
diagnose and repair with native tools — `ip`, `ping`, `ss`, `nft`.
The host's physical NICs, routes, firewall, DNS and `/etc` are never
modified. See [`Faultline-Project-PRD-v0.1.md`](Faultline-Project-PRD-v0.1.md).

## Two-terminal workflow

- **Terminal 1 — Controller:** `faultline start NET-002` prepares the
  lab, injects the fault, shows the timer, validates the objective,
  then cleans up automatically on solve/timeout.
- **Terminal 2 — Player:** `faultline enter victim-01` drops you into a
  real shell inside the victim's network namespace and rootfs.

```text
$ faultline preflight        # read-only host checks, changes nothing
$ faultline init             # one-time: pacstrap an Arch rootfs (sudo)
$ faultline list
$ faultline start NET-002    # Terminal 1
$ faultline enter victim-01  # Terminal 2
[victim-01] $ ip -br link
[victim-01] $ ip link set eth0 up
$ faultline status           # either terminal
$ faultline hint             # during a session
$ faultline stop             # manual stop + cleanup (idempotent)
```

## Challenges (Campaign 1 — Networking Fundamentals)

| ID | Challenge | You learn |
|---|---|---|
| NET-001 | Interface Discovery | interfaces, link state, peer identification, answer file |
| NET-002 | Link State Failure | diagnose a DOWN interface, restore it (`ip link set up`) |
| NET-003 | IPv4 and Subnet Configuration | address/prefix assignment on a direct link |

Validators check **actual lab state** (link flags, addresses, reachability
to the peer) — never shell history. Manifests are JSON in
[`challenges/`](challenges/) and may only use typed, enumerated fault /
validator actions (no shell commands).

## Commands

`preflight` · `init` · `list` · `show <ID>` · `start <ID>` ·
`status` · `enter <node>` · `hint` · `stop` · `reset [--yes]` ·
`history` · `doctor [--clean]` · `topology [ID]`

Privileged work goes through a narrow helper (`faultline _priv <op> …`)
with fixed, validated operations — see
[`docs/ADR-001-runner.md`](docs/ADR-001-runner.md) and the P0 feasibility
report in [`docs/P0-REPORT.md`](docs/P0-REPORT.md).

## State & safety

State lives in `~/.local/state/faultline` (override: `FAULTLINE_STATE`):
`rootfs/` (pacstrap baseline), `sessions/<id>/` (disposable OverlayFS
upper/work/merged per attempt), `session.json`, `history.jsonl`.
Each session snapshots host `ip link/addr/route` before/after and
reports any change. Lab topology is one veth pair on
`198.51.100.0/24` (TEST-NET-2) with **no** default route, NAT,
forwarding, or host bridge — the lab cannot reach the outside network.

Dev mode without a rootfs (network namespace only):
`FAULTLINE_NO_ROOTFS=1 faultline start NET-002`.

## Development

```bash
python3 -m unittest discover -s tests   # 24 tests, no root needed
./faultline preflight
bash scripts/p0-proof.sh                 # unprivileged namespace proof
```

Requires Python ≥ 3.11 (stdlib only). Target host: CachyOS / Arch Linux.
Namespaces share the host kernel — this is a training environment,
not a VM security boundary.
