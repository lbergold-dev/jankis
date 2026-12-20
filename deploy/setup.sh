#!/usr/bin/env bash
# Jankis server setup for Ubuntu. Run it again and again until it says "Jankis is ready".
# Each run does what it can and stops at the next step that needs you, saying what to do.
#
#   first runs, as root:   ssh root@SERVER 'bash -s' < deploy/setup.sh
#   after SSH is locked:   ssh ADMIN@HOST 'sudo bash -s' < deploy/setup.sh
#   confirm the SSH lock:  ssh ADMIN@HOST 'sudo bash -s -- confirm' < deploy/setup.sh
#
# Layout on the server:
#   Settings  /etc/jankis/setup.conf  this script's settings (root only)
#             /etc/jankis/jankis.env  the app's settings and secrets (root writes, app reads)
#   Code      /opt/jankis             owned by root: the app cannot change its own code
#   Data      /var/lib/jankis         vault and logins, the only place the app may write
set -euo pipefail
# The script never needs the caller's folder. Started with sudo it would sit in the admin's home
# folder, which the app user may not read; the app then fails to look for a .env there.
cd /

ACTION="${1:-}"
SETUP_CONF="/etc/jankis/setup.conf"
ENV_FILE="/etc/jankis/jankis.env"
CODE="/opt/jankis"
DATA="/var/lib/jankis"
VAULT="$DATA/vault"
VAULT_KEY="$DATA/.ssh/id_ed25519_vault"
UV_VERSION="0.13.9"
UNDO_UNIT="undo-jankis-ssh-lock"
export UV_PYTHON_INSTALL_DIR="/opt/uv-python" # readable for the app user, unlike /root
export DEBIAN_FRONTEND=noninteractive

as_jankis() { sudo -u jankis -H "$@"; }

# Stops this run: the next step needs the person. Nothing is lost; run the script again.
# The first argument is the headline; every further argument gets a line of its own.
wait_for_you() {
    echo
    echo ">> $1"
    shift
    local line
    for line in "$@"; do
        echo "   $line"
    done
    exit 0
}

# Names of the settings in a file that still say CHANGE_ME, e.g. "VAULT_REPO TIMEZONE".
# Only values count, so a comment may mention the word.
placeholders() { grep -E '^[A-Z_]+=CHANGE_ME' "$1" | cut -d= -f1 | xargs || true; }

# --- 0. Settings ---------------------------------------------------------------------------

read_settings() {
    echo "== Settings ($SETUP_CONF)"
    [ -d /etc/jankis ] || install -d -m 700 /etc/jankis
    if [ ! -f "$SETUP_CONF" ]; then
        (
            umask 077
            cat > "$SETUP_CONF" << 'CONF'
# Settings for deploy/setup.sh. Fill in every CHANGE_ME, then run the script again.

# SSH address of your vault repository on GitHub, e.g. git@github.com:you/jankis-vault.git.
# Create it first: private, and empty (no README, .gitignore or license) unless it holds a vault.
VAULT_REPO=CHANGE_ME
# Decides the date of every stored fact, e.g. Europe/Berlin (list: timedatectl list-timezones)
TIMEZONE=CHANGE_ME
# Name of the server in your tailnet; the public address becomes https://NAME.<tailnet>.ts.net
HOST_NAME=jankis
# The only user who may log in over SSH (with the same key as root now)
ADMIN_USER=ops
# Where the code comes from
CODE_REPO=https://github.com/lbergold-dev/jankis.git
CONF
        )
    fi
    local missing
    missing=$(placeholders "$SETUP_CONF")
    if [ -n "$missing" ]; then
        wait_for_you "Fill in $missing in $SETUP_CONF, then run again." \
            "Edit with: nano $SETUP_CONF (or: sudoedit $SETUP_CONF)"
    fi
    # shellcheck source=/dev/null
    . "$SETUP_CONF"
    # No grep -q after a pipe: it stops reading early, and pipefail would count that as failure.
    timedatectl list-timezones | grep -xF "$TIMEZONE" > /dev/null ||
        wait_for_you "TIMEZONE '$TIMEZONE' is unknown. See: timedatectl list-timezones"
    for name in "$HOST_NAME" "$ADMIN_USER"; do
        [[ "$name" =~ ^[a-z][a-z0-9-]{0,30}$ ]] ||
            wait_for_you "'$name' is not a valid name: lowercase letters, digits and '-'."
    done
}

# --- 1. Base: updates, time zone, name, users ----------------------------------------------

prepare_system() {
    if [ ! -f /etc/apt/apt.conf.d/52jankis ]; then
        echo "== Updates (first run only; later the system updates itself)"
        apt-get update -q
        apt-get -yq -o Dpkg::Options::=--force-confold --with-new-pkgs upgrade
        apt-get -yq install sudo ufw git curl python3 unattended-upgrades
        # Reboot at night when a security update needs it.
        cat > /etc/apt/apt.conf.d/52jankis << 'CONF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
CONF
    fi

    echo "== Time zone $TIMEZONE, name $HOST_NAME"
    timedatectl set-timezone "$TIMEZONE"
    hostnamectl set-hostname "$HOST_NAME"
    if [ -d /etc/cloud/cloud.cfg.d ]; then
        echo "preserve_hostname: true" > /etc/cloud/cloud.cfg.d/99-jankis.cfg
    fi
    grep -q "127.0.1.1 $HOST_NAME" /etc/hosts || echo "127.0.1.1 $HOST_NAME" >> /etc/hosts

    echo "== $ADMIN_USER administers the server, with the same SSH key as root"
    id "$ADMIN_USER" &> /dev/null || useradd --create-home --shell /bin/bash "$ADMIN_USER"
    local home="/home/$ADMIN_USER"
    install -d -m 700 -o "$ADMIN_USER" -g "$ADMIN_USER" "$home/.ssh"
    if [ ! -s "$home/.ssh/authorized_keys" ]; then
        install -m 600 -o "$ADMIN_USER" -g "$ADMIN_USER" /root/.ssh/authorized_keys \
            "$home/.ssh/authorized_keys"
    fi
    echo "$ADMIN_USER ALL=(ALL) NOPASSWD: ALL" > "/etc/sudoers.d/$ADMIN_USER"
    chmod 440 "/etc/sudoers.d/$ADMIN_USER"
    visudo -cf "/etc/sudoers.d/$ADMIN_USER" > /dev/null

    echo "== jankis runs the app: cannot log in, has no special rights"
    id jankis &> /dev/null ||
        useradd --system --create-home --home-dir "$DATA" --shell /usr/sbin/nologin jankis
    chmod 750 "$DATA"
}

# --- 2. Tailscale: private network for SSH, public address via Funnel --------------------

join_tailnet() {
    if ! command -v tailscale > /dev/null; then
        echo "== Tailscale from its official package source, signed with their key"
        # shellcheck source=/dev/null
        . /etc/os-release # VERSION_CODENAME, e.g. "resolute" for Ubuntu 26.04
        local source="https://pkgs.tailscale.com/stable/ubuntu/${VERSION_CODENAME}"
        install -d -m 755 /usr/share/keyrings
        curl -fsSL "$source.noarmor.gpg" -o /usr/share/keyrings/tailscale-archive-keyring.gpg
        curl -fsSL "$source.tailscale-keyring.list" -o /etc/apt/sources.list.d/tailscale.list
        apt-get update -q
        apt-get -yq install tailscale
        systemctl enable --now tailscaled
        # Ubuntu's own updates do not cover this package source.
        tailscale set --auto-update
    fi
    if ! tailscale status --peers=false &> /dev/null; then
        echo "== Join your tailnet: open the link below and log in with your Tailscale account"
        tailscale up --hostname="$HOST_NAME" --timeout=10m < /dev/null
        echo
        echo ">> In the Tailscale admin console (Machines > $HOST_NAME > ...), choose"
        echo "   'Disable key expiry'. Otherwise the server drops out after 180 days."
    fi
    local host
    host=$(public_host)
    echo "== In your tailnet as $host"
    # A taken name gets a suffix (jankis-1); every ssh command printed later would then reach
    # the other device, maybe an older Jankis server.
    if [[ "$host" != "$HOST_NAME".* ]]; then
        wait_for_you "Tailscale named this server ${host%%.*}, not $HOST_NAME (name taken)." \
            "Set HOST_NAME=${host%%.*} in $SETUP_CONF, or remove the other device in the" \
            "Tailscale admin console and rename this one there. Then run again."
    fi
}

# The server's full name in the tailnet, e.g. jankis.tail1234.ts.net.
public_host() {
    tailscale status --json |
        python3 -c 'import json, sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'
}

# --- 3. SSH: key only, admin only, over the tailnet only -----------------------------------

# Firewall rules that allow SSH from anywhere but the tailnet (by port or by app name).
public_ssh_rules() {
    ufw status | grep -E '^(22|OpenSSH|ssh)\b' | grep -v 'on tailscale0' || true
}

lock_ssh() {
    local undo_timer="$UNDO_UNIT.timer"
    if systemctl is-active --quiet "$undo_timer"; then
        if [ "$ACTION" != "confirm" ]; then
            wait_for_you "Test a NEW login from your computer:" \
                "ssh $ADMIN_USER@$HOST_NAME sudo true" \
                "If it works, run this script again with 'confirm' (see the top of the script)." \
                "Without it, the SSH lock is undone automatically after 5 minutes."
        fi
        systemctl stop "$undo_timer"
        echo "== SSH lock confirmed"
        return
    fi
    if [ -f /etc/ssh/sshd_config.d/00-jankis.conf ] &&
        ufw status | grep "on tailscale0" > /dev/null &&
        [ -z "$(public_ssh_rules)" ]; then
        echo "== SSH is locked: key only, $ADMIN_USER only, over the tailnet only"
        return
    fi

    echo "== Safety net: everything below is undone in 5 minutes, unless you confirm"
    systemd-run --quiet --collect --on-active=5min --unit="$UNDO_UNIT" /bin/sh -c \
        "rm -f /etc/ssh/sshd_config.d/00-jankis.conf; systemctl reload ssh; ufw --force disable"

    echo "== SSH: keys only, $ADMIN_USER only"
    # 00: the first value counts, so this wins over the provider's settings.
    cat > /etc/ssh/sshd_config.d/00-jankis.conf << CONF
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowUsers $ADMIN_USER
MaxAuthTries 3
X11Forwarding no
CONF
    sshd -t
    systemctl reload ssh

    echo "== Firewall: nothing open from outside; SSH only through the Tailscale interface"
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow in on tailscale0 to any port 22 proto tcp
    # Provider images often allow SSH by its app name ("OpenSSH") instead of the port.
    local rule
    for rule in 22/tcp 22 OpenSSH ssh; do
        ufw delete allow "$rule" &> /dev/null || true
        ufw delete limit "$rule" &> /dev/null || true
    done
    ufw --force enable
    if [ -n "$(public_ssh_rules)" ]; then
        echo ">> Still open for SSH outside the tailnet; delete these rules by hand"
        echo "   (ufw status numbered, then ufw delete NUMBER) and run the script again:"
        public_ssh_rules
    fi

    wait_for_you "Test a NEW login over Tailscale from your computer:" \
        "ssh $ADMIN_USER@$HOST_NAME sudo true" \
        "If it works, within 5 minutes:" \
        "ssh $ADMIN_USER@$HOST_NAME 'sudo bash -s -- confirm' < deploy/setup.sh"
}

# --- 4. Code -------------------------------------------------------------------------------

install_code() {
    echo "== uv $UV_VERSION from Astral's GitHub releases, checked against its checksum"
    if [ "$(uv --version 2> /dev/null | awk '{print $2}')" != "$UV_VERSION" ]; then
        local archive
        archive="uv-$(uname -m)-unknown-linux-gnu"
        local url="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$archive.tar.gz"
        local tmp
        tmp=$(mktemp -d)
        curl -fsSL "$url" -o "$tmp/uv.tar.gz"
        echo "$(curl -fsSL "$url.sha256" | awk '{print $1}')  $tmp/uv.tar.gz" |
            sha256sum --check --quiet
        tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
        install -m 755 "$tmp/$archive/uv" "$tmp/$archive/uvx" /usr/local/bin/
        rm -rf "$tmp"
    fi

    echo "== Code from $CODE_REPO"
    [ -d "$CODE/.git" ] || git clone --quiet "$CODE_REPO" "$CODE" < /dev/null
    (cd "$CODE" && uv sync --frozen --no-dev --quiet)
}

# --- 5. Vault ------------------------------------------------------------------------------

set_up_vault() {
    echo "== Deploy key for the vault (no passphrase: the backup runs unattended)"
    as_jankis install -d -m 700 "$DATA/.ssh"
    [ -f "$VAULT_KEY" ] ||
        as_jankis ssh-keygen -q -t ed25519 -N "" -C "jankis server, vault only" -f "$VAULT_KEY"
    as_jankis tee "$DATA/.ssh/config" > /dev/null << CONF
Host github.com
  IdentityFile $VAULT_KEY
  IdentitiesOnly yes
CONF

    echo "== GitHub's host key, checked against the fingerprints GitHub publishes over HTTPS"
    local published scanned fingerprint
    published=$(curl -fsSL https://api.github.com/meta | python3 -c \
        'import json, sys; print("\n".join(json.load(sys.stdin)["ssh_key_fingerprints"].values()))')
    scanned=$(ssh-keyscan -t ed25519 github.com 2> /dev/null < /dev/null)
    fingerprint=$(echo "$scanned" | ssh-keygen -lf - | awk '{print $2}' | sed 's/^SHA256://')
    if ! grep -qxF "$fingerprint" <<< "$published"; then
        echo "GitHub's host key does not match the published fingerprints. Stopped."
        exit 1
    fi
    echo "$scanned" | as_jankis tee "$DATA/.ssh/known_hosts" > /dev/null

    if [ ! -d "$VAULT/.git" ]; then
        echo "== Clone the vault from $VAULT_REPO"
        if ! as_jankis git clone --quiet "$VAULT_REPO" "$VAULT" < /dev/null 2> /dev/null; then
            wait_for_you "No access to the vault repo $VAULT_REPO yet." \
                "Not created yet? On GitHub: a new private repository at that address, left" \
                "empty (no README, .gitignore or license)." \
                "Then in the repo: Settings > Deploy keys > Add deploy key, paste this key" \
                "and tick 'Allow write access' (the backup pushes with it):" \
                "$(cat "$VAULT_KEY.pub")" \
                "Then run again."
        fi
        # Backup commits are made by the server; a made-up address keeps them apart.
        as_jankis git -C "$VAULT" config user.name "Jankis Server"
        as_jankis git -C "$VAULT" config user.email "jankis@localhost"
    fi

    if ! as_jankis git -C "$VAULT" rev-parse --verify --quiet HEAD > /dev/null; then
        echo "== The vault repo is empty: start it from the template"
        as_jankis git -C "$VAULT" symbolic-ref HEAD refs/heads/main
        # Quiet: its advice to edit a .env is for local mode; here the next steps do that.
        as_jankis "$CODE/.venv/bin/jankis" init "$VAULT" > /dev/null
        as_jankis git -C "$VAULT" add --all
        as_jankis git -C "$VAULT" commit --quiet \
            -m "chore: Start the vault from the Jankis template"
        as_jankis git -C "$VAULT" push --quiet origin HEAD < /dev/null
    fi
    local notes
    notes=$(as_jankis git -C "$VAULT" ls-files '*.md' | wc -l)
    echo "== Vault ready in $VAULT: $notes Markdown files, last change" \
        "$(as_jankis git -C "$VAULT" log -1 --format=%cs)"
}

# --- 6. App settings, service and backup timer ---------------------------------------------

write_app_settings() {
    chgrp jankis /etc/jankis
    chmod 750 /etc/jankis
    # Declared first, so a failing public_host stops the script instead of an empty address.
    local public_url
    public_url="https://$(public_host)"
    if [ ! -f "$ENV_FILE" ]; then
        (
            umask 027
            cat > "$ENV_FILE" << CONF
MODE=server
PORT=8000
VAULT_PATH=$VAULT
STALE_AFTER_DAYS=180
GIT_BACKUP=on
PUBLIC_URL=$public_url
GITHUB_CLIENT_ID=CHANGE_ME
GITHUB_CLIENT_SECRET=CHANGE_ME
OWNER_GITHUB_ID=CHANGE_ME
ALLOWED_CLIENTS=CHANGE_ME
JWT_SIGNING_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(48))")
CONF
        )
        chown root:jankis "$ENV_FILE"
    fi
    local missing
    missing=$(placeholders "$ENV_FILE")
    if [ -n "$missing" ]; then
        wait_for_you "Create a GitHub OAuth App:" \
            "GitHub > Settings > Developer settings > OAuth Apps > New OAuth App" \
            "Homepage URL: $public_url" \
            "Redirect URI (older forms: Authorization callback URL): $public_url/auth/callback" \
            "Keep the other options as they are." \
            "Then fill in $missing (docs/server.md explains each) and run again." \
            "Edit with: sudoedit $ENV_FILE"
    fi
}

start_service() {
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
    sleep 3
}

# --- 7. Public address and check -----------------------------------------------------------

open_public_address() {
    # Funnel makes the port public, so first make sure Jankis is the one answering there.
    local port status
    port=$(grep -E '^PORT=' "$ENV_FILE" | cut -d= -f2)
    port=${port:-8000}
    status=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/mcp" || true)
    if [ "$status" != "401" ]; then
        echo "Jankis does not answer on 127.0.0.1:$port with a login request (got: $status)."
        echo "Funnel stays off. See: journalctl -u jankis -n 50"
        exit 1
    fi
    echo "== Public address via Tailscale Funnel (if it is off in your tailnet, it shows a link)"
    tailscale funnel --bg "$port" < /dev/null
    # The first start still has to fetch the HTTPS certificate, which can take a minute.
    local url
    url="https://$(public_host)/mcp"
    for _ in $(seq 12); do
        status=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$url" || true)
        [ "$status" = "401" ] && return
        sleep 5
    done
}

check_installation() {
    echo "== Check, as the service user with the service's settings"
    systemd-run --quiet --pipe --wait --collect --uid=jankis --gid=jankis \
        --property=EnvironmentFile="$ENV_FILE" --working-directory=/ \
        --setenv=GIT_CONFIG_GLOBAL=/dev/null "$CODE/.venv/bin/jankis" check < /dev/null
    echo
    echo "Jankis is ready: https://$(public_host)/mcp"
    echo "Connect your apps and give them the personal instructions: docs/clients.md"
    # Tailscale names an expiry date only while key expiry is on; without peers, only this server's.
    if tailscale status --json --peers=false | grep '"KeyExpiry"' > /dev/null; then
        echo ">> Still to do: Tailscale admin console > Machines > $HOST_NAME > ... >" \
            "Disable key expiry. Otherwise the server drops out of your tailnet after 180 days."
    fi
}

[ "$(id -u)" -eq 0 ] || { echo "Run it as root (or with sudo)."; exit 1; }
read_settings
prepare_system
join_tailnet
lock_ssh
install_code
set_up_vault
write_app_settings
start_service
open_public_address
check_installation
