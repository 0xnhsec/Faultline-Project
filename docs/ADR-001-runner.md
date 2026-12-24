# ADR-001 — Lab runner: named netns + narrow sudo helper (not systemd-nspawn)

**Status:** accepted for MVP · **PRD:** §8.3, §8.5, §13.2, §16 P0

## Context

The player must run `ip link` / `ip addr` / `ip route` / `ping` inside an
isolated network namespace, from a **second terminal**, while the
controller (Terminal 1) keeps managing named namespaces and validating
state. The lab must be a closed topology: no route to the host NICs or
the Internet (§8.4).

## Options considered

### A. `systemd-nspawn` with `--network-veth` / `--network-zone` — rejected

- nspawn's default networkd units configure addressing/routing for
  container veth links; PRD §8.5 explicitly forbids blindly relying on
  those defaults.
- A full systemd instance inside the lab is unnecessary for the
  networking MVP (§18.6) and pulls in host-named interfaces we do not
  control.
- Coupling the player shell to a machine lifecycle complicates the
  two-terminal model (controller must keep the machine registered).

### B. Named network namespaces + `faultline _priv` sudo helper — **chosen**

- `ip netns add fl-victim` / `fl-peer` persist in `/run/netns` across
  terminals; both terminals enter via `ip netns exec` / `nsenter`.
- A veth pair is created on the host side and **both ends are moved
  into lab netns before any address is configured** (§8.4). No bridge,
  no NAT, no forwarding, no default route — the topology is closed by
  construction.
- Privilege goes through one narrow helper (`faultline _priv <op> …`,
  §13.2): fixed typed operations (`netns_add`, `veth_pair`, `addr_add`,
  `ping`, `mount_overlay`, `enter`, `rm_session`, …), each re-validating
  names (regex), IPs/CIDRs (`ipaddress`), and paths (must resolve under
  the Faultline state dir). There is **no generic exec op** and no
  shell-string construction from input.
- Player shell: `ip netns exec <ns> unshare --mount --pid --fork --uts`
  + bind-mounted `/proc`, `/dev`, `/sys`, then `chroot` into the
  per-session OverlayFS rootfs (§8.6). The player is root *inside* the
  lab netns (CAP_NET_ADMIN scoped to that namespace), never on the host.

### C. Unprivileged user-namespace holders — proof only, rejected for MVP

Proven working on the target host (`scripts/p0-proof.sh`): inside
`unshare -Urn`, a veth can be created in the userns-owned netns and the
peer end moved to a child netns; ping succeeds; host routes untouched.

Rejected as the production runner because:

- netns lifetime is tied to holder processes in a namespace that dies
  with them; Terminal 2 must `nsenter -t <pid> -U -n`, which is fragile
  when holders are reaped/reparented.
- Named-netns bookkeeping (`/run/netns`) gives the controller and
  `doctor` a stable, inspectable registry — important for stale-state
  recovery (§13.3).
- Real root via the sudo helper matches §7.2 ("capabilities scoped to
  that namespace") without uid-mapping surprises inside the rootfs.

## Consequences

- First privileged operation (`init` / `start`) prompts for sudo once
  per helper invocation; preflight stays read-only and unprivileged.
- `faultline doctor --clean` can find/remove orphan `fl-*` netns and
  leftover session dirs because names are fixed and tracked in
  `session.json` (persisted before any fault, §13.3).
- OverlayFS upper layer is root-owned after a player session, so
  session-dir removal goes through the `rm_session` priv op
  (path-checked under the state dir).
