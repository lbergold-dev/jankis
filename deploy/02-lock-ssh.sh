#!/usr/bin/env bash
# Server setup, part 2: SSH only with a key and only as ops; firewall on.
# Run it only after `ssh ops@SERVER sudo true` works:
#   ssh ops@SERVER 'sudo bash -s' < deploy/02-lock-ssh.sh
set -euo pipefail

echo "== Safety net: undo everything in 5 minutes, unless somebody confirms that the login works"
systemd-run --quiet --collect --on-active=5min --unit=undo-lock \
    /bin/sh -c "rm -f /etc/ssh/sshd_config.d/00-jankis.conf; systemctl reload ssh; ufw --force disable"

echo "== SSH: keys only, ops only"
# 00: the first value counts, so this wins over the provider's settings.
cat > /etc/ssh/sshd_config.d/00-jankis.conf <<'CONF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowUsers ops
MaxAuthTries 3
X11Forwarding no
CONF
sshd -t
systemctl reload ssh

echo "== Firewall: everything closed from outside, except SSH"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw --force enable

echo "== Now test a NEW login. If it works, confirm with:"
echo "   ssh ops@SERVER sudo systemctl stop undo-lock.timer"
