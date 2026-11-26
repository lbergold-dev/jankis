#!/usr/bin/env bash
# Update Jankis on the server to the newest code on GitHub and restart it.
# Push first, then run from your computer:  ssh ops@jankis 'sudo bash -s' < deploy/update.sh
set -euo pipefail

export UV_PYTHON_INSTALL_DIR="/opt/uv-python"
cd /opt/jankis

git pull --ff-only --quiet < /dev/null
uv sync --frozen --no-dev --quiet
systemctl restart jankis
sleep 3
echo "Service: $(systemctl is-active jankis)"
git log -1 --format="Running: %h %s"
