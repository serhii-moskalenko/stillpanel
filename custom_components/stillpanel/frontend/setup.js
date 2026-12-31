/* The page “Readers”: connect a reader, see how it is, change its settings. */
import { btn, dialog, esc, field, ic, seg } from "./tools.js";

const MINUTES = { 0: "Stay", 1: "1 min", 2: "2 min", 5: "5 min", 10: "10 min" };
const CLEAR = { 0: "Never", 30: "30 min", 60: "1 hour", 180: "3 hours" };
const GUARD = { ask: "Ask first", pin: "Ask for a PIN", off: "At once" };
const LIGHT = { leave: "By hand", fixed: "Always the same", sun: "With the sun" };
const SIZES = { 6: "6″ (Touch Lux, Basic Lux, Verse)", "6hd": "6″ HD (Verse Pro, Touch HD)", "6old": "6″, 800 × 600 (older Basic)", 7.8: "7.8″ (InkPad)", 10.3: "10.3″ (InkPad Lite, X)" };
const INCHES = ["6", "6.8", "7", "7.8", "8", "9.7", "10.3", "13.3"];

export class Setup {
  constructor(app) {
    this.app = app;
    this.box = app.shadowRoot.querySelector("#setup");
    this.sheet = null;
    this.images = {};
    app.shadowRoot.addEventListener("change", (e) => this.changed(e));
    app.shadowRoot.addEventListener("pointerdown", (e) => {
      clearTimeout(this.releasing);
      this.held = app.view === "setup" && e.target.tagName !== "SELECT"; /* its menu may keep the end of the press for itself */
    });
    app.shadowRoot.addEventListener("keydown", (e) => {
      if (app.view !== "setup") return;
      if (e.key === "Escape" && this.sheet) this.act("close");
      if (e.key === "Enter" && this.sheet && e.target.tagName === "INPUT") this.box.getRootNode().querySelector("#sheet .sh3 .pri, #sheet .sb .pri")?.click();
    });
  }

  $(s) {
    return this.app.shadowRoot.querySelector(s);
  }

  get panels() {
    return this.app.info.panels;
  }

  async tick() {
    if (this.app.view !== "setup") return;
    for (const p of this.panels) {
      try {
        this.images[p.id] = (await this.app.call("preview", { panel: p.id })).image;
        const el = this.app.shadowRoot.querySelector(`[data-shot="${p.id}"]`);
        if (el) el.innerHTML = `<img alt="What ${esc(p.name)} shows now" src="${this.images[p.id]}">`;
      } catch {
        /* the reader was just removed */
      }
    }
  }

  /* the finger is up; a click that belongs to it comes first */
  release() {
    if (!this.held) return;
    this.releasing = setTimeout(() => {
      this.held = false;
      if (this.later && this.app.view === "setup") this.draw();
      this.later = false;
    }, 60);
  }

  draw() {
    if (this.held) {
      this.later = true; /* a new button under the finger would not get the click */
      return;
    }
    /* a field somebody is typing in is left alone */
    const active = this.app.shadowRoot.activeElement;
    if (active && this.box.contains(active) && /INPUT|SELECT/.test(active.tagName)) return;
    const scroll = this.box.scrollTop;
    this.box.innerHTML = `<div class="in"><div class="headline"><h2>Readers</h2>${btn("add", ic("plus", 20) + "Add a reader", "pri")}</div>${
      this.panels.length
        ? this.panels.map((p) => this.reader(p)).join("")
        : `<div class="card empty">${ic("reader", 56)}<h2>No reader yet</h2><p class="mut">Take an e-ink reader or an old tablet, connect it here, then make its page in the editor.</p>${btn("add", "Add a reader", "pri")}</div>`
    }<p class="mut">Stillpanel ${esc(this.app.info.version)}. A reader has no access to Home Assistant: its key opens only its own page, and only in your home network.</p><p class="mut">Stillpanel is free. Support it: <a href="https://github.com/sponsors/serhii-moskalenko" target="_blank" rel="noopener noreferrer">GitHub Sponsors</a> · <a href="https://ko-fi.com/stillpanel" target="_blank" rel="noopener noreferrer">Ko-fi</a></p></div>`;
    this.box.scrollTop = scroll;
    this.drawSheet();
  }

  reader(p) {
    const s = p.settings,
      pocket = p.device.kind === "pocketbook",
      state = p.online ? "Connected" : p.known ? "Not connected now" : pocket && !p.device.app ? "Waiting for the first start" : "Not connected now",
      facts = [`<span><i class="dot ${p.online ? "ok" : ""}"></i>${state}</span>`, `<span>${esc(p.device.model)}, ${p.device.inches}″</span>`];
    if (p.battery !== null) facts.push(`<span>${ic("bat", 18)}${p.battery}%${p.charging ? ", charging" : ""}</span>`);
    if (p.device.app) facts.push(`<span>App ${esc(p.device.app)}</span>`);
    const choose = (key, choices) => seg(`set|${p.id}|${key}`, choices, s[key]);
    return `<section class="card" data-reader="${p.id}"><div class="reader"><div class="shot" data-shot="${p.id}">${this.images[p.id] ? `<img alt="What ${esc(p.name)} shows now" src="${this.images[p.id]}">` : "<div></div>"}</div><div>
<h2>${esc(p.name)}</h2><p class="facts">${facts.join("")}</p>
${p.other_size ? `<div class="warn"><p>This device has another screen size now: ${p.other_size[0]} × ${p.other_size[1]}. Take it over when it stays this way. The cards find new places.</p>${btn(`size|${p.id}`, "Use the new size", "sec")}</div>` : ""}
${pocket && p.device.app && p.device.app !== this.app.info.reader_app ? `<div class="warn"><p>There is a newer app for this reader: ${esc(this.app.info.reader_app)}.</p>${btn(`again|${p.id}`, "Download it", "sec")}</div>` : ""}
<div class="row">${btn(`edit|${p.id}`, ic("pen", 18) + "Edit its pages", "pri")}${btn(`clear|${p.id}`, "Refresh the screen", "sec")}${pocket ? btn(`again|${p.id}`, "Download the app", "sec") : ""}${btn(`remove|${p.id}`, "Remove", "sec red")}</div></div></div>
<div class="sets">
${field("Name", `<input type="text" maxlength="40" data-set="${p.id}|name" value="${esc(p.name)}" aria-label="Name of the reader">`)}
${field("Dashboard", `<select data-board="${p.id}" aria-label="Dashboard on the reader">${p.boards.map((b) => `<option value="${b.id}" ${b.id === p.shown ? "selected" : ""}>${esc(b.name)}</option>`).join("")}</select>`, p.boards.length > 1 ? "What the reader shows. Automations can change it too." : "Make more of them in the editor, then change them here or from an automation.")}
${field("Back to the first page", choose("home_after", MINUTES), "When nobody has touched the reader for this time.")}
${field("Opening a door or a lock", choose("guard", GUARD) + (s.guard === "pin" || p.has_pin ? `<p></p>${btn(`pin|${p.id}`, p.has_pin ? "Change the PIN" : "Set a PIN", "sec")}` : ""), "Locks, garage doors and gates.")}
${field("Clear the screen on a new tab", seg(`flag|${p.id}|clear_tabs`, { true: "Yes", false: "No" }, s.clear_tabs), "A short black flash removes shadows of the last page.")}
${field("Clear the screen by itself", choose("clear_every", CLEAR))}
${pocket ? this.light(p) : field("Size of the screen", `<select data-inches="${p.id}" aria-label="Size of the screen in inches">${[...new Set([String(p.device.inches), ...INCHES])].sort((a, b) => a - b).map((i) => `<option ${+i === p.device.inches ? "selected" : ""}>${i}</option>`).join("")}</select>`, "In inches, from corner to corner. Buttons and letters get their real size from it.")}
</div></section>`;
  }

  light(p) {
    const l = p.settings.light,
      number = (key, label, low, high, step, unit, names) =>
        field(label, `<select data-light="${p.id}|${key}" aria-label="${label}">${Array.from({ length: Math.floor((high - low) / step) + 1 }, (_, i) => low + i * step)
          .concat([l[key]])
          .filter((v, i, all) => all.indexOf(v) === i)
          .sort((a, b) => a - b)
          .map((v) => `<option value="${v}" ${v === l[key] ? "selected" : ""}>${names ? names(v) : v + unit}</option>`)
          .join("")}</select>`);
    let h = field("Light of the reader", seg(`light|${p.id}`, LIGHT, l.mode), l.mode === "leave" ? "The reader’s own buttons set it." : l.mode === "sun" ? "Off by day, on from sunset, weaker at night." : "");
    if (l.mode === "fixed") h += number("level", "Brightness", 0, 100, 5, "%");
    if (l.mode === "sun")
      h +=
        number("evening", "In the evening", 0, 100, 5, "%") +
        number("night", "At night", 0, 100, 5, "%") +
        number("night_from", "Night begins", 18, 27, 1, "", (v) => `${String(Math.floor(v) % 24).padStart(2, "0")}:${v % 1 ? "30" : "00"}`) +
        number("after_sunrise", "Off after sunrise", 0, 180, 10, " min") +
        number("touch", "After a touch, at night", 0, 100, 5, "%");
    return h;
  }

  drawSheet() {
    const el = this.$("#sheet"),
      S = this.sheet;
    if (!S) {
      if (el.dataset.of === "setup") {
        el.hidden = true;
        el.innerHTML = "";
        el.dataset.of = "";
      }
      return;
    }
    let title = "",
      body = "",
      foot = "",
      back = "";
    const a = this.app.info.address,
      error = `<p class="err" role="alert">${esc(S.error || "")}</p>`;
    if (S.s === "kind") {
      title = "What is it?";
      body = `<div class="kinds"><button type="button" data-a="kind|pocketbook">${ic("reader", 34)}<b>PocketBook</b><small>With a small app that you copy by cable. Buttons, light and battery work.</small></button><button type="button" data-a="kind|browser">${ic("net", 34)}<b>Anything with a browser</b><small>E-ink tablets with Android, old tablets, Kobo and Kindle with their browser.</small></button><div>${ic("read", 34)}<b>Kobo and Kindle app</b><small>Planned. Until then their browser can show the page.</small></div></div>`;
    } else if (S.s === "pocketbook") {
      title = "PocketBook";
      back = "add";
      body = `${error}${field("Name", `<input type="text" id="s-name" maxlength="40" value="${esc(S.name || "Hall panel")}" aria-label="Name">`)}${field("Screen", `<select id="s-size" aria-label="Screen">${Object.entries(SIZES).sort((x, y) => parseFloat(x[0]) - parseFloat(y[0])).map(([k, n]) => `<option value="${k}" ${k === (S.size || "6") ? "selected" : ""}>${n}</option>`).join("")}</select>`, "The reader tells its exact size later.")}${field("Address of Home Assistant", `<input type="text" id="s-host" value="${esc(S.host || a.host)}" inputmode="decimal" aria-label="Address of Home Assistant">`, `A number such as 192.168.1.10. It should stay the same: give Home Assistant a fixed address in your router. Port ${a.port}.`)}`;
      foot = btn("package", S.busy ? "One moment…" : "Download the app", "pri", S.busy ? "disabled" : "");
    } else if (S.s === "copy") {
      const p = this.panels.find((x) => x.id === S.panel);
      title = p?.online ? "Connected" : "Copy it to the reader";
      body = p?.online
        ? `<div class="empty">${ic("ok", 56)}<h2>${esc(p.name)} is connected</h2><p class="mut">Now make its first page.</p></div>`
        : `<ol><li>Connect the reader to this computer by cable and choose “PC link” on it.</li><li>Open the downloaded <b>${esc(S.file)}</b>. In its folder <b>applications</b> are two things: <b>stillpanel.app</b> and the folder <b>stillpanel</b>. Copy both into the folder <b>applications</b> on the reader. Do not replace that folder itself: other apps may be in it.</li><li>Eject the reader, then unplug it.</li><li>On the reader, open <b>Applications</b> and start <b>Stillpanel</b>.</li></ol><p class="mut">The file holds the key of this reader. Delete it from your computer when the reader is connected.</p><p>${ic("clk", 18, "display:inline-block;vertical-align:-3px")} Waiting for the reader…</p>`;
      foot = p?.online ? btn(`edit|${p.id}`, "Make its page", "pri") : btn("close", "Later", "sec");
    } else if (S.s === "browser") {
      title = "Anything with a browser";
      back = "add";
      body = `${error}<ol><li>Open this address in the browser of the reader:<br><span class="big">${esc(a.host && !a.page.startsWith("https") ? `http://${a.host.includes(":") ? `[${a.host}]` : a.host}:${a.port}/stillpanel-reader` : a.page)}</span></li><li>It shows a number of six digits. Type it here:</li></ol><input type="text" id="code" inputmode="numeric" autocomplete="off" maxlength="7" placeholder="000 000" aria-label="Number on the reader" value="${esc(S.code || "")}"><p></p>${field("Name", `<input type="text" id="s-name" maxlength="40" value="${esc(S.name || "E-ink tablet")}" aria-label="Name">`)}${field("Size of its screen", `<select id="s-inches" aria-label="Size of its screen">${INCHES.map((i) => `<option value="${i}" ${i === (S.inches || "10.3") ? "selected" : ""}>${i}″</option>`).join("")}</select>`, "From corner to corner. Buttons and letters get their real size from it.")}<p class="mut">${this.app.info.waiting.length ? `Waiting: ${esc(this.app.info.waiting.map((w) => w.model).join(", "))}` : "No reader shows a number yet."}</p>`;
      foot = btn("pair", "Connect", "pri");
    } else if (S.s === "remove") {
      const p = this.panels.find((x) => x.id === S.panel);
      title = `Remove ${p?.name || "it"}?`;
      body = "<p>Its pages and settings are deleted, and its key stops working. This cannot be undone.</p>";
      foot = btn("close", "Keep it", "sec") + btn("yes", "Remove", "pri");
    } else if (S.s === "again") {
      title = "Download the app again";
      body = `${error}<p>You get a new file with a new key. The app that is on the reader now stops working until you copy the new one over it. Close Stillpanel on the reader first, with its menu button. Pages and settings stay.</p>${field("Address of Home Assistant", `<input type="text" id="s-host" value="${esc(S.host || a.host)}" aria-label="Address of Home Assistant">`)}`;
      foot = btn("package", S.busy ? "One moment…" : "Download", "pri", S.busy ? "disabled" : "");
    } else if (S.s === "pin") {
      title = "PIN for doors";
      body = `${error}${field("4 to 12 digits", '<input type="password" id="s-pin" inputmode="numeric" autocomplete="new-password" maxlength="12" aria-label="PIN">')}<p class="mut">The reader asks for it before a door, a gate or a lock opens. After five wrong ones it waits, each time longer.</p>`;
      foot = btn("savepin", "Save", "pri");
    }
    /* what was typed stays when news arrive */
    const typed = {},
      same = el.dataset.of === "setup" && el.dataset.s === S.s,
      focus = this.app.shadowRoot.activeElement?.id;
    if (same) for (const i of el.querySelectorAll("input,select")) typed[i.id] = i.value;
    el.dataset.of = "setup";
    el.dataset.s = S.s;
    el.hidden = false;
    el.innerHTML = dialog(title, body, { back, foot, small: S.s !== "kind" });
    if (same) {
      for (const [id, v] of Object.entries(typed)) if (this.$("#" + id)) this.$("#" + id).value = v;
      if (focus) this.$("#" + focus)?.focus();
    } else this.$("#sheet .sb input")?.focus();
  }

  async change(id, changes) {
    try {
      this.app.replace(await this.app.call("change", { panel: id, changes }));
      return "";
    } catch (e) {
      return e.message;
    }
  }

  async changed(e) {
    if (this.app.view !== "setup") return;
    const t = e.target,
      d = t.dataset;
    let error = "";
    if (d.set) {
      const [id, key] = d.set.split("|");
      error = t.value.trim() ? await this.change(id, { [key]: t.value }) : "A reader needs a name.";
    } else if (d.light) {
      const [id, key] = d.light.split("|");
      error = await this.change(id, { light: { [key]: +t.value } });
    } else if (d.board) {
      try {
        this.app.replace((await this.app.call("board", { panel: d.board, do: "show", board: t.value })).panel);
        delete this.images[d.board];
      } catch (x) {
        error = x.message;
      }
      this.tick();
    } else if (d.inches) error = await this.change(d.inches, { inches: +t.value });
    else return;
    this.app.say(error || "Saved.");
    t.blur();
    this.draw();
  }

  async package() {
    const S = this.sheet,
      host = this.$("#s-host").value.trim(),
      ask = S.panel ? { panel: S.panel, host } : { name: this.$("#s-name").value, size: this.$("#s-size").value, host };
    Object.assign(S, { host, name: ask.name, size: ask.size, busy: true, error: "" });
    this.drawSheet();
    try {
      const answer = await this.app.call("package", ask);
      const bytes = Uint8Array.from(atob(answer.zip), (c) => c.charCodeAt(0)),
        link = document.createElement("a"),
        file = `stillpanel-${answer.panel.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "reader"}.zip`;
      link.href = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
      link.download = file;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
      this.app.replace(answer.panel);
      this.sheet = { s: "copy", panel: answer.panel.id, file };
    } catch (e) {
      Object.assign(S, { busy: false, error: e.message });
    }
    this.draw();
  }

  async pair() {
    const S = this.sheet;
    Object.assign(S, { code: this.$("#code").value, name: this.$("#s-name").value, inches: this.$("#s-inches").value, error: "" });
    try {
      const panel = await this.app.call("pair", { code: S.code, name: S.name });
      this.app.replace(panel);
      const error = await this.change(panel.id, { inches: +S.inches });
      this.sheet = null;
      this.app.say(error || `${panel.name} is connected. Now make its page.`);
      this.app.edit(panel.id);
    } catch (e) {
      S.error = e.message;
    }
    this.draw();
  }

  act(name, ...r) {
    const A = {
      add: () => (this.sheet = { s: "kind" }),
      kind: (s) => (this.sheet = { s }),
      close: () => (this.sheet = null),
      edit: (id) => {
        this.sheet = null;
        this.app.edit(id);
      },
      package: () => this.package(),
      pair: () => this.pair(),
      again: (panel) => (this.sheet = { s: "again", panel }),
      remove: (panel) => (this.sheet = { s: "remove", panel }),
      yes: async () => {
        const id = this.sheet.panel;
        this.sheet = null;
        try {
          await this.app.call("remove", { panel: id });
          this.app.gone(id);
          this.app.say("Removed.");
        } catch (e) {
          this.app.say(e.message);
        }
        this.draw();
      },
      clear: async (id) => {
        try {
          await this.app.call("refresh", { panel: id });
          this.app.say("The reader draws its page again.");
        } catch (e) {
          this.app.say(e.message);
        }
      },
      size: async (id) => {
        const error = await this.change(id, { use_size: true });
        this.app.say(error || "Done. Look its pages over in the editor and save.");
        this.draw();
      },
      set: async (id, key, v) => {
        const p = this.panels.find((x) => x.id === id);
        if (key === "guard" && v === "pin" && !p.has_pin) this.sheet = { s: "pin", panel: id, on: true };
        else {
          const error = await this.change(id, { [key]: isNaN(v) ? v : +v });
          if (error) this.app.say(error);
        }
        this.draw();
      },
      flag: async (id, key, v) => {
        const error = await this.change(id, { [key]: v === "true" });
        if (error) this.app.say(error);
        this.draw();
      },
      light: async (id, mode) => {
        const error = await this.change(id, { light: { mode } });
        if (error) this.app.say(error);
        this.draw();
      },
      pin: (panel) => (this.sheet = { s: "pin", panel }),
      savepin: async () => {
        const S = this.sheet,
          error = await this.change(S.panel, { pin: this.$("#s-pin").value, ...(S.on ? { guard: "pin" } : {}) });
        if (error) S.error = error;
        else {
          this.sheet = null;
          this.app.say("The PIN is set.");
        }
        this.draw();
      },
    };
    if (!A[name]) return false;
    A[name](...r);
    this.draw();
    return true;
  }
}
