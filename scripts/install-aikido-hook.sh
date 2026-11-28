#!/bin/sh
# Enable the repo pre-commit hook. The aikido-local-scanner binary is installed by each dev
# following https://help.aikido.dev (no curl | bash from this repo).
set -e
REPO_ROOT="$(git rev-parse --show-toplevel)"
chmod +x "${REPO_ROOT}/.githooks/pre-commit"
git -C "${REPO_ROOT}" config --local core.hooksPath .githooks
echo "Repo pre-commit hook enabled via .githooks/pre-commit."
[ -x "${HOME}/.local/bin/aikido-local-scanner" ] || echo "aikido-local-scanner missing: install it per https://help.aikido.dev (Secrets pre-commit hook)." >&2
