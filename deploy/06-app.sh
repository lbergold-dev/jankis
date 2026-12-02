#!/usr/bin/env bash
# Server setup, part 6: the app as a hardened service, plus the backup timer.
#   Code      /opt/jankis             owned by root: the app cannot change its own code
#   Settings  /etc/jankis/jankis.env  root:jankis 640: only root writes, the app reads
#   Data      /var/lib/jankis         the only place the app may write
# Run it again until it says "Jankis runs":  ssh ops@jankis 'sudo bash -s' < deploy/06-app.sh
#   - first it prints a deploy key: add it to the code repo, read only (no write access)
#   - then it stops until every CHANGE_ME in the settings file is filled in
set -euo pipefail

UV_VERSION="0.13.9"
REPO="git@github.com:lbergold-dev/jankis.git"
CODE="/opt/jankis"
ENV_FILE="/etc/jankis/jankis.env"
KEY="/root/.ssh/id_ed25519_jankis_code"
export UV_PYTHON_INSTALL_DIR="/opt/uv-python" # readable for the app user, unlike /root

echo "== uv $UV_VERSION from Astral's GitHub releases, checked against its checksum"
if [ "$(uv --version 2> /dev/null | awk '{print $2}')" != "$UV_VERSION" ]; then
    archive="uv-$(uname -m)-unknown-linux-gnu"
    url="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$archive.tar.gz"
    tmp=$(mktemp -d)
    curl -fsSL "$url" -o "$tmp/uv.tar.gz"
    echo "$(curl -fsSL "$url.sha256" | awk '{print $1}')  $tmp/uv.tar.gz" | sha256sum --check --quiet
    tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
    install -m 755 "$tmp/$archive/uv" "$tmp/$archive/uvx" /usr/local/bin/
    rm -rf "$tmp"
fi
uv --version

echo "== Deploy key for the code (read only), and GitHub's host key from part 5 (already checked)"
install -d -m 700 /root/.ssh
[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C "jankis server, code read only" -f "$KEY"
printf 'Host github.com\n  IdentityFile %s\n  IdentitiesOnly yes\n' "$KEY" > /root/.ssh/config
install -m 644 /var/lib/jankis/.ssh/known_hosts /root/.ssh/known_hosts

echo "== Code"
if [ ! -d "$CODE/.git" ]; then
    if ! git clone --quiet "$REPO" "$CODE" < /dev/null 2> /dev/null; then
        echo "No access yet. Add this public key to the code repo as a deploy key, READ ONLY:"
        cat "$KEY.pub"
        exit 0
    fi
fi
(cd "$CODE" && uv sync --frozen --no-dev --quiet)

echo "== Settings file"
install -d -m 750 -o root -g jankis /etc/jankis
if [ ! -f "$ENV_FILE" ]; then
    (
        umask 027
        cat > "$ENV_FILE" << CONF
MODE=server
PORT=8000
VAULT_PATH=/var/lib/jankis/vault
STALE_AFTER_DAYS=120
GIT_BACKUP=on
PUBLIC_URL=CHANGE_ME
GITHUB_CLIENT_ID=CHANGE_ME
GITHUB_CLIENT_SECRET=CHANGE_ME
OWNER_GITHUB_ID=CHANGE_ME
ALLOWED_CLIENTS=CHANGE_ME
JWT_SIGNING_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
CONF
    )
    chown root:jankis "$ENV_FILE"
fi
if grep -q "CHANGE_ME" "$ENV_FILE"; then
    echo "Fill in these values, then run again:  sudoedit $ENV_FILE"
    grep "CHANGE_ME" "$ENV_FILE" | cut -d= -f1
    exit 0
fi

echo "== Service and backup timer"
cat > /etc/systemd/system/jankis.service << 'UNIT'
[Unit]
Description=Jankis knowledge base (MCP server)
After=network-online.target
Wants=network-online.target

[Service]
User=jankis
Group=jankis
EnvironmentFile=/etc/jankis/jankis.env
# The server may write to its home /var/lib/jankis, so nothing there may steer the backup, which
# holds the deploy key: no settings file (.env) is read from there, and Git ignores ~/.gitconfig.
WorkingDirectory=/
Environment=GIT_CONFIG_GLOBAL=/dev/null
ExecStart=/opt/jankis/.venv/bin/jankis
Restart=on-failure
RestartSec=5
# Hardening: read-only system, writable only /var/lib/jankis, no way to gain privileges.
UMask=0027
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/jankis
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictSUIDSGID=yes
RestrictRealtime=yes
RestrictNamespaces=yes
LockPersonality=yes
CapabilityBoundingSet=
SystemCallArchitectures=native
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
# Server only: the deploy key and Git belong to the backup; the server just reads .git.
InaccessiblePaths=-/var/lib/jankis/.ssh
ReadOnlyPaths=-/var/lib/jankis/vault/.git -/var/lib/jankis/vault/AGENTS.md

[Install]
WantedBy=multi-user.target
UNIT

# The backup uses the same rules, except the server-only lines: it needs Git and SSH.
sed -e 's/^Description=.*/Description=Jankis backup of the vault to GitHub/' \
    -e 's|^ExecStart=.*|Type=oneshot\nExecStart=/opt/jankis/.venv/bin/jankis backup\nTimeoutStartSec=5min|' \
    -e '/^Restart/d' -e '/^\[Install\]/,$d' \
    -e '/^# Server only/d' -e '/^InaccessiblePaths=/d' -e '/^ReadOnlyPaths=/d' \
    /etc/systemd/system/jankis.service > /etc/systemd/system/jankis-backup.service

cat > /etc/systemd/system/jankis-backup.timer << 'UNIT'
[Unit]
Description=Jankis backup every two hours

[Timer]
OnCalendar=*-*-* 00/2:00:00
RandomizedDelaySec=10min
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now jankis.service jankis-backup.timer
systemctl restart jankis.service
echo "Jankis runs. Status: systemctl status jankis; backup: systemctl list-timers jankis-backup"
