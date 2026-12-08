#!/usr/bin/env bash
# Install the Sourcemeta JSON Schema CLI, pinned by version and checksum.
#
# License note: the CLI is AGPL-3.0. It is approved for CI-only use here:
# run unmodified, never linked, distributed, or offered as a service.
#
# To bump: update VERSION and SHA256 below. Take the hash for the
# linux-x86_64 zip from CHECKSUMS.txt on the release page:
#   https://github.com/sourcemeta/jsonschema/releases/tag/v<VERSION>
#
# Usage: scripts/install-jsonschema.sh [install-dir]
#   Installs to <install-dir>/bin/jsonschema
#   (default: ${RUNNER_TEMP:-.tools}/jsonschema).
#   On GitHub Actions, the bin dir is added to GITHUB_PATH.
set -euo pipefail

VERSION="17.3.3"
SHA256="2b2f91d5b429ee8f440d11c0413a24d6acc1406d209989fb618e39f4ff1157ed"
ASSET="jsonschema-${VERSION}-linux-x86_64.zip"
URL="https://github.com/sourcemeta/jsonschema/releases/download/v${VERSION}/${ASSET}"

if [[ "$(uname -s)-$(uname -m)" != "Linux-x86_64" ]]; then
  echo "error: only Linux x86_64 is pinned; install jsonschema ${VERSION} manually" >&2
  exit 1
fi

INSTALL_DIR="${1:-${RUNNER_TEMP:-.tools}/jsonschema}"
BIN="${INSTALL_DIR}/bin/jsonschema"

if [[ -x "${BIN}" ]] && "${BIN}" version 2>/dev/null | grep -qx "${VERSION}"; then
  echo "jsonschema ${VERSION} already installed at ${BIN}"
else
  TMP="$(mktemp -d)"
  trap 'rm -rf "${TMP}"' EXIT
  curl --retry 5 --location --fail --silent --show-error \
    --output "${TMP}/${ASSET}" "${URL}"
  echo "${SHA256}  ${TMP}/${ASSET}" | sha256sum --check --strict -
  unzip -q "${TMP}/${ASSET}" -d "${TMP}/extract"
  mkdir -p "${INSTALL_DIR}/bin"
  install -m 0755 "$(find "${TMP}/extract" -type f -name jsonschema -path '*/bin/*' | head -n 1)" "${BIN}"
  echo "installed jsonschema ${VERSION} at ${BIN}"
fi

if [[ -n "${GITHUB_PATH:-}" ]]; then
  echo "$(cd "${INSTALL_DIR}/bin" && pwd)" >> "${GITHUB_PATH}"
fi
