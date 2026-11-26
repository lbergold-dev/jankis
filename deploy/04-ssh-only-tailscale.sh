#!/usr/bin/env bash
# Server setup, part 4: SSH only over Tailscale, so no port is open to the internet any more.
# Run only after `ssh ops@jankis true` works over Tailscale:
#   ssh ops@jankis 'sudo bash -s' < deploy/04-ssh-only-tailscale.sh
# Emergency without Tailscale: provider's remote console, then `ufw allow 22/tcp`.
set -euo pipefail

tailscale status > /dev/null # stops here if Tailscale is not running

echo "== Safety net: port 22 opens again in 5 minutes, unless somebody confirms the login works"
systemd-run --quiet --collect --on-active=5min --unit=undo-tailscale-only ufw allow 22/tcp

echo "== SSH only through the Tailscale network interface"
ufw allow in on tailscale0 to any port 22 proto tcp
ufw delete allow 22/tcp
ufw status verbose

echo "== Now test a NEW login over Tailscale. If it works, confirm with:"
echo "   ssh ops@jankis sudo systemctl stop undo-tailscale-only.timer"
