"""What a reader talks to: pairing, its page and its touches (PROTOCOL.md). Only from the home network."""

from __future__ import annotations

import base64
import io
from ipaddress import ip_address
import json
from pathlib import Path
from typing import Any
import zipfile

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import is_cloud_connection
from homeassistant.util.network import is_local

from . import draw
from .const import DOMAIN, READER_PAGE
from .hub import Hub, HubError, hashed
from .session import Gone

HERE = Path(__file__).parent
MOST = 4000
"""The longest question of a reader, bytes."""


def running(hass: HomeAssistant) -> Hub | None:
    """Return the hub while the integration runs."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def _from_home(request: web.Request) -> bool:
    """Tell whether a question comes from the home network itself."""
    try:
        return not is_cloud_connection(request.app[KEY_HASS]) and bool(request.remote) and is_local(ip_address(request.remote))
    except ValueError:
        return False


async def _question(request: web.Request) -> dict[str, Any]:
    """Read the JSON of a reader."""
    if not _from_home(request):
        raise web.HTTPForbidden
    body = b""
    while len(body) <= MOST and (piece := await request.content.read(MOST + 1 - len(body))):
        body += piece
    if len(body) > MOST:
        raise web.HTTPRequestEntityTooLarge(max_size=MOST, actual_size=len(body))
    try:
        raw = json.loads(body)
    except ValueError as err:
        raise web.HTTPBadRequest from err
    if not isinstance(raw, dict):
        raise web.HTTPBadRequest
    return raw


class HelloView(HomeAssistantView):
    """A reader that is not connected yet asks for a code."""

    url = "/api/stillpanel/hello"
    name = "api:stillpanel:hello"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Answer {"code"} while it waits, {"panel"} once it is connected, and {"key"} when it brought none."""
        raw = await _question(request)
        if (hub := running(request.app[KEY_HASS])) is None:
            raise web.HTTPServiceUnavailable
        try:
            return self.json(hub.hello(raw, request.remote or ""))
        except HubError as err:
            raise (web.HTTPTooManyRequests if str(err) == "busy" else web.HTTPBadRequest) from err


class PageView(HomeAssistantView):
    """A connected reader asks for its page, or says what was touched."""

    url = "/api/stillpanel/page"
    name = "api:stillpanel:page"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Answer when the page changed, at the latest after 25 seconds."""
        raw = await _question(request)
        if (hub := running(request.app[KEY_HASS])) is None:
            raise web.HTTPServiceUnavailable
        panel_id, key = raw.get("panel"), raw.get("key")
        session = hub.allowed(panel_id, key) if isinstance(panel_id, str) and isinstance(key, str) else None
        if session is None:
            raise web.HTTPGone
        try:
            await hub.heard(session, raw, panel_id)
        except HubError as err:
            raise web.HTTPBadRequest from err
        have, touch = raw.get("have"), raw.get("touch")
        try:
            answer = await session.answer(have if type(have) is int else 0, touch if isinstance(touch, str) else None, hashed(key), raw.get("now") is True)
        except Gone as err:
            raise web.HTTPGone from err
        coded = await hub.hass.async_add_executor_job(frame if raw.get("format") == "frame" else _as_json, answer)
        if hub.allowed(panel_id, key) is None:
            raise web.HTTPGone
        if isinstance(coded, bytes):
            return web.Response(body=coded, content_type="application/octet-stream")
        return web.Response(text=coded, content_type="application/json", headers={"Cache-Control": "no-store"})


def _as_json(answer: dict[str, Any]) -> str:
    """The answer for a browser: pictures as PNG in base64."""
    areas = answer["areas"]
    return json.dumps(
        {
            **answer,
            "areas": None if areas is None else [[a.id, a.x, a.y, a.w, a.h, a.r, int(a.press)] for a in areas],
            "parts": [[x, y, w, h, base64.b64encode(draw.png(image)).decode()] for x, y, w, h, image in answer["parts"]],
        },
        separators=(",", ":"),
    )


def frame(answer: dict[str, Any]) -> bytes:
    """The answer for an app in C: lines of text, an empty line, then the packed pictures."""
    lines = ["stillpanel 1", f"seq {answer['seq']}", "light {} {}".format(*answer["light"]), f"refresh {'full' if answer['full'] else 'part'}"]
    if answer.get("replaced"):
        lines.append("replaced")
    if answer["areas"] is not None:
        lines.append(f"areas {len(answer['areas'])}")
        lines += [f"area {a.id} {a.x} {a.y} {a.w} {a.h} {a.r} {int(a.press)}" for a in answer["areas"]]
    packed = [(x, y, w, h, draw.packed(image)) for x, y, w, h, image in answer["parts"]]
    lines += [f"part {x} {y} {w} {h} {len(data)}" for x, y, w, h, data in packed]
    return ("\n".join(lines) + "\n\n").encode() + b"".join(part[4] for part in packed)


class ReaderView(HomeAssistantView):
    """The page that a browser opens to become a panel."""

    url = READER_PAGE
    name = "stillpanel:reader"
    requires_auth = False

    async def get(self, request: web.Request) -> web.FileResponse:
        """Return the page. It holds nothing of the home."""
        return web.FileResponse(HERE / "frontend" / "reader.html", headers={"Cache-Control": "no-cache"})


def package(host: str, port: int, panel: str, key: str) -> bytes:
    """Return the ZIP for a PocketBook: the app and the settings of this home."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(HERE / "reader" / "stillpanel.app", "applications/stillpanel.app")
        archive.write(HERE / "reader" / "stillpanel.bin", "applications/stillpanel/stillpanel.bin")
        archive.writestr("applications/stillpanel/stillpanel.cfg", f"# Stillpanel: the address of Home Assistant and the key of this reader. Keep it private.\nhost = {host}\nport = {port}\npanel = {panel}\nkey = {key}\n")
    return out.getvalue()
