#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec python3 -IB scripts/lib/setup_wizard.py "$@"
