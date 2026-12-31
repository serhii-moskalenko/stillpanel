#!/bin/sh
# Runs the tests of the integration in the Home Assistant image.
cd "$(dirname "$0")/.."
exec docker run --rm -v "$PWD:/w:ro" -w /w -e PYTHONDONTWRITEBYTECODE=1 stillpanel-tests python3 -c "
import sys, homeassistant, pytest  # Home Assistant first: it prepares httpx for its test tools
sys.exit(pytest.main(['tests/test_integration.py', 'tests/test_review.py', 'tests/test_pages.py', 'tests/test_code.py', '-p', 'no:cacheprovider', '--no-header', '-n', '6', '--show-capture=no', '-W', 'ignore', *sys.argv[1:]]))" "$@"
