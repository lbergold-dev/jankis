#!/usr/bin/env bash
# Server setup, part 3: Tailscale from its official package source, with automatic updates.
# Run from your computer:  ssh ops@SERVER 'sudo bash -s' < deploy/03-tailscale.sh
# Then log in once:        ssh ops@SERVER sudo tailscale up --hostname=jankis
#                          (prints a link; open it and confirm with your Tailscale account)
set -euo pipefail

# shellcheck source=/dev/null
. /etc/os-release  # VERSION_CODENAME, e.g. "resolute" for Ubuntu 26.04

echo "== Package source of Tailscale, signed with their key"
install -d -m 755 /usr/share/keyrings
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/${VERSION_CODENAME}.noarmor.gpg" \
    -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL "https://pkgs.tailscale.com/stable/ubuntu/${VERSION_CODENAME}.tailscale-keyring.list" \
    -o /etc/apt/sources.list.d/tailscale.list

echo "== Install"
apt-get update -q
DEBIAN_FRONTEND=noninteractive apt-get -yq install tailscale
systemctl enable --now tailscaled

echo "== Automatic updates: Ubuntu's own updates do not cover this package source"
tailscale set --auto-update

tailscale version | head -1
