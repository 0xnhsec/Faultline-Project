# P0 Report — Host inventory, proof of concept, go/no-go (§19)

Date: 2026-12-24 · Host: the development machine (CachyOS)

## Host environment inventory (read-only)

| Item | Value |
|---|---|
| OS | CachyOS Linux (`ID_LIKE=arch`) |
| Kernel | `7.3.8-1-cachyos` x86_64 |
| User | `nhsec` (uid 1000, wheel; **sudo requires a password** — no passwordless sudo) |
| Python | 3.14.10 |
| `iproute2` | 7.3.0 (`ip`, `ping`, `unshare`, `nsenter`, `mount` present) |
| `systemd-nspawn` | present (not used — see ADR-001) |
| `notify-send` | present |
| `pacstrap` | **MISSING** (`arch-install-scripts` not installed) → `faultline init` will fail with an actionable message until installed |
| Kernel config | `CONFIG_NET_NS=y`, `CONFIG_VETH=m`, `CONFIG_OVERLAY_FS=m` |
| OverlayFS | listed in `/proc/filesystems` (nodev overlay) |
| User namespaces | `kernel.unprivileged_userns_clone = 1` |
| Disk | state target filesystem: ~28 GiB free on `/home` (92% used — rootfs init needs ~1–2 GiB, OK but watch usage) |

## Proof-of-concept results (`scripts/p0-proof.sh`, unprivileged)

Run entirely inside `unshare -Urn` (no sudo available in this session):

- veth creation **fails** in a userns when the current netns is the
  host's (`RTNETLINK answers: Operation not permitted`), and **succeeds**
  inside a netns owned by the userns.
- Working shape: create veth in victim netns (userns-owned), move peer
  end into a child netns, `lo up`, rename both ends to `eth0`, assign
  `198.51.100.10/24` / `.20/24` → `ping` succeeds (0.03–0.06 ms).
- Victim netns has **no default route**; host `ip route` grep for
  `198.51` after the proof: clean. Host NIC/addresses unchanged.

## Recommended design (ADR-001)

Named netns (`fl-victim`, `fl-peer` in `/run/netns`) + veth with both
ends moved into lab netns before addressing, driven by a narrow sudo
helper (`faultline _priv`, typed ops only). Player shell = netns exec +
mount/pid/uts unshare + chroot into per-session OverlayFS over a
`pacstrap` Arch baseline. systemd-nspawn rejected (§8.5 defaults).

## Exact privileged operations required later

Via the helper only: `ip netns add/del/list`, `ip link add veth`,
`ip link set … netns`, `ip link/addr set|add|flush` (inside netns),
`ping` (inside netns), `mount -t overlay`, `umount -l`, session-dir
removal, and the player `enter` shell. Plus one-time `pacstrap` in
`faultline init`. Nothing touches host NICs, `/etc`, routes, firewall,
or DNS.

## Known limitations / unresolved risks

1. **Live privileged run not yet executed on this host** — the agent
   session has no passwordless sudo. The full path (sudo helper, real
   named netns, overlay enter) is implemented and unit-tested with a
   fake runner; first live `faultline start` must be run by the user
   interactively and its host-unchanged check observed.
2. `pacstrap` missing → `init` blocked until `arch-install-scripts`
   is installed (initial rootfs creation may use the network; play is
   local/offline afterwards, §8.2).
3. OverlayFS in a *host* mount namespace: the merged dir is mounted
   system-wide under the state dir for the session; umount is lazy.
   Crash behaviour follows kernel docs, not assumed (§8.6).
4. Player runs as root in the lab pid/mount ns; kernel is shared, so
   this is a training boundary, not a VM security boundary (§18.1).

## Recommendation

**GO for P1–P4 implementation** (done in this change set, tested
unprivileged). **Conditional GO for live use:** after installing
`arch-install-scripts` and running one supervised
`faultline init && faultline start NET-002` whose host-snapshot diff
prints "unchanged", the MVP acceptance checks in §17 can be signed off.
