"""The second half of update.sh. A reader hangs on the panel all the time."""

import base64
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

FOLDER, NAME = Path(sys.argv[1]), sys.argv[2]
CODE, TOKEN = FOLDER / "code" / "stillpanel", json.loads((FOLDER / "token").read_text())
failed = False


def check(name, ok, detail=""):
    """Tell one result."""
    global failed
    failed = failed or not ok
    print("ok  " if ok else "BAD ", name, "" if ok else detail, flush=True)


def post(path, data):
    """Ask as a reader does."""
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN["url"] + path, json.dumps(data).encode(), {"Content-Type": "application/json"}), timeout=40) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as err:
        return err.code, None


INSIDE = """
import asyncio, aiohttp, json, sys
async def main():
    ask = json.loads(sys.argv[1])
    async with aiohttp.ClientSession() as http, http.ws_connect("http://127.0.0.1:8123/api/websocket", max_msg_size=0) as ws:
        await ws.receive_json(); await ws.send_json({"type": "auth", "access_token": sys.stdin.read()}); await ws.receive_json()
        out = []
        for i, one in enumerate(ask, 1):
            await ws.send_json({"id": i, **one}); out.append(await ws.receive_json())
        print(json.dumps(out))
asyncio.run(main())
"""


def admin(*asked):
    """Send commands as the editor does. Returns their answers."""
    done = subprocess.run(["docker", "exec", "-i", NAME, "python3", "-c", INSIDE, json.dumps(asked)], input=TOKEN["access_token"], capture_output=True, text=True, check=True)
    return [one.get("result") if one["success"] else one["error"] for one in json.loads(done.stdout)]


def started():
    """Return since when the container and Home Assistant in it run."""
    return subprocess.run(["docker", "exec", NAME, "sh", "-c", "pgrep -f 'homeassistant --config|python3 -m homeassistant' | head -1; cat /proc/1/stat | cut -d' ' -f22"], capture_output=True, text=True, check=True).stdout


def release(version, change=None):
    """Replace the folder as the Marketplace does: away with the old one, then the new files."""
    new = FOLDER / "new"
    shutil.copytree(CODE, new)
    for name in ("manifest.json", "const.py"):
        file = new / name
        file.write_text(file.read_text().replace(json.loads((CODE / "manifest.json").read_text())["version"], version))
    if change:
        file = new / change[0]
        file.write_text(file.read_text().replace(change[1], change[2]))
    for old in sorted(CODE.rglob("*"), reverse=True):
        old.rmdir() if old.is_dir() else old.unlink()
    time.sleep(2)
    shutil.copytree(new, CODE, dirs_exist_ok=True, copy_function=shutil.copyfile)
    shutil.rmtree(new)


def editor():
    """Return the address of the editor in the sidebar, and what is there."""
    page = admin({"type": "get_panels"})[0]["stillpanel"]["config"]["_panel_custom"]["module_url"]
    with urllib.request.urlopen(TOKEN["url"] + page, timeout=10) as answer:
        return page, answer.read().decode()


def until(version, seconds=100, but=None):
    """Wait for a version, or for another build of it than but. Returns how long it took, and what the reader heard meanwhile."""
    begin, heard = time.time(), set()
    while time.time() - begin < seconds:
        heard.add(post("/api/stillpanel/page", {**reader, "have": 0})[0])
        now = admin({"type": "stillpanel/version"})[0]
        if now.get("version") == version and now["build"] != but:
            return time.time() - begin, heard
        time.sleep(1)
    return None, heard


made = admin({"type": "stillpanel/package", "name": "Hall", "model": "623", "host": "192.168.1.10"})[0]
panel, settings = made["panel"], zipfile.ZipFile(io.BytesIO(base64.b64decode(made["zip"]))).read("applications/stillpanel/stillpanel.cfg").decode()
reader = {"panel": panel["id"], "key": re.search(r"^key = (\w+)$", settings, re.M)[1], "format": "frame", "width": 758, "height": 1024}
check("a reader is connected", post("/api/stillpanel/page", {**reader, "have": 0})[0] == 200)
was, first = started(), admin({"type": "stillpanel/version"})[0]["version"]

release("0.1.7", ("frontend/app.js", "Dashboard editor", "Dashboard editor 7"))
took, heard = until("0.1.7")
check("a new version is taken over by itself", took is not None, first)
check("Home Assistant was not restarted", started() == was)
check("the reader is never told that it was removed", heard <= {200, 503}, heard)
print(f"     after {took or 0:.0f} s")
check("the reader and its page are still there", post("/api/stillpanel/page", {**reader, "have": 0})[0] == 200 and admin({"type": "stillpanel/get"})[0]["panels"][0]["id"] == panel["id"])
first_page, text = editor()
check("the sidebar opens the new editor at a new address", "0.1.7" in first_page and "Dashboard editor 7" in text, first_page)
states = [one for one in admin({"type": "get_states"})[0] if one["entity_id"].startswith(("binary_sensor.hall", "select.hall", "button.hall"))]
check("its entities are there once", len(states) == 3 and "unavailable" not in {one["state"] for one in states}, states)

release("0.1.8", ("hub.py", "from __future__ import annotations", "from __future__ import annotations\nimport something_that_is_not_there"))
time.sleep(75)
now, issues = admin({"type": "stillpanel/version"}, {"type": "repairs/list_issues"})
check("a broken version is not taken over, the old one goes on", now["version"] == "0.1.7" and post("/api/stillpanel/page", {**reader, "have": 0})[0] == 200, now)
check("and Home Assistant says so", any(one["domain"] == "stillpanel" for one in issues["issues"]), issues)

release("0.1.9", ("hub.py", "import something_that_is_not_there", ""))
took, _ = until("0.1.9")
check("the repaired version is taken over", took is not None)
check("the notice is gone", not any(one["domain"] == "stillpanel" for one in admin({"type": "repairs/list_issues"})[0]["issues"]))

page, build = editor()[0], admin({"type": "stillpanel/version"})[0]["build"]
release("0.1.9", ("frontend/app.js", "Dashboard editor 7", "Dashboard editor 8"))
took, _ = until("0.1.9", but=build)
check("other files under the same version are taken over too, as from the branch develop", took is not None)
check("and the editor has a new address again", editor()[0] != page and "Dashboard editor 8" in editor()[1])
sys.exit(failed)
