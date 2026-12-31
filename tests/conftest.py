"""Settings of the tests with Home Assistant (tests/test_integration.py)."""

import pytest


@pytest.fixture(autouse=True)
def _custom(request):
    """Let Home Assistant load the integration from custom_components."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")
