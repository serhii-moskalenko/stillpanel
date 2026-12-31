#!/bin/sh
# Runs the tests of the drawing in the Home Assistant image; they do not need the rest of Home Assistant.
cd "$(dirname "$0")/.."
exec docker run --rm -v "$PWD:/w:ro" -w /w -e PYTHONDONTWRITEBYTECODE=1 -e PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 stillpanel-tests python3 -m pytest tests/test_cards.py -p no:cacheprovider -p xdist -o asyncio_mode= -n 5 --no-header "$@"
