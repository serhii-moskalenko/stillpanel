"""Runs the app against the stub library and a stand-in for the integration.

Usage: run.py <touch, page or trouble> <command to start the app>
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import zlib

from PIL import Image, ImageDraw

DATA = "/mnt/ext1/applications/stillpanel"
PART, CMD = sys.argv[1], sys.argv[2:]
KEY = "0123456789abcdef" * 4
W, H = 758, 1024
os.makedirs(DATA, exist_ok=True)
failures = []


def picture(on=False, note=0, size=(W, H)):
    """A page with a round button, a value and a list row."""
    image = Image.new("L", size, 255)
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((20, 20, 319, 119), 16, fill=0 if on else 255, outline=0, width=3)
    pen.ellipse((150, 50, 190, 90), fill=255 if on else 0)
    pen.rectangle((400, 200, 400 + note, 240), fill=90)
    pen.line((0, 700, size[0], 700), fill=128)
    return image


AREAS = [("a1", 20, 20, 300, 100, 16, 1), ("b2", 0, 300, 758, 60, 0, 0), ("c3", 300, 310, 100, 40, 0, 1)]


class Server:
    """Serves a picture; on_touch may return another. Keeps every question."""

    def __init__(self, image=None, raw=None, silent=False, on_touch=None, light=(-1, -1), hold=25, replaced=False, slow=0, areas=AREAS):
        self.image, self.raw, self.silent, self.on_touch, self.light, self.hold, self.replaced, self.slow, self.areas = image or picture(), raw, silent, on_touch, light, hold, replaced, slow, areas
        self.seq, self.full, self.sent, self.asked, self.heads = 7, False, {}, [], []
        self.news = threading.Condition()
        self.hung, self.port, self.plugs = False, 0, []
        self.open()

    def open(self):
        """Listen, also again after hang()."""
        self.socket = socket.create_server(("127.0.0.1", self.port))
        self.port = self.socket.getsockname()[1]
        threading.Thread(target=self.loop, args=(self.socket,), daemon=True).start()

    def close(self):
        """Refuse everybody."""
        self.socket.shutdown(socket.SHUT_RDWR)
        self.socket.close()

    def hang(self):
        """Do what a dead Wi-Fi does: nothing comes back, not even a refusal. A full queue drops every new connection."""
        self.hung = True
        self.close()
        full = socket.create_server(("127.0.0.1", self.port), backlog=0)
        self.plugs = [full]
        for _ in range(4):
            plug = socket.socket()
            plug.setblocking(False)
            plug.connect_ex(("127.0.0.1", self.port))
            self.plugs.append(plug)

    def back(self):
        """Work again."""
        for plug in self.plugs:
            plug.close()
        self.hung, self.plugs = False, []
        self.open()

    def show(self, image, full=False, light=None):
        """Change the page."""
        with self.news:
            self.image, self.full, self.light = image, full, light or self.light
            self.seq += 1
            self.news.notify_all()

    def loop(self, listening):
        while True:
            try:
                client, _ = listening.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(client,), daemon=True).start()

    def frame(self, have):
        old = self.sent.get(have)
        lines = ["stillpanel 1", f"seq {self.seq}", "light {} {}".format(*self.light)]
        whole = old is None or self.full
        lines.append("refresh full" if whole else "refresh part")
        if self.replaced:
            self.replaced = False
            return ("\n".join([*lines[:3], "refresh part", "replaced"]) + "\n\n").encode()
        data = b""
        if have != self.seq:
            lines += [f"areas {len(self.areas)}", *("area {} {} {} {} {} {} {}".format(*area) for area in self.areas)]
            box = (0, 0, *self.image.size) if whole else Image.frombytes("L", old.size, bytes(a ^ b for a, b in zip(old.tobytes(), self.image.tobytes()))).getbbox()
            if box:
                part = zlib.compress(self.image.crop(box).tobytes(), 6)
                lines.append(f"part {box[0]} {box[1]} {box[2] - box[0]} {box[3] - box[1]} {len(part)}")
                data = part
        self.sent[self.seq] = self.image
        self.full = False
        return ("\n".join(lines) + "\n\n").encode() + data

    def serve(self, client):
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                part = client.recv(4000)
                if not part:
                    return
                data += part
            head, body = data.split(b"\r\n\r\n", 1)
            size = int(head.split(b"Content-Length: ")[1].split(b"\r\n")[0])
            while len(body) < size:
                body += client.recv(4000)
            ask = json.loads(body)
            self.asked.append(ask)
            self.heads.append(head.decode())
            if self.silent:
                time.sleep(60)
            if self.hung:
                time.sleep(60)
            if self.raw is not None:
                client.sendall(self.raw)
                return
            with self.news:
                if "touch" in ask:
                    time.sleep(self.slow)
                    if self.on_touch and (new := self.on_touch(ask["touch"])):
                        self.image = new
                        self.seq += 1
                elif not self.replaced:
                    self.news.wait_for(lambda: self.seq != ask["have"] or self.hung or ask.get("now"), self.hold)
                    if self.hung:
                        time.sleep(60)
                out = self.frame(ask["have"])
            out = b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: %d\r\n\r\n" % len(out) + out
            for i in range(0, len(out), 3997):  # split answers must work too
                client.sendall(out[i : i + 3997])
        except OSError:
            pass
        finally:
            client.close()

    def touches(self):
        return [ask["touch"] for ask in self.asked if "touch" in ask]


def run(script, port, config=None, during=None, env=None):
    """Play a script of events. Returns the output of the app, its code, its log and its errors."""
    if config is None:
        config = f"# test\r\nhost = 127.0.0.1\r\nport={port}\r\npanel = ab12cd34\r\nkey = {KEY}\r\n"
    for name in os.listdir(DATA):
        os.remove(f"{DATA}/{name}")
    if config:
        open(f"{DATA}/stillpanel.cfg", "w").write(config)
    path = f"/tmp/script{os.getpid()}"
    open(path, "w").write("\n".join(script) + "\n")
    for after_s, call in during or ():
        threading.Timer(after_s, call).start()
    done = subprocess.run(CMD, env={**os.environ, "PANEL_SCRIPT": path, **(env or {})}, capture_output=True, text=True, timeout=100)
    log = f"{DATA}/log.dat"
    return done.stdout, done.returncode, open(log).read() if os.path.exists(log) else "", done.stderr


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name, flush=True)
    if not ok:
        failures.append(name)
        print("     " + str(detail)[-1500:])


def after(out, mark):
    """What happened from this command to the next one."""
    return out.split("> " + mark, 1)[1].split("\n> ")[0]


def updates(text):
    return [line.split(" (")[0] for line in text.splitlines() if "Update" in line]


def same(path, image, most=40):
    """Tell whether a saved screen is this picture, apart from the soft edge of a corner."""
    pairs = zip(Image.open(path).tobytes(), image.tobytes())
    return max(abs(a - b) for a, b in pairs) <= most


READY = ["pump 14 20"]  # connect, ask, draw the first page
LAMP = "tap 60 60"


def touch():
    server = Server(on_touch=lambda t: picture(on=True) if t == "a1" else None)
    out, code, log, err = run([*READY, "save /tmp/one", LAMP, "save /tmp/two", "pump 6 20", "tap 700 900", "tap 100 330", "tap 340 330"], server.port)
    check("clean exit", code == 0 and not err, err)
    check("nothing is drawn outside the screen", "OUTSIDE" not in out, out)
    check("the question is complete", server.heads[0].startswith("POST /api/stillpanel/page HTTP/1.1\r\nHost: 127.0.0.1") and server.asked[0] == {"panel": "ab12cd34", "key": KEY, "format": "frame", "app": "0.2.0", "model": "Stub 623", "firmware": "W623.4.4.614", "width": W, "height": H, "battery": 87, "charging": True, "have": 0}, server.asked[0])
    check("the first page is drawn as it was sent", same("/tmp/one", picture(), 0) and updates(after(out, READY[0]))[-1] == "FullUpdate", out)
    check("a touch sends the id of its place; beside the places nothing is sent", server.touches() == ["a1", "b2", "c3"], server.touches())
    check("the button turns black at once and is not drawn a second time", updates(after(out, LAMP)) == ["PartialUpdateBW 20 20 300 100"] and same("/tmp/two", picture(on=True)), after(out, LAMP))
    check("a place that covers much is not turned black", not updates(after(out, "tap 100 330")), after(out, "tap 100 330"))
    check("a button that did nothing is given back", updates(after(out, "tap 340 330")) == ["PartialUpdateBW 300 310 100 40", "PartialUpdate 298 308 104 44"], after(out, "tap 340 330"))
    check("the log holds no key and no id of a place", KEY not in log and "a1" not in log and "touch: ok" in log, log)
    check("the reader does not fall asleep, and may again at the end", out.index("SetAutoPowerOff 0") < out.index("FullUpdate") and "ClearTimer keylock" in out and "SetAutoPowerOff 1" in out.rsplit("> ", 1)[1] and "iv_sleepmode 1" in out.rsplit("> ", 1)[1])

    server = Server()
    out, *_ = run([*READY, "down 60 60", "up 340 330", "down 700 900", "up 60 60", "down 30 30", "up 300 100"], server.port)
    check("a slide to another place counts for nothing", server.touches() == ["a1"], server.touches())
    server = Server(on_touch=lambda t: picture(note=99), slow=1.2)
    out, *_ = run([*READY, LAMP], server.port)
    check("a slow answer drops the touches made meanwhile", "FlushEvents" in after(out, LAMP), out)
    server = Server(light=(5, 30))
    out, *_ = run([*READY, "tap 700 900", "pump 245 1"], server.port)
    lights = [line for line in out.splitlines() if line.startswith("Light")]
    check("the light is weak, brighter after a touch, weak again, and given back at the end", lights == ["Light 5", "Light 30", "Light 5", "Light 40"], lights)
    out, *_ = run([*READY, "tap 60 60"], Server().port)
    check("the light is left alone when Home Assistant says so", "Light" not in out, out)


def page():
    server = Server()
    out, code, _, err = run([*READY, "pump 60 20", "save /tmp/one", "pump 60 20", "save /tmp/two"], server.port, during=[(1, lambda s=server: s.show(picture(note=80))), (2.1, lambda s=server: s.show(picture(note=80, on=True), full=True))])
    check("a change draws only its part", "PartialUpdate 399 198 84 45" in updates(out), updates(out))
    check("the page is right afterwards", same("/tmp/two", picture(note=80, on=True), 0) and updates(out).count("FullUpdate") >= 2 and code == 0 and not err, updates(out))
    server = Server()
    out, *_ = run([*READY, "pump 80 5"], server.port)
    check("nothing changed, nothing is drawn", not updates(after(out, "pump 80")), out)
    calls = int(out.split("FullUpdate (")[-1].split(" ")[0])
    check("equal rows are drawn together", calls < 3000, calls)

    noise = Image.frombytes("L", (W, H), os.urandom(W * H))
    server = Server(noise)
    out, code, _, err = run(["pump 40 20", "save /tmp/one"], server.port)
    check("a very large answer arrives whole", same("/tmp/one", noise, 0) and not err, err or out[-500:])
    big = picture(size=(1072, 1448))
    out, code, _, err = run(["pump 30 20", "save /tmp/one"], Server(big).port, env={"PANEL_SIZE": "1072x1448"})
    check("a larger reader works too", same("/tmp/one", big, 0) and code == 0 and not err and "OUTSIDE" not in out, err)
    out, *_ = run(READY, Server(big).port)
    check("a page for another screen is explained", "Text Stillpanel has another screen size saved" in out, out)

    for key, name in ((23, "the menu key"), (27, "the back key")):
        out, *_ = run([*READY, f"key {key}", "tap 200 600", "pump 2 5", "save /tmp/one", f"key {key}", "tap 560 600"], Server().port)
        check(f"{name} asks before it closes", "Text Close Stillpanel?" in after(out, f"key {key}") and same("/tmp/one", picture(), 0) and "CloseApp" in out.rsplit("> tap 560", 1)[1], out)
    out, *_ = run([*READY, "key 23", "pump 125 1"], Server().port)
    check("the question goes away by itself", updates(after(out, "pump 125")) == ["FullUpdate"], out)
    out, *_ = run([*READY, "key 25"], Server().port)
    check("a page key draws everything again", updates(after(out, "key 25")) == ["FullUpdate"], out)
    server = Server()
    out, *_ = run([*READY, "hide", "show", "pump 14 20", "save /tmp/one"], server.port)
    check("hidden and back: a new page", server.asked[-1]["have"] in (0, 7) and [a["have"] for a in server.asked].count(0) >= 2 and same("/tmp/one", picture(), 0), server.asked)
    server = Server(replaced=True)
    early = []
    run(["pump 18 30", "sleep 300", "pump 14 10"], server.port, during=[(0.75, lambda: early.append(len(server.asked)))])
    check("a replaced question waits before the next", early == [1] and len(server.asked) >= 2, [early, len(server.asked)])


def http(status, body=b"", more=b""):
    return b"HTTP/1.1 %d X\r\nContent-Length: %d\r\n%s\r\n" % (status, len(body), more) + body


def hanging():
    """The reader calls itself connected, but nothing gets through (seen on a real 623)."""
    strip, note, end = "0 0 758 39", "Text No connection to Home Assistant. Trying again…", "save /tmp/one"
    server = Server()
    # A pump is 250 ms on the reader: the open question is given up after 35 s, then every try takes 4 s and 2 s of pause.
    out, code, log, err = run([*READY, "pump 150 5", "save /tmp/kept", "pump 90 5", "sleep 300", "pump 1 5", "pump 60 20", end], server.port, during=[(0.31, server.hang), (2.9, server.back)])
    check("a hanging Wi-Fi: the page stays, with a note", note in after(out, "pump 150") and f"PartialUpdate {strip}" in out and "FullUpdate" not in after(out, "pump 150") and same_below("/tmp/kept", picture()), out)
    check("a hanging Wi-Fi is switched off and on", out.count("NetDisconnect") == 1 and out.index("NetDisconnect") < out.index("WiFiPower 0") < out.index("WiFiPower 1") < out.index("NetConnect") and "Wi-Fi hangs, restarting it, battery=87 charging=1" in log, log)
    check("the page is whole again afterwards", same("/tmp/one", picture(), 0) and code == 0 and not err, err or out)
    check("the log tells how long it took", "online after " in log and "Wi-Fi restarts=1, battery=87" in log, log)
    check("after a loss an answer is asked for at once", any(ask.get("now") for ask in server.asked) and "now" not in server.asked[0], server.asked)

    server = Server()
    out, _, log, _ = run([*READY, "pump 1400 1"], server.port, during=[(0.31, server.hang)])
    check("it is not restarted again and again", 2 <= out.count("NetDisconnect") <= 3 and "Text Battery 87%, charging" in out, out.count("NetDisconnect"))

    server = Server()
    out, _, log, _ = run([*READY, "pump 40 5", "save /tmp/kept", "pump 300 5"], server.port, during=[(0.31, lambda: (server.close(), server.show(picture())))])
    check("a server that refuses is no fault of the Wi-Fi", "NetDisconnect" not in out and "No connection" in log, out)
    check("the page goes when it lasts", same_below("/tmp/kept", picture()) and "Text Battery 87%, charging" in after(out, "pump 300"), out)

    server = Server(on_touch=lambda t: picture(on=True))
    out, _, log, _ = run([*READY, "sleep 400", LAMP, "save /tmp/one", "pump 40 20", "save /tmp/two"], server.port, during=[(0.31, server.hang), (6, server.back)])
    check("a touch that never left is tried once more", server.touches() == ["a1"] and same("/tmp/two", picture(on=True), 40), [server.touches(), log])
    server = Server(on_touch=lambda t: time.sleep(30))
    out, _, log, _ = run([*READY, LAMP, "save /tmp/one"], server.port)
    check("a touch that left is not sent twice, and the button and the page stay", server.touches() == ["a1"] and note in after(out, LAMP) and "FullUpdate" not in after(out, LAMP) and same_below("/tmp/one", picture()), out)


def same_below(path, image):
    """Tell whether the page under the note is this picture."""
    box = (0, 40, W, H)
    pairs = zip(Image.open(path).crop(box).tobytes(), image.crop(box).tobytes())
    return max(abs(a - b) for a, b in pairs) <= 40


def trouble():
    for status, words in ((410, "This reader was removed"), (403, "only in the home network"), (503, "is not running"), (404, "is not running"), (500, "error 500")):
        out, code, _, err = run(READY, Server(raw=http(status)).port)
        check(f"answer {status} is explained", words in out and code == 0 and not err, out)
    ok = b"stillpanel 1\nseq 5\nlight -1 -1\nrefresh full\nareas 0\n"
    packed = zlib.compress(bytes(W * H))
    bad = {
        "no page": b"<html>hello</html>",
        "another version": b"stillpanel 2\nseq 1\n\n",
        "a part outside the screen": ok + b"part 700 0 100 10 5\n\nabcde",
        "a part of nothing": ok + b"part 0 0 0 0 0\n\n",
        "a part with huge numbers": ok + b"part 2147483000 2147483000 2147483000 2147483000 9\n\nabc",
        "too few bytes": ok + b"part 0 0 758 1024 %d\n\n" % len(packed) + packed[:100],
        "bytes that cannot be unpacked": ok + b"part 0 0 758 1024 300\n\n" + b"x" * 300,
        "a picture that ends early": ok + b"part 0 0 758 1024 %d\n\n" % len(zlib.compress(b"abc")) + zlib.compress(b"abc"),
        "many parts": ok + b"part 0 0 1 1 9\n" * 40 + b"\n",
        "nothing at all": b"",
        "zero bytes in the text": b"stillpanel 1\nseq 5\0\nlight\n\n",
    }
    for name, body in bad.items():
        out, code, _, err = run(READY, Server(raw=http(200, body)).port)
        check(f"broken answer: {name}", code == 0 and not err and "No connection" in out and "OUTSIDE" not in out, err or out)
    many = [(f"p{i}", 0, 0, 10, 10, 0, 1) for i in range(900)] + [("bad!", 0, 0, 9, 9, 0, 1), ("far", 750, 1000, 100, 100, 0, 1)]
    out, code, _, err = run([*READY, "tap 755 1010"], Server(areas=many).port)
    check("too many places and wrong ones do no harm", code == 0 and not err and "FullUpdate" in out, err)
    dead = socket.create_server(("127.0.0.1", 0))
    port = dead.getsockname()[1]
    dead.close()
    out, *_ = run(["pump 4 5"], port)
    check("no server: the clock and the reason", "Text No connection to Home Assistant" in out and "Text Battery 87%, charging" in out, out)
    out, code, _, err = run([*READY, "tap 60 60", "pump 3 5"], Server(silent=True).port)
    check("a silent server: the app stays alive", code == 0 and not err, err)

    server = Server()
    out, _, log, _ = run([*READY, "net 0", "connect 0", "pump 45 5", "connect 1", "pump 60 20", "save /tmp/one"], server.port)
    check("Wi-Fi gone and back", "WiFiPower 1" in out and "NetConnect (null)" in out and "wifi connect failed" in log and "wifi connected" in log and same("/tmp/one", picture(), 0), log)
    hanging()
    out, _, log, _ = run([*READY, "usb 1", "pump 3 5", "usb 0", "pump 3 5"], Server().port)
    check("the cable is noted", "cable: usb=1" in log and log.count("cable:") == 3, log)

    for name, config, words in (
        ("no file", "", "Settings file is missing"),
        ("a name for the host", "host = homeassistant.local\n", "host must be an IP address"),
        ("a wrong port", "port = 99999\n", "port is not valid"),
        ("a key with other signs", 'key = a"b\n', "key is not valid"),
        ("no key", "host = 1.2.3.4\npanel = a\n", "key is missing"),
        ("something unknown", "colour = red\n", "unknown setting"),
        ("a line without =", "hello\n", "'=' is missing"),
    ):
        out, code, _, err = run(["pump 2 5", "tap 5 5", "tap 560 600"], 1, config=config)
        check(f"settings: {name}", words in out and "CloseApp" in out and code == 0 and not err, out + err)


{"touch": touch, "page": page, "trouble": trouble}[PART]()
if failures:
    print("FAILED", failures)
    sys.exit(1)
