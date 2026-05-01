#!/usr/bin/env bash
# Install third-party scientific tools the platform depends on.
# These are NOT vendored in the repo — each has its own license.
#
# Usage: bash scripts/install-tools.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOOLS="$ROOT/tools"
mkdir -p "$TOOLS"

echo "==> Installing into $TOOLS"

# --- REINVENT4 (Apache 2.0) — molecular generator ---
if [ ! -d "$ROOT/reinvent4" ]; then
  echo "==> Cloning REINVENT4 (AstraZeneca, Apache 2.0)"
  git clone --depth 1 https://github.com/MolecularAI/REINVENT4.git "$ROOT/reinvent4"
  echo "    Run: cd reinvent4 && python install.py    (creates conda env)"
else
  echo "==> reinvent4/ already exists, skipping"
fi

# --- p2rank (MIT) — binding-pocket prediction ---
P2RANK_VERSION="2.5.1"
if [ ! -d "$TOOLS/p2rank_${P2RANK_VERSION}" ]; then
  echo "==> Downloading p2rank ${P2RANK_VERSION} (MIT)"
  curl -fsSL -o /tmp/p2rank.tar.gz \
    "https://github.com/rdk/p2rank/releases/download/${P2RANK_VERSION}/p2rank_${P2RANK_VERSION}.tar.gz"
  tar -xzf /tmp/p2rank.tar.gz -C "$TOOLS"
  rm /tmp/p2rank.tar.gz
else
  echo "==> p2rank already installed, skipping"
fi

# --- ADFRsuite (custom academic license — manual install) ---
if [ ! -d "$TOOLS/adfr" ]; then
  cat <<'NOTE'

==> ADFRsuite is NOT auto-installed.
    License is academic / non-commercial. You must accept the EULA.

    1. Visit: https://ccsb.scripps.edu/adfr/downloads/
    2. Download the macOS or Linux tarball
    3. Extract to:  tools/adfr/
    4. Re-run this script to verify

NOTE
else
  echo "==> ADFRsuite found at tools/adfr/"
fi

echo ""
echo "==> Done. Next steps:"
echo "    cd reinvent4 && python install.py"
echo "    pip install -e backend"
echo "    cd frontend && npm install"
