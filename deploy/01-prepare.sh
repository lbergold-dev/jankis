#!/usr/bin/env bash
# Server setup, part 1: updates, time zone, name and users. Locks nobody out.
# Run from your computer:  ssh root@SERVER 'bash -s' < deploy/01-prepare.sh
set -euo pipefail

TIMEZONE="Europe/Berlin"  # decides which date a stored fact gets

echo "== Updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get -yq -o Dpkg::Options::=--force-confold --with-new-pkgs upgrade
apt-get -yq install sudo ufw git curl unattended-upgrades

echo "== Reboot at night when a security update needs it"
cat > /etc/apt/apt.conf.d/52jankis <<'CONF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
CONF

echo "== Time zone and name"
timedatectl set-timezone "$TIMEZONE"
hostnamectl set-hostname jankis
echo "preserve_hostname: true" > /etc/cloud/cloud.cfg.d/99-jankis.cfg
grep -q "127.0.1.1 jankis" /etc/hosts || echo "127.0.1.1 jankis" >> /etc/hosts

echo "== ops: administers the server, logs in with the same SSH key as root"
id ops &> /dev/null || useradd --create-home --shell /bin/bash ops
install -d -m 700 -o ops -g ops /home/ops/.ssh
install -m 600 -o ops -g ops /root/.ssh/authorized_keys /home/ops/.ssh/authorized_keys
echo "ops ALL=(ALL) NOPASSWD: ALL" > /etc/sudoers.d/ops
chmod 440 /etc/sudoers.d/ops
visudo -cf /etc/sudoers.d/ops

echo "== jankis: runs the app, cannot log in, has no special rights"
id jankis &> /dev/null ||
    useradd --system --create-home --home-dir /var/lib/jankis --shell /usr/sbin/nologin jankis
chmod 750 /var/lib/jankis

if [ -f /var/run/reboot-required ]; then echo "== Reboot required"; else echo "== No reboot needed"; fi
