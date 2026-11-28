#!/bin/sh
set -e

REPO_ROOT="$(git rev-parse --show-toplevel)"
AIKIDO_BIN="${HOME}/.local/bin/aikido-local-scanner"
INSTALLER_URL="https://raw.githubusercontent.com/AikidoSec/pre-commit/6cc79e039ee78b206520f143d618a44665c904b3/installation-samples/install-global/install-aikido-hook.sh"

chmod +x "${REPO_ROOT}/.githooks/pre-commit"
git -C "${REPO_ROOT}" config --local core.hooksPath .githooks

if [ ! -x "${AIKIDO_BIN}" ]; then
  echo "Installing aikido-local-scanner to ${AIKIDO_BIN}..."
  curl -fsSL "${INSTALLER_URL}" | bash -s -- --download-only
else
  echo "aikido-local-scanner already installed at ${AIKIDO_BIN}."
fi

echo "Repo pre-commit hook enabled via .githooks/pre-commit."
