#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] || { echo 'Instance configuration missing'; exit 1; }
# Use the same environment-sanitized Compose invocation as recovery export.
PYTHONPATH=scripts exec python3 -c 'from recovery_bundle import fresh_snapshot; print("Verified SQLite snapshot: " + fresh_snapshot())'
