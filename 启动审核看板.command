#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec python3 scripts/dashboard.py --live --port 8778 --open
