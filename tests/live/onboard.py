"""Answers the first questions of a new Home Assistant, adds Stillpanel, a list and a calendar. Usage: onboard.py <url> <token file>"""

import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

URL, FILE = sys.argv[1], Path(sys.argv[2])


def ask(path, data=None, token="", form=False):
    """Ask Home Assistant something."""
    body = None if data is None else urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
    head = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
    if token:
        head["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(URL + path, body, head), timeout=60) as answer:
        text = answer.read()
    return json.loads(text) if text else None


for _ in range(180):
    try:
        ask("/api/onboarding")
        break
    except (OSError, ValueError):
        time.sleep(1)
CLIENT = URL + "/"
code = ask("/api/onboarding/users", {"client_id": CLIENT, "name": "Tester", "username": "tester", "password": "only-for-tests", "language": "en"})["auth_code"]
tokens = ask("/auth/token", {"client_id": CLIENT, "grant_type": "authorization_code", "code": code}, form=True)
TOKEN = tokens["access_token"]
for step in ("core_config", "analytics"):
    ask(f"/api/onboarding/{step}", {}, TOKEN)
ask("/api/onboarding/integration", {"client_id": CLIENT, "redirect_uri": CLIENT}, TOKEN)


def flow(handler, *answers):
    """Add an integration."""
    step = ask("/api/config/config_entries/flow", {"handler": handler}, TOKEN)
    for answer in answers:
        step = ask(f"/api/config/config_entries/flow/{step['flow_id']}", answer, TOKEN)
    if step["type"] != "create_entry":
        raise SystemExit(f"{handler}: {step}")


flow("local_todo", {"todo_list_name": "Shopping"})
flow("local_calendar", {"calendar_name": "Family", "import": "create_empty"})
flow("stillpanel", {})
for item in ("Apples", "Tomatoes", "Milk", "Bread"):
    ask("/api/services/todo/add_item", {"entity_id": "todo.shopping", "item": item}, TOKEN)
FILE.write_text(json.dumps({"url": URL, "client": CLIENT, **tokens}))
print("ready")
