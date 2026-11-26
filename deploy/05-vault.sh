#!/usr/bin/env bash
# Server setup, part 5: the vault on the server, with a deploy key that opens only this one repo.
# Run it twice:  ssh ops@jankis 'sudo bash -s' < deploy/05-vault.sh
#   1st run: creates the key and prints its public part. Add it on GitHub: vault repo >
#            Settings > Deploy keys > Add deploy key, with "Allow write access" (for the backup).
#   2nd run: clones the vault.
set -euo pipefail

REPO="git@github.com:lbergold-dev/jankis-vault.git"
VAULT="/var/lib/jankis/vault"
KEY="/var/lib/jankis/.ssh/id_ed25519_vault"
as_jankis() { sudo -u jankis -H "$@"; }

echo "== Deploy key (no passphrase: the backup runs unattended)"
as_jankis install -d -m 700 /var/lib/jankis/.ssh
[ -f "$KEY" ] || as_jankis ssh-keygen -q -t ed25519 -N "" -C "jankis server, vault only" -f "$KEY"
as_jankis tee /var/lib/jankis/.ssh/config > /dev/null <<CONF
Host github.com
  IdentityFile $KEY
  IdentitiesOnly yes
CONF

echo "== GitHub's host key, checked against the fingerprints GitHub publishes over HTTPS"
published=$(curl -fsSL https://api.github.com/meta |
    python3 -c 'import json, sys; print("\n".join(json.load(sys.stdin)["ssh_key_fingerprints"].values()))')
scanned=$(ssh-keyscan -t ed25519 github.com 2> /dev/null < /dev/null)
fingerprint=$(echo "$scanned" | ssh-keygen -lf - | awk '{print $2}' | sed 's/^SHA256://')
if ! grep -qxF "$fingerprint" <<< "$published"; then
    echo "GitHub's host key does not match the published fingerprints. Stopped."
    exit 1
fi
echo "$scanned" | as_jankis tee /var/lib/jankis/.ssh/known_hosts > /dev/null
echo "GitHub verified: SHA256:$fingerprint"

if [ -d "$VAULT/.git" ]; then
    echo "== Vault is already cloned in $VAULT"
    exit 0
fi

echo "== Clone the vault"
if ! as_jankis git clone --quiet "$REPO" "$VAULT" < /dev/null 2> /dev/null; then
    echo "No access yet. Add this public key as a deploy key with write access, then run again:"
    cat "$KEY.pub"
    exit 0
fi
# Backup commits are made by the server; a made-up address keeps them apart from the owner's.
as_jankis git -C "$VAULT" config user.name "Jankis Server"
as_jankis git -C "$VAULT" config user.email "jankis@localhost"
echo "Cloned to $VAULT"
