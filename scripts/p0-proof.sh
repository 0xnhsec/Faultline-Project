#!/usr/bin/env bash
# P0 feasibility proof (PRD §8.3, §16 P0) — runs ENTIRELY inside an
# unprivileged user namespace: no sudo, no host changes.
#
# Finding baked into this script: a veth pair can only be created in a
# network namespace owned by the caller's user namespace. So: create the
# veth in the userns-owned netns (victim) and move the peer end into a
# child netns (peer). On the real host (sudo helper), named netns in
# /run/netns are used instead — see docs/ADR-001-runner.md.
set -euo pipefail

unshare -Urn bash -c '
set -e
ip link set lo up
unshare -n sleep 60 & PP=$!
trap "kill $PP 2>/dev/null || true" EXIT
sleep 0.5
ip link add flv0 type veth peer name flp0
ip link set flp0 netns $PP
ip link set flv0 name eth0
ip link set eth0 up
ip addr add 198.51.100.10/24 dev eth0
nsenter -t $PP -n ip link set lo up
nsenter -t $PP -n ip link set flp0 name eth0
nsenter -t $PP -n ip link set eth0 up
nsenter -t $PP -n ip addr add 198.51.100.20/24 dev eth0
echo "--- victim (netns A):"; ip -br addr; ip route
echo "--- ping peer (netns B):"; ping -c2 -W1 198.51.100.20
if ip route | grep -q "^default"; then echo "FAIL: lab has a default route"; exit 1; fi
echo "OK: no default route in lab netns"
'
echo "proof done — check host is untouched: ip route | grep 198.51 || echo clean"
