#!/usr/bin/env bash
# Update Jankis on the server to the newest code on GitHub and restart it.
# Push first, then run from your computer:  ssh ops@jankis 'sudo bash -s' < deploy/update.sh
set -euo pipefail

export UV_PYTHON_INSTALL_DIR="/opt/uv-python"
cd /opt/jankis

before=$(git rev-parse HEAD)
git pull --ff-only --quiet < /dev/null
uv sync --frozen --no-dev --quiet
systemctl restart jankis
sleep 3
echo "Service: $(systemctl is-active jankis)"
git log -1 --format="Running: %h %s"

echo "== Check, as the service user with the service's settings"
systemd-run --quiet --pipe --wait --collect --uid=jankis --gid=jankis \
    --property=EnvironmentFile=/etc/jankis/jankis.env --working-directory=/ \
    --setenv=GIT_CONFIG_GLOBAL=/dev/null /opt/jankis/.venv/bin/jankis check < /dev/null

# The vault belongs to the user: an update only says that there is something to take over.
if ! git diff --quiet "$before" HEAD -- src/jankis/vault_template; then
    echo ">> The start files for a vault changed. See docs/server.md, \"Start files\"."
fi
