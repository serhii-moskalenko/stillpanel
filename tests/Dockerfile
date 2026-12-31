# Home Assistant with the tools of its own tests, for tests/test_integration.py
# The newest version its test tools exist for; the live test in tests/live runs with a newer one.
ARG HA=2026.10.4
ARG TOOLS=0.13.375
FROM ghcr.io/home-assistant/home-assistant:${HA}
ARG TOOLS
RUN pip install --no-cache-dir -q --no-deps pytest-homeassistant-custom-component==${TOOLS} && pip install --no-cache-dir -q pytest pytest-asyncio pytest-socket pytest-timeout pytest-unordered pytest-freezer pytest-xdist pytest-aiohttp pytest-cov requests-mock respx syrupy freezegun paho-mqtt numpy sqlalchemy license-expression pipdeptree tqdm coverage mock-open
ENTRYPOINT []
