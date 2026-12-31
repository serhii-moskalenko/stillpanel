#!/bin/sh
# Puts a newer version into a running Home Assistant, as the Marketplace does, and looks whether it is taken over without a restart.
# Usage: tests/live/update.sh <NEW empty folder> [port]
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd); folder=$1; port=${2:-18130}
mkdir -p "$folder/code"
cp -R "$here/custom_components/." "$folder/code/"
CODE="$folder/code" sh "$here/tests/live/start.sh" "$folder" "$port"
python3 "$here/tests/live/update.py" "$folder" "stillpanel-test-$port"
