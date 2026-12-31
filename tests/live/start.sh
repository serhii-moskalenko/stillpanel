#!/bin/sh
# Starts a throwaway Home Assistant with a demo home for the live tests. It writes its access token to $1/token.
# Usage: tests/live/start.sh <folder for its configuration> [port]. CODE=<folder> takes the code from another custom_components folder.
# The container is stillpanel-test-<port>, so several can run side by side.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd); folder=$1; port=${2:-18130}; name=stillpanel-test-$port
docker rm -f "$name" >/dev/null 2>&1 || true
mkdir -p "$folder/config"
cat > "$folder/config/configuration.yaml" <<'Y'
default_config:
demo:
logger:
  default: warning
  logs:
    custom_components.stillpanel: debug
input_boolean:
  guests:
    name: Guests
Y
docker run -d --name "$name" -p "127.0.0.1:$port:8123" -e PYTHONDONTWRITEBYTECODE=1 -e TZ=Europe/Berlin \
  -v "$folder/config:/config" -v "${CODE:-$here/custom_components}:/config/custom_components:ro" ghcr.io/home-assistant/home-assistant:2026.12 >/dev/null
python3 "$here/tests/live/onboard.py" "http://127.0.0.1:$port" "$folder/token"
