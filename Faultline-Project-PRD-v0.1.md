# Faultline Project — Product Requirements Document (PRD)

**Version:** 0.1  
**Status:** Draft for technical validation and MVP implementation  
**Target host:** CachyOS / Arch Linux  
**Product type:** Local Linux networking training and fault-simulation environment  
**Primary audience:** Linux learners, system administrators in training, and security practitioners  

> **Tagline:** Learn Linux Networking by Fixing What Breaks.

---

## 1. Executive Summary

Faultline Project is a local, terminal-first Linux networking playground. It creates an isolated Linux userspace on the user's existing Linux host—without a virtual machine—and presents realistic networking configuration failures for the player to investigate and repair using native Linux commands.

The initial product is deliberately **networking-first**. It teaches users to understand interfaces, link state, IPv4 addressing, subnetting, routes, gateways, DNS, and packet filtering through hands-on scenarios rather than command memorization.

A scenario is managed from one terminal while the player investigates and repairs the target environment from a second terminal:

- **Terminal 1 — Controller:** prepares the environment, starts the scenario, displays the timer and status, validates the objective, and resets the lab.
- **Terminal 2 — Player:** opens a real shell inside the isolated target Linux environment and uses normal Linux utilities such as `ip`, `ping`, `ip route`, and later `ss` and `nft`.

Some scenarios are simple operational exercises. Others inject a fault. Later campaigns can add an explicit attacker node that performs a defined action against a victim node. An adversarial scenario must have an identifiable actor, target, action, impact, and evidence; it must not merely change configuration randomly and label the result an attack.

Faultline is **not a VM manager** and must not modify the host's physical network interfaces or host operating-system configuration to create a challenge.

## 2. Problem Statement

Many Linux networking tutorials explain individual commands but do not give learners enough practice understanding how the pieces fit together. A learner may know that `ip addr` displays addresses or that `ip route` displays routes, but still struggle to answer:

- Which interface connects this node to the peer?
- What does `UP` mean, and how is it different from having a usable IP address?
- Why are two IP addresses not able to communicate?
- Does the problem come from the link, addressing, subnet, route, gateway, DNS, or firewall?
- What changed, what evidence supports the diagnosis, and how can the system be restored?

Online playgrounds can also be inconvenient because they may require an external service, VPN, or remote environment.

Faultline addresses this by creating repeatable local incidents in an isolated Linux environment and asking the learner to diagnose and fix the actual system state.

## 3. Product Vision

Build a local playground where Linux networking becomes understandable through observable consequences:

**Practice → Observe → Diagnose → Fix → Verify → Recover.**

The product should teach users to reason about Linux networking and system behavior, not merely memorize command syntax.

### 3.1 Product Principles

1. **Networking-first:** Linux networking is the initial core of the product and its primary identity.
2. **Real Linux tools:** the player uses native Linux commands inside a real Linux userspace.
3. **No VM:** the environment shares the host kernel and uses Linux isolation primitives.
4. **Host protection:** challenges must not modify the host's physical NICs, routes, firewall, DNS, or system configuration.
5. **Learn through consequences:** show symptoms and objectives; do not reveal the fix by default.
6. **Evidence-based validation:** a challenge is solved by restoring or establishing the required state, not merely by finding a flag.
7. **Repeatability:** every challenge starts from a known baseline and can be reset reliably.
8. **Explicit adversarial design:** an attack scenario must define what the attacker does and what the defender can observe.
9. **Local-first:** no remote lab or third-party service is required while playing a challenge.

## 4. Goals and Non-Goals

### 4.1 Goals for v0.1

- Build an isolated Arch Linux userspace on a CachyOS/Arch host.
- Provide a Controller terminal and a Player terminal.
- Create an isolated lab network using Linux network namespaces and virtual Ethernet (`veth`) links.
- Start with one Victim node and one Peer node connected by one virtual link.
- Provide challenge timers, notifications, objective validation, result recording, and reliable cleanup.
- Implement three networking fundamentals challenges:
  - NET-001: Interface Discovery
  - NET-002: Link State Failure
  - NET-003: IPv4 and Subnet Configuration
- Ensure challenge setup and teardown do not alter host network configuration.
- Provide read-only host preflight checks before any privileged setup.

### 4.2 Goals for Later Versions

- Add router nodes and multi-subnet topologies.
- Add routing, gateway, DNS, forwarding, and firewall troubleshooting scenarios.
- Add explicit attacker nodes and adversarial network scenarios.
- Add Linux service and system-administration campaigns.
- Add progress history, scores, hints, and richer topology visualization.

### 4.3 Non-Goals for v0.1

- No virtual machines or hypervisor requirement.
- No cloud-hosted or remote challenge service.
- No connection from lab nodes to the public Internet by default.
- No modification of the host's physical interfaces, host default route, host firewall, host DNS, or host system files.
- No kernel exploitation, kernel module manipulation, driver testing, bootloader manipulation, disk partition operations, or host account database modification.
- No full graphical desktop inside the lab.
- No general-purpose malware sandbox.
- No claim that Linux namespaces provide the same security boundary as a VM.

## 5. Target Users and Primary Use Cases

### 5.1 Primary User

A Linux learner using CachyOS or Arch Linux who wants hands-on practice with Linux networking and troubleshooting.

### 5.2 Secondary Users

- A junior Linux administrator learning incident diagnosis.
- A security learner practicing network failure investigation and recovery.
- A future challenge author creating repeatable networking or system faults.

### 5.3 Primary Use Cases

**UC-01 — Learn normal networking behavior**  
The player inspects interfaces, addresses, routes, and peer connectivity in a healthy environment.

**UC-02 — Recover from a configuration fault**  
The controller injects a controlled fault, and the player uses the second terminal to diagnose and repair it before the timer expires.

**UC-03 — Understand a network topology**  
The player is shown a topology map and must connect observed command output to the actual nodes, interfaces, and links.

**UC-04 — Practice an adversarial incident (future)**  
An attacker node performs a clearly defined action, the victim experiences an observable impact, and the player investigates and restores service.

## 6. Product Scope and Campaign Model

Faultline should grow in stages. The first release must not attempt to teach every Linux subsystem at once.

### Campaign 1 — Networking Fundamentals

| ID | Challenge | Learning outcome |
|---|---|---|
| NET-001 | Interface Discovery | Identify interfaces, link state, addresses, and the lab peer. |
| NET-002 | Link State Failure | Diagnose and restore a disabled network interface. |
| NET-003 | IPv4 and Subnet Configuration | Configure an address and prefix that allow communication with a peer. |

### Campaign 2 — Network Troubleshooting (planned)

| ID | Challenge | Learning outcome |
|---|---|---|
| NET-004 | Wrong Subnet | Recognize an addressing/prefix mismatch. |
| NET-005 | Default Gateway | Understand when a gateway is needed and configure a correct default route. |
| NET-006 | Routing Failure | Read and repair an incorrect route. |
| NET-007 | DNS Failure | Distinguish IP connectivity from name resolution. |
| NET-008 | Firewall Misconfiguration | Inspect packet filtering and restore required traffic. |
| NET-009 | IP Conflict | Identify duplicate addressing and resolve the conflict. |
| NET-010 | Forwarding Disabled | Diagnose a router that is not forwarding packets. |

### Campaign 3 — Adversarial Networking (planned)

| ID | Challenge | Attacker action / defender objective |
|---|---|---|
| ADV-001 | Route Manipulation | Attacker changes a route; player identifies and restores the correct path. |
| ADV-002 | Firewall Tampering | Attacker inserts a rule that blocks intended traffic; player identifies and repairs it. |
| ADV-003 | Network Disruption | Attacker disables or misconfigures a lab interface; player restores connectivity. |
| ADV-004 | Configuration Tampering | Attacker changes a defined network configuration; player investigates the diff and recovers service. |
| ADV-005 | Network Incident Response | Player reconstructs the incident from state and logs, then restores service. |

### Campaign 4 — Linux Operations (future expansion)

Potential topics include service failures, SSH configuration, process management, permissions, logs, and persistence investigation. This campaign is outside the initial MVP.

## 7. User Experience and Two-Terminal Workflow

The two-terminal interaction model is a core product requirement.

### 7.1 Terminal 1 — Controller

Responsibilities:

- List available challenges.
- Run host preflight checks.
- Initialize or verify the lab environment.
- Start a challenge and prepare its nodes/topology.
- Display the scenario name, objective, time limit, and status.
- Monitor objective conditions.
- Notify the player when the challenge is solved or times out.
- Stop the scenario and trigger cleanup/reset.
- Show the final result and elapsed time.

Example concept (exact command syntax may be refined during implementation):

```text
$ faultline preflight
$ faultline list
$ faultline start NET-002

FAULTLINE — NET-002: LINK STATE FAILURE
Victim: victim-01
Peer:   peer-01
Time:   05:00
Status: RUNNING

Objective: Restore connectivity to the lab peer.
Player shell: run `faultline enter victim-01` in Terminal 2.
```

### 7.2 Terminal 2 — Player

Responsibilities:

- Enter the target environment through the Faultline CLI.
- Use a normal Linux shell.
- Inspect and modify the target node's network configuration.
- Run Linux utilities directly.
- Verify that the objective is achieved.

Example concept:

```text
$ faultline enter victim-01

[victim-01] $ ip -br link
[victim-01] $ ip -br addr
[victim-01] $ ip route
[victim-01] $ ping -c 3 198.51.100.20
```

The player must have the capabilities needed to repair the lab network from inside the target namespace, such as network administration capability scoped to that namespace. The player must not receive unrestricted privilege over the host network namespace.

### 7.3 Notifications

- Controller terminal output is mandatory.
- Desktop notifications through `notify-send` may be provided when available.
- Missing desktop notification support must not prevent challenge execution.
- Notifications should include challenge ID, solved/timeout state, and elapsed time.

## 8. Technical Architecture

### 8.1 Host and Lab Boundary

- **Host:** the user's installed CachyOS/Arch Linux system.
- **Lab:** a separate root filesystem and isolated namespaces managed by Faultline.
- **Kernel:** the host kernel is shared; no second kernel is booted.
- **Player shell:** runs inside the lab's filesystem/process/network isolation context.
- **Controller:** runs on the host and manages the lab lifecycle.

A namespace-based environment is not equivalent to a VM. It shares the host kernel, so kernel-level experiments are out of scope.

### 8.2 Root Filesystem

The initial guest userspace should be based on Arch Linux so that the player practices commands and filesystem conventions relevant to Arch/CachyOS.

Candidate bootstrap method: `pacstrap` from `arch-install-scripts` to install a minimal base system into a dedicated Faultline rootfs directory.

The guest userspace should include only the packages required for the current campaign. Initial candidates:

- `base`
- `bash` (or another explicitly supported shell)
- `iproute2`
- `iputils`
- `procps-ng`
- `less`
- a text editor such as `nano` or `vim` (optional)

Package selection must be confirmed by the implementation. The host's package database and `/etc` must not be reused as the guest's writable filesystem.

**Network dependency clarification:** playing a challenge must not require an external service or Internet access. Initial creation or updating of an Arch rootfs may require access to official Arch package repositories unless the required packages are already available in a local cache or prepared rootfs archive.

### 8.3 Isolation Primitives

Candidate mechanisms:

- Mount namespace: isolate the lab filesystem mount tree.
- PID namespace: isolate the player environment's process view.
- Network namespace: isolate interfaces, addresses, routes, and firewall state.
- User namespace: evaluate for privilege separation and UID/GID mapping.
- UTS namespace: isolate hostname.
- `systemd-nspawn`, `unshare`, and `nsenter`: evaluate as environment entry/management mechanisms.
- OverlayFS: evaluate for disposable writable rootfs layers.

The implementation agent must run a small feasibility proof before committing to one container-launch strategy. The proof must confirm that the Player can use `ip link`, `ip addr`, and `ip route` inside the lab namespace while the host's network state remains unchanged.

### 8.4 Networking Topology for MVP

MVP topology consists of:

- `victim-01`: the player's Linux environment.
- `peer-01`: a simple endpoint used to test connectivity.
- One point-to-point virtual Ethernet connection (`veth` pair).
- One isolated network namespace per node.

Conceptual topology:

```text
       victim-01                         peer-01
   Player environment                 Peer endpoint
   198.51.100.10/24                  198.51.100.20/24
          eth0  <====================>  eth0
                     veth pair

                 ISOLATED LAB ONLY
```

Use documentation-only IPv4 address space (for example, `198.51.100.0/24`) for the isolated test network. Do not attach this topology to the host's physical network.

The host must not act as a router, NAT gateway, or bridge for the MVP. There must be no default route from a lab node to the host's physical interfaces. Both ends of the lab link should reside inside lab network namespaces; do not leave an exposed host-side lab interface connected to the host network.

A router node and multiple subnets are postponed until the player has learned direct-link communication, addressing, and subnet basics.

### 8.5 Important `systemd-nspawn` Consideration

`systemd-nspawn` is a candidate, not a mandatory implementation choice. Its network behavior must be configured deliberately.

The implementation must not blindly rely on `--network-veth`, `--network-zone`, or default `systemd-networkd` container configuration. The upstream `systemd-nspawn` documentation describes default network files that may configure addressing and routing for container veth links. Faultline must instead create a closed lab topology with explicit rules and verify that no lab traffic can reach external networks.

One candidate approach is to create named network namespaces and veth links explicitly, then launch the player userspace in the intended network namespace using a supported namespace-entry mechanism. Confirm option compatibility with the installed systemd version before implementation.

### 8.6 Disposable Filesystem and Reset Model

Preferred model for MVP:

- Keep a clean, known-good rootfs baseline.
- Create a separate writable layer for each challenge session.
- Use OverlayFS if preflight confirms filesystem and kernel support, or select another disposable-copy approach.
- Keep each challenge's temporary state separate from the baseline.
- On solve, timeout, stop, or failed startup, stop lab processes, remove lab namespaces/links, and discard the session's writable state.
- Recreate a clean session for the next attempt.

OverlayFS uses lower and upper directory trees; the work directory must be on the same filesystem as the upper directory. The implementation must follow kernel documentation and test crash behavior rather than assuming that deleting a directory alone safely unmounts a live overlay.

The MVP should avoid editing the host's `/etc` files and should not need a host-file backup/overwrite mechanism.

## 9. Challenge Specification

Every challenge must use a declarative manifest and a consistent lifecycle. The initial schema may be JSON or YAML, but it must be versioned and validated before execution.

### 9.1 Required Challenge Metadata

Each challenge definition must include:

- `id`
- `title`
- `campaign`
- `difficulty`
- `scenario_type` (`fundamentals`, `fault`, or `adversarial`)
- `description`
- `learning_objectives`
- `nodes`
- `topology`
- `initial_state`
- `fault_or_attacker_action` (when applicable)
- `objective`
- `validator`
- `time_limit_seconds`
- `hints` (optional)
- `cleanup_policy`

### 9.2 Scenario Categories

**Fundamentals:** a healthy or partially configured lab that the player must inspect and understand. There does not need to be an attacker.

**Fault injection:** the controller intentionally creates a defined failure, such as an interface being down or an incorrect IP prefix.

**Adversarial:** a named attacker node performs an explicit action against a target. The challenge must describe the attacker's capability, action, target, observable evidence, and impact. A random configuration mutation is not sufficient to qualify as an adversarial scenario.

### 9.3 Validation Philosophy

- The main success condition is a verified system state or a correct operational outcome.
- A flag can be included as a secondary learning/reward element.
- Finding a flag alone must not mark a broken system as repaired.
- Validators should inspect the lab namespace and target state from the controller side.
- Validators must not depend solely on shell history or whether the player ran a particular command; different valid repair methods should be accepted.
- Validators should avoid changing the target state.

### 9.4 Challenge Lifecycle

```text
PREFLIGHT
   |
   v
PREPARE BASELINE
   |
   v
CREATE ISOLATED NODES + TOPOLOGY
   |
   v
VERIFY INITIAL STATE
   |
   v
APPLY SCENARIO / FAULT
   |
   v
START TIMER + PLAYER SESSION
   |
   v
MONITOR OBJECTIVE
   |                   |
   | SUCCESS           | TIMEOUT / STOP / ERROR
   v                   v
VALIDATE RESULT      MARK INCOMPLETE
   |                   |
   +---------+---------+
             |
             v
      STOP LAB PROCESSES
             |
             v
      REMOVE NAMESPACES/LINKS
             |
             v
      DISCARD WRITABLE LAYER
             |
             v
      VERIFY HOST + LAB CLEANUP
             |
             v
      RECORD RESULT
```

A challenge must not begin its timer until environment setup and baseline validation have completed successfully.

## 10. MVP Challenge Requirements

### NET-001 — Interface Discovery

**Type:** Fundamentals  
**Suggested time limit:** 5 minutes  
**Purpose:** Teach the player to inspect network interfaces and identify the lab peer.

**Initial state:**

- Victim and peer are connected through one veth pair.
- The link is up.
- The player has enough information to inspect the environment but is not told the interface name or peer address directly in the objective.

**Player objective:**

- Identify the active interface connected to the lab peer.
- Identify the victim's IPv4 address and peer IPv4 address.
- Submit the discovered values using a documented challenge answer mechanism.

**Suggested commands:** `ip -br link`, `ip -br addr`, `ip route`, `ip neigh`.

**Success criteria:** submitted interface and addressing information matches the lab state.

### NET-002 — Link State Failure

**Type:** Fault injection  
**Suggested time limit:** 5 minutes  
**Purpose:** Teach the difference between interface existence, administrative state, and usable connectivity.

**Initial state:**

- Victim and peer have a valid addressing plan.
- The victim interface is administratively down due to a controller-injected fault.
- The peer remains available.

**Player objective:**

- Inspect the interface state.
- Restore the interface.
- Verify reachability to the peer.

**Suggested commands:** `ip -br link`, `ip link set`, `ip -br addr`, `ping`.

**Success criteria:** expected interface state is restored and the victim can reach the peer.

### NET-003 — IPv4 and Subnet Configuration

**Type:** Fundamentals / fault injection  
**Suggested time limit:** 8 minutes  
**Purpose:** Teach IPv4 address assignment, prefix length, and direct communication within a subnet.

**Initial state:**

- Both endpoints and the veth link exist.
- The victim has a missing or deliberately incorrect IPv4 configuration.
- The peer has a fixed address from the challenge's documented addressing plan.
- No router is present; this is a directly connected network, so a default gateway is not required.

**Player objective:**

- Inspect the peer and the addressing plan.
- Determine an appropriate victim IPv4 address and prefix.
- Configure the victim interface.
- Verify direct connectivity.

**Suggested commands:** `ip -br addr`, `ip route`, `ip addr add`, `ping`.

**Success criteria:** the victim has an accepted address/prefix and can reach the peer.

## 11. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-001 | Provide a CLI entry point named `faultline`. | Must |
| FR-002 | Provide a read-only host preflight command. | Must |
| FR-003 | List available challenges and their descriptions. | Must |
| FR-004 | Start one challenge session from Terminal 1. | Must |
| FR-005 | Allow Terminal 2 to enter the active victim environment. | Must |
| FR-006 | Provide the player with a normal Linux shell and relevant native tools. | Must |
| FR-007 | Create and manage isolated network namespaces. | Must |
| FR-008 | Create and remove veth links within the lab. | Must |
| FR-009 | Start and display a per-challenge timer. | Must |
| FR-010 | Validate objectives using actual lab state. | Must |
| FR-011 | Automatically stop and reset a challenge on solve or timeout. | Must |
| FR-012 | Support manual stop and reset. | Must |
| FR-013 | Record challenge result, duration, and completion status locally. | Must |
| FR-014 | Provide terminal notifications. | Must |
| FR-015 | Provide desktop notifications when supported. | Should |
| FR-016 | Provide hints in guided mode. | Could |
| FR-017 | Provide a topology text/diagram view. | Should |
| FR-018 | Add router and attacker node types. | Later |

## 12. Proposed CLI Contract

The following commands are proposed for planning. The implementation agent may refine argument details but must preserve the two-terminal workflow.

```bash
faultline preflight          # Read-only host compatibility and safety checks
faultline init               # Create/bootstrap the lab root filesystem
faultline list               # List challenges
faultline show NET-001       # Show challenge description and learning objectives
faultline start NET-001      # Start challenge in Terminal 1
faultline status             # Show current challenge status and remaining time
faultline enter victim-01    # Enter the active victim shell from Terminal 2
faultline hint               # Show the next available hint, if supported
faultline stop               # Stop the active challenge and clean up
faultline reset              # Reset lab state after confirmation
faultline history            # Show local challenge history
faultline doctor             # Diagnose Faultline installation and stale resources
```

`faultline preflight` must not make system changes. Commands that create namespaces, mount filesystems, or configure veth devices must clearly report when elevated privileges are required.

## 13. Non-Functional Requirements

### 13.1 Safety and Isolation

- No challenge may run network commands in the host's default network namespace.
- No challenge may modify a physical host NIC, host route table, host firewall, host DNS configuration, or host network manager configuration.
- No host `/etc`, `/boot`, `/usr`, `/var`, or home configuration file may be used as a challenge target.
- Do not bind-mount host `/etc` or other sensitive host directories into the player environment.
- Lab network namespaces must have no default route to the host or external networks in MVP.
- Do not enable host IP forwarding or NAT for the lab.
- Do not attach the lab topology to a host bridge or physical interface.
- The player must receive only the capabilities necessary inside the lab namespaces.
- A root shell inside the lab must not imply unrestricted root control over the host.
- Challenge manifests must not be able to provide arbitrary host shell commands or arbitrary host filesystem paths.

### 13.2 Privilege Separation

- The main CLI should run as the ordinary user whenever possible.
- Privileged operations should be handled by a narrow, auditable helper or a well-defined system service.
- The helper must expose explicit operations (for example: create namespace, create veth pair, mount approved rootfs, destroy namespace), not a general-purpose `exec` interface.
- Validate every namespace name, interface name, and filesystem path.
- Reject path traversal, unsafe symlinks, unexpected mount points, and paths outside the dedicated Faultline state directory.
- Never use string concatenation to build privileged shell commands; use argument arrays and direct process execution.

### 13.3 Reliability and Recovery

- Persist session metadata before applying a fault.
- Track created namespaces, interfaces, mounts, processes, and writable filesystem layers.
- Cleanup must be idempotent: running it more than once must be safe.
- On normal solve, timeout, manual stop, or setup failure, cleanup must run.
- On controller crash or unexpected termination, the next `faultline doctor` or startup must detect stale sessions and offer or perform safe recovery.
- On host reboot, lab network namespaces should disappear with their processes; persistent writable session layers must be identifiable and safely discardable.
- Do not claim that a userspace watchdog can restore state after power loss. Instead, make persistent lab state disposable and recoverable on the next startup.

### 13.4 Portability and Compatibility

- Initial target is CachyOS/Arch Linux.
- Detect required kernel features and installed utilities rather than assuming they exist.
- Record kernel version, systemd version, and relevant tool versions during preflight.
- Fail safely with an actionable explanation when required features are unavailable.
- Avoid hardcoding one network interface name from the host.

### 13.5 Performance

- The MVP should support one active challenge session at a time.
- Rootfs should be minimal to reduce disk usage and setup time.
- Scenario startup and reset should be fast enough for iterative practice; exact performance targets can be established after the proof of concept.

### 13.6 Privacy

- No telemetry or remote reporting.
- Store challenge history locally.
- Do not record all player terminal input by default.
- Logs should record Faultline lifecycle events and scenario results, not capture unrelated host activity.

## 14. Security and Threat Model

### Assets to Protect

- Host network connectivity.
- Host filesystem and user data.
- Host account database and authentication configuration.
- Host boot and storage configuration.
- Integrity of the clean lab baseline.

### Threats and Failure Modes

- A faulty challenge modifies host networking instead of the lab namespace.
- A path or symlink escape causes writes outside the lab rootfs.
- A privileged helper executes a manifest-supplied command on the host.
- A failed controller leaves mounts, namespaces, or veth devices behind.
- A container receives capabilities that affect the host rather than only its own namespace.
- A network configuration accidentally routes lab traffic through the host to the Internet.
- A cleanup operation deletes a path outside the Faultline state directory.

### Required Mitigations

- Use dedicated state directories and strict path validation.
- Use network namespace identifiers created and tracked by the controller.
- Keep all lab veth endpoints inside lab network namespaces.
- Do not enable forwarding or NAT in MVP.
- Use a read-only baseline and disposable per-session writable layer where feasible.
- Restrict privileged helper operations to fixed, typed actions.
- Verify host network state before and after every MVP challenge during development tests.
- Run host safety tests on a disposable development machine or with a reviewed test harness before general use.

## 15. Logging, Results, and Scoring

For MVP, keep result tracking simple.

Store locally:

- Challenge ID and version.
- Start and end timestamps.
- Elapsed time.
- Result (`solved`, `timeout`, `stopped`, `error`).
- Validator outcome.
- Optional hint usage count.

A future scoring system may award points for successful diagnosis, repaired state, and optional root-cause evidence. A discovered flag must never outweigh the actual operational objective.

## 16. Development Phases

### P0 — Technical Feasibility and Host Preflight

Deliverables:

- Read-only preflight command or script.
- Inventory of host kernel, systemd, `iproute2`, `iputils`, `pacstrap`, `systemd-nspawn`, namespace, and OverlayFS support.
- Architecture decision record comparing `systemd-nspawn` with an `unshare`/`nsenter`-based runner.
- Proof that a player can run `ip link`, `ip addr`, and `ip route` in an isolated network namespace.
- Proof that lab connectivity is isolated and host NIC/address/routes remain unchanged.

**No challenge implementation in P0.** Do not make persistent host changes during preflight.

### P1 — RootFS and Player Shell

Deliverables:

- Minimal Arch rootfs in a dedicated Faultline directory.
- Isolated mount and process context.
- Terminal 2 can enter and exit the victim shell.
- Host `/etc` and host home directories are not writable or exposed as lab targets.

### P2 — Network Namespace and Topology Engine

Deliverables:

- Create/destroy victim and peer network namespaces.
- Create a veth pair and move each endpoint into the correct namespace.
- Configure a healthy baseline topology.
- Verify peer connectivity from inside the victim namespace.
- Verify there is no route from the lab to the host's physical network or public Internet.

### P3 — Session and Challenge Engine

Deliverables:

- Challenge manifest parser and schema validation.
- Controller terminal workflow.
- Timer and status monitor.
- Objective validator.
- Session journal and cleanup manager.
- Local history storage.

### P4 — MVP Challenges

Implement NET-001, NET-002, and NET-003.

Each challenge must have:

- A documented learning objective.
- A known initial state.
- A predictable scenario setup.
- A player-facing objective.
- A state-based validator.
- A time limit.
- A cleanup/reset test.

### P5 — Reliability and Safety Hardening

Deliverables:

- Crash/stale-session recovery.
- Idempotent cleanup tests.
- Host state comparison tests.
- Path and privilege validation tests.
- Negative tests proving lab nodes cannot reach external networks.

### P6 — Future Expansion

Only after MVP acceptance:

- Add router nodes and multiple subnets.
- Add route and gateway missions.
- Add DNS and firewall missions.
- Add topology visualization.
- Add explicit attacker node and adversarial campaigns.

## 17. MVP Acceptance Criteria

The MVP is accepted only when all criteria below pass.

### Environment

- [ ] A minimal Arch userspace can be initialized in a dedicated Faultline directory.
- [ ] The player can enter the victim environment from Terminal 2.
- [ ] The player can use `ip`, `ping`, and a normal shell.
- [ ] The environment does not expose host `/etc` or host home files as writable lab files.

### Networking

- [ ] Victim and peer run in separate network namespaces.
- [ ] A veth pair connects the two lab nodes.
- [ ] The player can inspect and configure the victim interface from the Player terminal.
- [ ] The player can reach the peer after correct configuration.
- [ ] No default route, NAT, forwarding, or physical NIC attachment exposes the lab externally.

### Challenge Workflow

- [ ] Terminal 1 can start a challenge and show its timer.
- [ ] Terminal 2 can enter the active victim node.
- [ ] NET-001 validates interface/address discovery.
- [ ] NET-002 validates restoration of link state and peer connectivity.
- [ ] NET-003 validates correct IPv4/prefix configuration and peer connectivity.
- [ ] Solved, timed-out, stopped, and failed sessions all trigger cleanup.
- [ ] A new attempt starts from a clean baseline.

### Host Safety

- [ ] Host physical interface state is unchanged before and after each challenge.
- [ ] Host IP addresses and route table are unchanged.
- [ ] Host firewall and DNS configuration are unchanged.
- [ ] Host `/etc` and boot configuration are unchanged.
- [ ] No process running inside the lab can modify host network configuration through the default namespace.

### Recovery

- [ ] Cleanup is idempotent.
- [ ] Stale namespaces and mounts can be detected.
- [ ] Controller termination does not leave a challenge permanently active.
- [ ] Persistent writable session data can be safely discarded on next startup.

## 18. Risks, Constraints, and Open Questions

1. **Shared kernel boundary:** namespaces are not a VM. Kernel bugs and some privileged operations can affect the host. Keep kernel-level challenges out of scope.
2. **Privilege model:** creating namespaces, veth links, and mounts may require elevated privileges. P0 must choose a narrow and auditable privilege strategy.
3. **systemd-nspawn behavior:** networking defaults and installed systemd version must be checked. Do not assume defaults are isolated in the way Faultline needs.
4. **RootFS bootstrap:** initial provisioning may need official Arch package repositories. Runtime challenge execution should be local and offline.
5. **OverlayFS support:** validate filesystem support and mount lifecycle. If OverlayFS is unsuitable, use a safe alternative for disposable session state.
6. **Service realism:** running a full systemd instance inside the lab may require additional configuration. It is not necessary for the networking MVP.
7. **Topology complexity:** do not introduce router, bridge, NAT, DHCP, or multiple subnets until the direct victim-peer link is understood and tested.
8. **Challenge verification:** prefer checking network state and reachability over checking whether a specific command was executed.

## 19. Implementation Agent Instructions

The coding agent operates on the user's actual CachyOS installation. Therefore, it must follow these rules:

1. Read this PRD completely before implementation.
2. Begin with P0 only.
3. Inspect the system using read-only commands first.
4. Do not install packages, enable services, modify files under `/etc`, change firewall rules, enable IP forwarding, alter routes, or create persistent system services during preflight.
5. Present the detected environment and proposed architecture before any privileged changes.
6. Ask for explicit user approval before the first operation that requires elevated privileges or changes host state.
7. Keep all generated files under a dedicated Faultline project/state directory unless the user explicitly approves another location.
8. Do not run challenge code directly against the host network namespace or host filesystem.
9. Do not create a generic privileged command-execution API.
10. Implement tests that compare host network state before and after lab operations.
11. If isolation cannot be proven, stop and report the blocker. Do not silently fall back to host-level simulation.
12. Do not skip ahead to adversarial scenarios before the MVP environment and cleanup tests pass.

### Required P0 Report

Before implementing P1, the agent must produce:

- Host environment inventory.
- Required and available dependencies.
- Recommended isolation/runner design and why it was selected.
- Exact privileged operations that will be needed later.
- Network isolation proof-of-concept results.
- Known limitations and unresolved risks.
- A clear go/no-go recommendation for P1.

## 20. Reference Documentation

Use upstream documentation as the source of truth and re-check compatibility against the installed versions on the target machine.

- Arch `pacstrap(8)`: <https://man.archlinux.org/man/extra/arch-install-scripts/pacstrap.8.en>
- ArchWiki — `pacstrap`: <https://wiki.archlinux.org/title/Pacstrap>
- systemd `systemd-nspawn`: <https://www.freedesktop.org/software/systemd/man/latest/systemd-nspawn.html>
- systemd `systemd-nspawn` upstream source documentation: <https://github.com/systemd/systemd/blob/main/man/systemd-nspawn.xml>
- Linux namespaces overview: <https://man7.org/linux/man-pages/man7/namespaces.7.html>
- Linux network namespaces: <https://man7.org/linux/man-pages/man7/network_namespaces.7.html>
- `ip-netns(8)`: <https://man7.org/linux/man-pages/man8/ip-netns.8.html>
- Linux kernel OverlayFS documentation: <https://docs.kernel.org/filesystems/overlayfs.html>

---

## 21. Version 0.1 Product Decision Summary

| Area | Decision |
|---|---|
| Product name | Faultline Project |
| Tagline | Learn Linux Networking by Fixing What Breaks. |
| Initial identity | Local Linux networking training and fault-simulation playground |
| Host OS | CachyOS / Arch Linux |
| Virtual machine | Not used |
| Kernel | Shared host kernel |
| Guest userspace | Isolated Arch Linux root filesystem |
| Isolation | Linux namespaces; runner to be validated in P0 |
| Networking | Network namespaces + veth |
| MVP topology | One Victim + one Peer + one virtual link |
| Main interaction | Two terminals: Controller and Player |
| MVP campaign | Networking Fundamentals |
| MVP challenges | NET-001, NET-002, NET-003 |
| External connectivity | Disabled for challenge nodes by default |
| Reset | Disposable session state and namespace teardown |
| Later expansion | Routing, DNS, firewall, router, attacker, incident response |

**End of PRD — Faultline Project v0.1**
