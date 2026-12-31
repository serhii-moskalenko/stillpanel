/* The dashboard editor: a page of small squares, cards on it, each tied to something real in the home.
   The pictures of the cards come from the integration, so the page looks here as it looks on the reader. */
import { CARD, CodeMode, toClipboard } from "./code.js";
import { beside, coded, read, swap, used } from "./files.js";
import { btn, copy, dialog, esc, field, ic, icons, lab, roll, seg } from "./tools.js";
import { drop, push } from "./flow.js";
import { everywhere, openers, tree } from "./tree.js";

const BY_DOMAIN = { light: "light", climate: "climate", cover: "cover", lock: "lock", scene: "action", script: "action", button: "action", input_button: "action", automation: "action", vacuum: "vacuum", media_player: "media", todo: "list", calendar: "agenda", weather: "weather", sensor: "sensor" };
const NO_FRAME = ["clock", "date", "text", "sensor", "weather"];
const NEW_TABS = [["Rooms", "sofa"], ["Lists", "list"], ["Climate", "temp"], ["Calendar", "cal"], ["Music", "music"], ["Security", "shield"], ["More", "dots"]];
const RUN = ["scene", "script", "button", "input_button", "automation"];
const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
/* an icon from a file: lines and nothing that could run */
const OWN_ICON = /^(\s*<(path|circle|rect)(\s+(d|cx|cy|r|x|y|rx|ry|width|height|fill|stroke|stroke-width|transform|opacity)=("[^"<>&]*"|'[^'<>&]*'))*\s*\/?>)+\s*$/;
const inside = (a, b) => a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h;
/* one dashboard of a reader, as the editor works on it */
const look = (panel, id) => {
  const b = panel.boards.find((x) => x.id === id) || panel.boards.find((x) => x.id === panel.shown);
  return { ...panel, board: b.id, title: b.name, rev: b.rev, layout: b.layout };
};
/* a template connects these by itself when the home has only one; nothing here starts something by surprise */
const ALONE = ["weather", "agenda", "list", "climate", "media"];
const clamp = (n, low, high) => Math.max(low, Math.min(high, n));

export class Editor {
  constructor(app) {
    this.app = app;
    this.box = app.shadowRoot.querySelector("#editor");
    this.box.innerHTML = `<aside class="pan" id="lib" aria-label="Library"><div class="stick"><span class="seg" id="libseg"></span><input type="search" id="lq" placeholder="Search" aria-label="Search the library"></div><div id="libbody"></div></aside>
<section id="mid"><div id="top"></div><div id="todo" hidden></div><div id="work"><div id="dev"></div><nav id="tabs" aria-label="Pages"></nav></div><div id="yaml" hidden></div></section>
<aside class="pan" id="side" aria-label="Settings"></aside>`;
    this.panel = null;
    this.samples = { kinds: {}, templates: [] };
    this.ent = {};
    this.rooms = [];
    this.libTab = "widgets";
    this.query = "";
    this.mode = "edit";
    this.ask = 0;
    this.code = new CodeMode(this);
    this.reset();
    this.listen();
  }

  $(s) {
    return this.app.shadowRoot.querySelector(s);
  }

  /* ---- which reader, which page */

  reset() {
    Object.assign(this, { doc: null, saved: "", cur: 0, sel: null, pick: null, hist: [], redo: [], pics: {}, drag: null, ghost: null, trial: null, typed: "", fitted: "", whole: false, lost: 0, fresh: null, passed: null });
    this.code.clear();
    this.$("#yaml").innerHTML = "";
  }

  open(raw, board) {
    this.reset();
    this.mode = "edit";
    const panel = look(raw, board);
    this.take(panel);
    let draft;
    try {
      draft = JSON.parse(localStorage.getItem(this.draftKey()) || "null");
    } catch {
      draft = null;
    }
    if (Array.isArray(draft?.doc?.tabs) && (JSON.stringify(draft.doc) !== this.saved || draft.text)) {
      this.doc = draft.doc;
      if (draft.rev === panel.rev) this.app.say("Your changes from last time are here. They are not saved yet.");
      else {
        this.panel = { ...panel, rev: draft.rev }; /* somebody else saved meanwhile: ask, throw nothing away */
        this.pick = { s: "conflict" };
      }
    }
    this.refit();
    if (this.dirty()) this.lost ||= draft?.lost || 0;
    if (typeof draft?.text === "string") {
      this.mode = "code"; /* a code with a mistake cannot be shown as a page */
      this.code.enter(draft.text);
    }
    this.all();
  }

  take(panel) {
    this.panel = panel;
    this.doc = copy(panel.layout);
    this.saved = JSON.stringify(this.doc);
    this.cur = Math.min(this.cur, this.doc.tabs.length - 1);
    this.sel = null;
    this.hist = [];
    this.redo = [];
    this.lost = 0;
    this.whole = false;
    this.code.kept = false; /* what is written from now on is a new step for Undo */
  }

  /* news from Home Assistant about this reader */
  news(raw) {
    if (!this.doc || raw.id !== this.panel.id) return;
    const panel = look(raw, this.panel.board);
    if (panel.board !== this.panel.board) {
      const gone = this.panel.title;
      this.open(raw);
      this.app.say(`“${gone}” was deleted. This is “${this.panel.title}”.`);
      return;
    }
    const grown = JSON.stringify(panel.grids) !== JSON.stringify(this.panel.grids);
    const newer = panel.rev !== this.panel.rev;
    const own = this.dirty() && JSON.stringify(this.doc) !== this.fitted;
    if ((newer || grown) && !own) this.take(panel);
    else this.panel = { ...panel, rev: this.panel.rev, layout: this.panel.layout };
    if (grown) {
      this.pics = {};
      this.hist = [];
      this.redo = []; /* the former pages may not fit these squares */
      this.refit();
    }
    if (newer || grown) this.draw();
    else this.drawTop();
  }

  /* pages for other squares; until somebody edits them the saved ones are the truth */
  refit() {
    const own = this.dirty();
    if (!this.repack()) return;
    this.fitted = JSON.stringify(this.doc);
    this.whole = own; /* the draft from before stays as it is until somebody works on */
    this.app.say(this.lost ? `The screen has other squares now, and ${this.lost} cards found no place. Do not save if you need them.` : "The screen has other squares now. Look the pages over and save.");
  }

  draftKey(board = this.panel.board) {
    return `stillpanel-draft-${this.panel.id}-${board}`;
  }

  dirty() {
    return this.code.changed || this.saved !== JSON.stringify(this.doc);
  }

  keepDraft() {
    const typed = this.code.pending ?? (this.code.changed ? this.code.text : null);
    try {
      if ((typed !== null || this.dirty()) && JSON.stringify(this.doc) !== this.fitted) localStorage.setItem(this.draftKey(), JSON.stringify({ rev: this.panel.rev, doc: this.doc, lost: this.lost, ...(typed !== null && { text: typed }) }));
      else if (!this.dirty() || !this.whole) localStorage.removeItem(this.draftKey());
    } catch {
      /* a private window has no store: then there is no draft */
    }
  }

  get tab() {
    return this.doc.tabs[this.cur];
  }

  card(id) {
    return this.tab.cards.find((x) => x.id === id);
  }

  get chosen() {
    return this.sel && this.card(this.sel);
  }

  /* a kind of card; "w:lamps" is the widget "lamps" of this dashboard */
  kind(name) {
    if (!name.startsWith("w:")) return this.app.info.kinds[name];
    const w = this.doc.code?.widgets?.[name.slice(2)];
    return w && { name: w.name, hint: w.hint, icon: w.icon, size: w.size, least: w.least, fields: w.fields || {}, domains: [], looks: {}, free: true, own: name.slice(2) };
  }

  kindOf(x) {
    return (x.options.widget && this.kind("w:" + x.options.widget)) || this.kind(x.kind);
  }

  /* an icon of Stillpanel or of this dashboard */
  pic(name, size) {
    const own = this.doc.code?.icons?.[name];
    return icons[name] || !OWN_ICON.test(own || "") ? ic(icons[name] ? name : "code", size) : ic("code", size).replace(/>.*</s, () => `>${own}<`);
  }

  id() {
    const used = new Set(this.doc.tabs.flatMap((t) => [t.id, ...t.cards.map((c) => c.id)]));
    let id;
    do id = "c" + Math.random().toString(36).slice(2, 9);
    while (used.has(id));
    return id;
  }

  push() {
    this.code.pending = null;
    this.hist.push(JSON.stringify([this.doc, this.cur]));
    if (this.hist.length > 80) this.hist.shift();
    this.redo = [];
  }

  back(from, to) {
    if (!from.length) return;
    to.push(JSON.stringify([this.doc, this.cur]));
    [this.doc, this.cur] = JSON.parse(from.pop());
    this.sel = null;
  }

  /* ---- the squares: what may stand where */

  get grid() {
    return this.panel.grids[this.doc.position] || this.panel.grids.up;
  }

  get bar() {
    return this.inBar.length > 1 ? this.doc.bar : null;
  }

  /* the tabs that are in the tab bar; the others are pages that a card opens */
  get inBar() {
    return this.doc.tabs.filter((t) => !t.hidden);
  }

  /* pages that a card can open: no window, not this one */
  get goals() {
    return this.doc.tabs.filter((t) => t !== this.tab && !t.window);
  }

  /* what a card still asks for */
  needy(x) {
    const k = this.kindOf(x);
    if (!k) return false;
    if (x.kind === "page") return !x.options.goto && !x.options.area;
    return k.room ? !x.options.area && !x.entities.length : k.domains.length > 0 && !k.free && !x.entities.length;
  }

  /* all cards that are made for a device, page by page; i is the number of the page */
  bindable() {
    return this.doc.tabs.flatMap((t, i) => (t.code === undefined ? t.cards.filter((x) => x.kind !== "slot" && this.needy({ ...x, entities: [], options: { ...x.options, goto: "", area: "" } })).map((x) => ({ i, x })) : []));
  }

  unconnected() {
    return this.bindable().filter((q) => this.needy(q.x));
  }

  /* opens the list of what fits this card */
  connect(x) {
    this.sel = x.id;
    this.query = "";
    this.passed = null;
    const e = x.entities.filter((id) => this.ent[id]);
    this.pick = x.kind === "page" ? { s: "goto", kind: "page", edit: x.id } : { s: this.kindOf(x).room ? "room" : "device", kind: x.kind, edit: x.id, e };
  }

  /* a yellow card got its device or was deleted: go on with the next one, on another tab after a moment */
  advance(after) {
    const left = this.unconnected();
    if (!left.length) return this.app.say("Everything is connected. Press Save.");
    const here = left.filter((q) => q.i === this.cur).map((q) => q.x),
      at = this.tab.cards.findIndex((x) => x.id === after),
      { doc, cur } = this;
    this.sel = (here.find((x) => this.tab.cards.indexOf(x) > at) || here[0])?.id || null;
    if (this.sel) return;
    setTimeout(() => {
      if (this.doc !== doc || this.cur !== cur || this.sel || this.pick || this.drag || this.mode !== "edit") return;
      const to = this.unconnected()[0];
      if (!to) return;
      this.cur = to.i;
      this.sel = to.x.id;
      this.draw();
    }, 1200);
  }

  area() {
    const g = this.grid,
      [x, y, cw, ch] = g.areas[this.bar || "none"];
    return { x, y, cw, ch, C: g.columns, R: g.rows };
  }

  /* where a card is drawn, in mm. A card can have an exact place, in the size its code is written in, until something on its page is moved */
  spot(x) {
    const a = this.area(),
      g = this.grid,
      e = x.options?.exact,
      [W, H] = this.doc.code?.screen || [758, (758 * g.height) / g.width],
      k = g.width / W;
    if (e && Math.abs(k / (g.height / H) - 1) < 0.01 && e[0] + e[2] <= W && e[1] + e[3] <= H) return { x: e[0] * k, y: e[1] * k, w: e[2] * k, h: e[3] * k };
    const gap = x.options?.widget ? this.app.info.gap : 0;
    return { x: a.x + x.x * a.cw + gap, y: a.y + x.y * a.ch + gap, w: x.w * a.cw - 2 * gap, h: x.h * a.ch - 2 * gap };
  }

  css(x) {
    const r = this.spot(x),
      px = (n) => (n * this.M).toFixed(2) + "px";
    return { left: px(r.x), top: px(r.y), width: px(r.w), height: px(r.h) };
  }

  /* from now on the squares count for this page */
  loosen(tab = this.tab) {
    for (const x of tab.cards) delete x.options.exact;
  }

  /* ---- making room: which cards stand beside one another, in a section or on the page */

  /* over: a rect; a card that lies in a section moves among the cards of that section */
  around_(me, over) {
    const { columns, rows } = this.grid,
      cards = this.tab.cards.filter((q) => q.kind !== "slot" && q.id !== me?.id),
      sections = cards.filter((q) => q.kind === "section"),
      s = me?.kind !== "section" && sections.find((q) => inside(over, this.inner(q)) && (!me || (me.w <= q.w && me.h <= this.inner(q).h)));
    if (s) return { room: this.inner(s), others: this.kids(s).filter((q) => cards.includes(q)) };
    const kept = new Set([...sections, ...(me?.kind === "section" ? [me] : [])].flatMap((q) => this.kids(q)).map((q) => q.id));
    return { room: { x: 0, y: 0, w: columns, h: rows }, others: cards.filter((q) => !kept.has(q.id)) };
  }

  /* a section takes its cards along */
  shiftTo(x, to) {
    const kids = x.kind === "section" ? this.kids(x) : [];
    for (const q of kids) Object.assign(q, { x: q.x + to.x - x.x, y: q.y + to.y - x.y });
    Object.assign(x, { x: to.x, y: to.y });
  }

  give(moved) {
    for (const [x, to] of Object.entries(moved).map(([id, to]) => [this.card(id), to])) this.shiftTo(x, to);
  }

  /* moves a card to the squares under the hand; the others make room. Returns whether there was any */
  settle(id, want, over) {
    const x = this.card(id),
      { room, others } = this.around_(x, { ...over, w: 1, h: 1 }),
      home = this.around_(x, x),
      from = JSON.stringify(home.room) === JSON.stringify(room) ? { ...x } : null,
      r = drop(others, from, want, over, room);
    if (!r) return false;
    const kids = x.kind === "section" ? this.kids(x).map((q) => [q, q.x - x.x, q.y - x.y]) : [];
    this.give(r.moved);
    Object.assign(x, { x: r.to.x, y: r.to.y });
    for (const [q, dx, dy] of kids) Object.assign(q, { x: x.x + dx, y: x.y + dy });
    return true;
  }

  /* the part of a section that cards may stand in */
  inner(s) {
    const t = s.options.title ? 1 : 0;
    return { x: s.x, y: s.y + t, w: s.w, h: s.h - t };
  }

  kids(s) {
    return this.tab.cards.filter((x) => x.kind !== "section" && inside(x, this.inner(s)));
  }

  fits(r, skip = [], section = false) {
    const { columns, rows } = this.grid;
    if (r.x < 0 || r.y < 0 || r.x + r.w > columns || r.y + r.h > rows) return false;
    for (const x of this.tab.cards) {
      if (skip.includes(x.id) || x.kind === "slot" || !hit(r, x)) continue;
      if (x.kind === "section" && !section) {
        if (!inside(r, this.inner(x))) return false;
      } else if (section && x.kind !== "section") {
        if (!inside(x, { x: r.x, y: r.y + 1, w: r.w, h: r.h - 1 })) return false;
      } else return false;
    }
    return true;
  }

  /* the first free place for a card, as large as wanted or smaller */
  place(w, h, leastW = w, leastH = h, section = false) {
    const { columns, rows } = this.grid;
    w = Math.min(w, columns);
    h = Math.min(h, rows);
    const sizes = [];
    for (let a = h; a >= Math.min(leastH, rows); a--) for (let b = w; b >= Math.min(leastW, columns); b--) sizes.push([b, a]);
    sizes.sort((p, q) => q[0] * q[1] - p[0] * p[1]);
    for (const [b, a] of sizes)
      for (let y = 0; y + a <= rows; y++)
        for (let x = 0; x + b <= columns; x++) {
          const r = { x, y, w: b, h: a };
          if (this.fits(r, [], section) && !(section && this.tab.cards.some((q) => q.kind !== "slot" && hit(r, q)))) return r;
        }
    return null;
  }

  /* the free place around a square that was tapped */
  around(cx, cy) {
    const slot = this.tab.cards.find((s) => s.kind === "slot" && inside({ x: cx, y: cy, w: 1, h: 1 }, s));
    if (slot) return { x: slot.x, y: slot.y, w: slot.w, h: slot.h };
    let best = null;
    for (let h = 4; h >= 1; h--)
      for (let w = 6; w >= 2; w--) {
        if (best && w * h <= best.w * best.h) continue;
        for (let y = cy - h + 1; y <= cy; y++)
          for (let x = cx - w + 1; x <= cx; x++) {
            const r = { x, y, w, h },
              off = x % w === 0 ? 0 : 1;
            if (this.fits(r) && (!best || w * h > best.w * best.h || off < best.off)) best = { ...r, off };
          }
      }
    return best && { x: best.x, y: best.y, w: best.w, h: best.h };
  }

  /* places that a card now covers, or that a section cuts, are gone */
  tidy() {
    const t = this.tab;
    t.cards = t.cards.filter((s, i) => s.kind !== "slot" || !t.cards.some((x, j) => hit(s, x) && (x.kind === "slot" ? j > i : !(x.kind === "section" && inside(s, this.inner(x))))));
  }

  slot(x, y, w, h) {
    this.tab.cards.push({ id: this.id(), kind: "slot", x, y, w, h, entities: [], options: {} });
  }

  add(kind, r, entities = [], extra = {}) {
    const k = this.kind(kind),
      { columns, rows } = this.grid,
      section = kind === "section",
      options = { ...(Object.keys(k.looks)[0] ? { look: Object.keys(k.looks)[0] } : {}), ...extra };
    if (section && options.title === undefined) options.title = "Section";
    if (kind === "text" && !options.text) options.text = "Good morning";
    if (this.tab.code !== undefined) {
      this.app.say(`“${this.tab.name}” is written as code. Change it under Code, or put cards on another page.`);
      return null;
    }
    if (kind === "code" && options.code === undefined) options.code = CARD;
    if (k.own) options.widget = k.own;
    if (this.tab.cards.length >= 60) {
      this.app.say("There are too many cards on this tab.");
      return null;
    }
    let q = r && { x: r.x, y: r.y, w: Math.max(r.w, k.least[0]), h: Math.max(r.h, k.least[1]) };
    this.loosen();
    if (q && !section && !this.fits(q)) {
      const { room, others } = this.around_(null, q),
        moved = push(others, q, room);
      if (moved) this.give(moved);
    }
    if (q && !this.fits(q, [], section)) q = { ...q, x: clamp(q.x, 0, columns - q.w), y: clamp(q.y, 0, rows - q.h) };
    if (!q || !this.fits(q, [], section)) q = this.place(...k.size, ...k.least, section);
    if (!q) {
      this.app.say("No room on this tab. Make something smaller, or add a tab.");
      return null;
    }
    const n = { id: this.id(), kind: k.own ? "code" : kind, ...q, entities: [...entities], options };
    this.tab.cards.push(n);
    if (section && !this.kids(n).length) {
      const a = this.inner(n),
        lines = a.h > 11 ? 3 : a.h > 5 ? 2 : 1,
        cut = Math.floor(a.w / 2);
      for (let i = 0; i < lines; i++) {
        const y = Math.round((i * a.h) / lines),
          h = Math.round(((i + 1) * a.h) / lines) - y;
        this.slot(a.x, a.y + y, cut, h);
        this.slot(a.x + cut, a.y + y, a.w - cut, h);
      }
    }
    this.tidy();
    this.sel = n.id;
    return n;
  }

  /* after the screen was turned or changed: everything finds a new place, what does not fit goes to a new tab */
  repack() {
    const { columns: C, rows: R } = this.grid,
      was = this.cur;
    let changed = false;
    this.lost = 0;
    for (let t = 0; t < this.doc.tabs.length; t++) {
      const tab = this.doc.tabs[t];
      if (tab.cards.every((x) => x.x + x.w <= C && x.y + x.h <= R)) continue;
      changed = true;
      this.loosen(tab);
      this.cur = t;
      const all = tab.cards.filter((x) => x.kind !== "slot").sort((a, b) => a.y - b.y || a.x - b.x),
        used = new Set(),
        groups = [];
      for (const x of all.filter((x) => x.kind === "section")) {
        const c = this.kids(x).filter((y) => y.kind !== "slot");
        c.forEach((y) => used.add(y.id));
        used.add(x.id);
        groups.push([x, c]);
      }
      for (const x of all) if (!used.has(x.id)) groups.push([x, []]);
      groups.sort((a, b) => a[0].y - b[0].y || a[0].x - b[0].x);
      const left = [];
      tab.cards = [];
      for (const [x, c] of groups) {
        const k = this.kindOf(x),
          keep = c.length > 0,
          r = keep ? (x.w <= C && x.h <= R ? this.place(x.w, x.h, x.w, x.h, true) : null) : this.place(x.w, x.h, Math.min(k.least[0], x.w), Math.min(k.least[1], x.h), x.kind === "section");
        if (r) {
          tab.cards.push({ ...x, ...r });
          for (const y of c) tab.cards.push({ ...y, x: y.x + r.x - x.x, y: y.y + r.y - x.y });
        } else if (keep) left.push(...c); /* a section that is too large opens up, its cards go on alone */
        else left.push(x);
      }
      for (let rest = left; rest.length; ) {
        if (tab.hidden ? this.doc.tabs.length - this.inBar.length >= this.app.info.pages : this.inBar.length >= this.app.info.tabs) {
          this.lost += rest.length;
          break;
        }
        const more = { id: this.id(), name: `${tab.name} 2`.slice(0, 16), icon: tab.icon, cards: [] },
          way = tab.hidden && this.doc.tabs[t].cards.find((x) => x.kind === "back");
        if (tab.hidden) {
          more.hidden = true;
          more.cards.push({ id: more.id + "b", kind: "back", x: 0, y: 0, w: C, h: 2, entities: [], options: {} });
          if (way) {
            if (way.options.goto) more.cards[0].options.goto = way.options.goto; /* what came after stays after it */
            way.options.goto = more.id; /* the page before leads there */
          }
        }
        this.doc.tabs.splice(++t, 0, more);
        this.cur = t;
        const next = this.doc.tabs[t],
          over = [];
        for (const x of rest) {
          const k = this.kindOf(x),
            r = this.place(x.w, x.h, ...k.least);
          if (r) next.cards.push({ ...x, ...r });
          else over.push(x);
        }
        rest = over;
      }
    }
    this.cur = Math.min(was, this.doc.tabs.length - 1);
    return changed;
  }

  /* returns whether the card has the new size; its neighbours make room */
  resize(x, r, once) {
    const least = this.kindOf(x)?.least || [1, 1];
    if (r.w < least[0] || r.h < least[1]) {
      if (once) this.app.say("This is its smallest size.");
      return false;
    }
    const section = x.kind === "section",
      kids = section ? this.kids(x) : [];
    if (!this.fits(r, [x.id, ...kids.map((q) => q.id)], section) || kids.some((q) => q.kind !== "slot" && !inside(q, this.inner({ ...x, ...r })))) {
      const { room, others } = this.around_(x, x),
        moved = section ? null : push(others, { ...x, ...r }, room);
      if (!moved) {
        if (once) this.app.say("There is no room for that.");
        return false;
      }
      if (once) this.push();
      this.give(moved);
    } else if (once) this.push();
    this.loosen();
    Object.assign(x, r);
    if (section) this.tab.cards = this.tab.cards.filter((q) => q.kind !== "slot" || !kids.includes(q) || inside(q, this.inner(x)));
    this.tidy();
    return true;
  }

  /* ---- pictures of the cards */

  look(x) {
    const a = this.area();
    return JSON.stringify([x.kind, x.w, x.h, x.entities, x.options, a.cw, a.ch, ...(x.kind === "code" ? [this.doc.code, this.tab.vars] : [])]);
  }

  askPictures(again = false) {
    clearTimeout(this.picTimer);
    this.picTimer = setTimeout(() => this.getPictures(again), again ? 0 : 70);
  }

  async getPictures(again) {
    if (!this.doc || this.mode !== "edit" || this.drag?.go) return;
    const cards = this.tab.code === undefined ? this.tab.cards.filter((x) => x.kind !== "slot") : [{ id: "page" }],
      at = this.tab.id;
    const looks = Object.fromEntries(cards.map((x) => [x.id, x.kind ? this.look(x) : this.codeLook()]));
    if ((!cards.length && !this.doc.code?.menu) || (!again && cards.length && cards.every((x) => this.pics[x.id]?.look === looks[x.id]))) return;
    const mine = ++this.ask,
      panel = this.panel.id;
    try {
      const pics = await this.app.call("draw", { panel, layout: this.doc, tab: this.cur });
      if (panel !== this.panel?.id) return;
      this.flaw = pics["!"] ? { at, words: pics["!"] } : null;
      for (const [id, src] of Object.entries(pics)) if (id !== "!") this.pics[id] = { look: looks[id], src };
      if (mine === this.ask) this.drawPapers();
    } catch (e) {
      if (mine === this.ask && !again) this.app.say(e.message);
    }
  }

  codeLook() {
    return JSON.stringify([this.doc.code, this.tab, this.doc.bar, this.doc.labels, this.doc.position]);
  }

  drawPapers() {
    const all = this.$("#page .whole"),
      now = this.pics.page;
    if (all) {
      const right = now?.look === this.codeLook();
      if (right && all.getAttribute("src") !== now.src) all.src = now.src;
      all.hidden = !right;
    }
    const bar = this.$("#page .tb img");
    if (bar && this.pics.bar && bar.getAttribute("src") !== this.pics.bar.src) bar.src = this.pics.bar.src;
    const flaw = this.$("#flaw");
    if (flaw) flaw.textContent = this.flaw?.at === this.tab.id ? this.flaw.words : "";
    for (const el of this.app.shadowRoot.querySelectorAll("#page .paper")) {
      const x = this.card(el.dataset.of),
        pic = this.pics[el.dataset.of];
      if (!x) continue;
      el.classList.toggle("wait", pic?.look !== this.look(x));
      const img = el.firstElementChild;
      if (pic && img.getAttribute("src") !== pic.src) img.src = pic.src;
      img.hidden = !pic;
    }
  }

  /* called every 20 s while the editor is open */
  tick() {
    if (this.mode === "edit" && !this.drag) this.getPictures(true);
    else if (this.mode === "code") this.code.text !== null && !this.code.changed && this.code.picture(true);
  }

  /* ---- drawing the page */

  draw() {
    if (!this.doc) return;
    const root = this.app.shadowRoot,
      had = root.activeElement?.dataset?.a;
    this.keepDraft();
    this.drawTop();
    const code = this.mode === "code";
    this.box.classList.toggle("coding", code);
    this.$("#work").hidden = code;
    this.$("#yaml").hidden = !code;
    if (code) this.code.draw();
    else {
      this.drawTabs();
      this.drawPage();
      this.drawSide();
    }
    if (this.libOf !== this.ownNames()) this.drawLib();
    this.drawSheet();
    roll(root);
    if (had && !root.activeElement) (root.querySelector(`[data-a="${CSS.escape(had)}"]:not(:disabled)`) || (had.startsWith("rm|") && this.$("#page")) || null)?.focus({ preventScroll: true });
  }

  all() {
    this.drawLib();
    this.draw();
  }

  drawTop() {
    const dirty = this.dirty(),
      on = this.panel.board === this.panel.shown,
      many = this.app.info.panels.length > 1;
    this.$("#top").innerHTML = `<span class="who">${many ? `<select id="which" aria-label="Reader">${this.app.info.panels.map((p) => `<option value="${esc(p.id)}" ${p.id === this.panel.id ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>` : `<b>${esc(this.panel.name)}</b>`}<span class="bsel">${btn("boards", `${lab(this.panel.title)}${ic("down", 16)}`, "", `aria-label="Dashboards. Now: ${esc(this.panel.title)}"`)}<small>${dirty ? "Not saved yet" : !on ? "Saved, not shown" : this.panel.online ? "On the reader" : "Saved, not connected"}</small></span></span>
<span class="seg" role="group" aria-label="Mode">${btn("mode|edit", "Edit", "", `aria-pressed="${this.mode === "edit"}"`)}${btn("mode|code", "Code", "", `aria-pressed="${this.mode === "code"}"`)}${btn("mode|try", "Try it", "", `aria-pressed="${this.mode === "try"}"`)}</span>
${btn("undo", ic("undo", 20), "ico", `aria-label="Undo" ${this.hist.length && this.mode === "edit" ? "" : "disabled"}`)}${btn("redo", ic("undo", 20, "transform:scaleX(-1)"), "ico", `aria-label="Redo" ${this.redo.length && this.mode === "edit" ? "" : "disabled"}`)}${this.mode === "code" ? "" : btn("templates", "Templates", "sec")}${dirty || on ? btn("save", "Save", "pri", dirty ? "" : "disabled") : btn(`show|${esc(this.panel.board)}`, "Show it", "pri")}`;
    const all = this.mode === "edit" ? this.bindable().length : 0,
      left = all && this.unconnected().length;
    this.$("#todo").hidden = !left;
    this.$("#todo").innerHTML = left ? `<b role="status">${all - left} of ${all} connected</b><i><u style="width:${(100 * (all - left)) / all}%"></u></i>${btn("next", "Next", "pri")}` : "";
  }

  /* the pages as a tree: what belongs to a tab stands under it */
  drawTabs() {
    const { tree: all, loose } = tree(this.doc),
      some = this.doc.tabs.some((t) => t.hidden),
      open = new Set(this.unconnected().map((q) => q.i)),
      row = ({ tab: t, deep, linked }) => {
        const i = this.doc.tabs.indexOf(t),
          note = t.window ? "Window" : !linked ? "Nothing opens it yet" : "";
        return `<div class="tr" style="--deep:${Math.min(deep, 4)}">${deep ? '<i class="twig"></i>' : ""}${btn("tab|" + i, ic(t.window ? "layers" : t.icon, 20) + lab(t.name) + (note ? `<small>${note}</small>` : "") + (t.code === undefined ? "" : ic("code", 16)) + (open.has(i) ? '<i class="left" title="Some cards need a device"></i>' : ""), "tn", `${i === this.cur ? 'aria-current="true"' : ""} ${note ? `aria-label="${esc(t.name)}. ${note}"` : ""}`)}${deep || t.hidden ? "" : btn("newpage|" + esc(t.id), ic("plus", 18), "ico", `aria-label="Add a page to “${esc(t.name)}”" title="Add a page to “${esc(t.name)}”"`)}</div>`;
      },
      pages = loose.filter((x) => !x.tab.window && !x.linked),
      shared = loose.filter((x) => x.tab.window || x.linked);
    let h = `<h4>${this.inBar.length > 1 ? `Tabs, at the ${this.doc.bar} of the screen` : "The page of the reader"}${some ? "<small>and the pages that open from them</small>" : ""}</h4>`;
    for (const x of all) h += row(x);
    h += btn("newtab", ic("plus", 18) + "Tab", "tn new");
    if (pages.length) h += `<h4>Pages that nothing opens yet<small>choose a card and set “A tap opens”</small></h4>${pages.map(row).join("")}`;
    if (shared.length) h += `<h4>Opened from all pages</h4>${shared.map(row).join("")}`;
    this.$("#tabs").innerHTML = this.mode === "try" ? '<span class="note">Nothing in your home is switched here.</span>' : h;
  }

  /* pixels of the browser in a millimetre of the reader */
  scale() {
    const work = this.$("#work"),
      narrow = this.app.clientWidth < 700,
      g = this.grid,
      beside = !narrow && this.mode === "edit" && work.clientWidth > 640; /* the tree of pages stands at the left */
    work.classList.toggle("two", beside);
    const wide = work.clientWidth - (narrow ? 20 : beside ? 292 : 48),
      high = narrow ? 9999 : Math.max(380, work.clientHeight - (beside ? 40 : 150));
    return Math.min(wide / (g.width + 13), high / (g.height + 13), 6);
  }

  drawPage() {
    const M = (this.M = this.scale()),
      px = (n) => (n * M).toFixed(2) + "px",
      g = this.grid,
      a = this.area(),
      edit = this.mode === "edit",
      at = (x) => Object.entries(this.css(x)).map(([k, v]) => `${k}:${v}`).join(";"),
      bin = (x) => `<button type="button" class="rm" data-a="rm|${esc(x.id)}" aria-label="Delete “${esc(this.called(x))}”" title="Delete">${ic("trash", 18)}</button>`;
    const fresh = Date.now() - (this.fresh?.at || 0) < 1400 ? this.fresh.ids : [],
      mark = (x) => (this.needy(x) ? `<span class="ask"><b>${x.w * a.cw * M < 84 ? ic("plus", 18) : esc(this.kindOf(x).ask)}</b></span>` : fresh.includes(x.id) ? `<span class="ok">${ic("ok", 26)}</span>` : ""),
      open = new Set(edit ? this.unconnected().map((q) => q.i) : []);
    let inner = "";
    if (edit && this.tab.code !== undefined) {
      inner = '<img class="whole" alt="The page as on the reader" hidden>';
    } else if (edit) {
      const cards = [...this.tab.cards].sort((p, q) => (q.kind === "section") - (p.kind === "section"));
      inner = `<div class="chess" style="left:${px(a.x)};top:${px(a.y)};width:${px(a.C * a.cw)};height:${px(a.R * a.ch)};background-size:${px(2 * a.cw)} ${px(2 * a.ch)}"></div>`;
      for (const x of cards)
        inner +=
          x.kind === "slot"
            ? `<div class="it slot" data-id="${esc(x.id)}" style="${at(x)}"><button type="button" class="plus" data-place="${esc(x.id)}" aria-label="Fill this place">${ic("plus", 22)}</button>${bin(x)}</div>`
            : `<div class="it ${x.kind === "section" ? "secn" : ""} ${this.sel === x.id ? "on" : ""} ${this.drag?.bad && this.drag.id === x.id ? "bad" : ""} ${this.needy(x) ? "need" : ""}" data-id="${esc(x.id)}" data-kind="${x.kind}" style="${at(x)}"><div class="paper" data-of="${esc(x.id)}" ${x.kind === "section" || x.options.widget ? "" : `style="clip-path:inset(${px(0.7)})"`}><img alt="" hidden></div>${mark(x)}${bin(x)}${this.sel === x.id ? '<b class="grip" data-grip="1"></b>' : ""}</div>`;
      for (const r of [this.ghost, this.pick?.r]) if (r) inner += `<div class="ghost ${r.bad ? "bad" : ""}" style="${at(r)}"></div>`;
      if (!this.tab.cards.length && !this.pick && !this.drag)
        inner += `<div class="start"><b>This page is empty</b>${this.doc.tabs.every((t) => !t.cards.length && t.code === undefined) ? `${btn("templates", "Start with a template", "pri")}<span>Or tap a square and choose a card. Or begin with places:</span>` : "<span>Tap a square, or drag over several, and choose what goes there. Or begin with places:</span>"}<div>${btn("places|1", "One section")}${btn("places|2", "Two sections")}${btn("places|3", "Clock and sections")}${btn("places|4", "Eight places")}</div>${btn("tocode", "Write it as code")}</div>`;
    }
    if (edit) {
      if (this.bar && !(this.tab.full && this.tab.code !== undefined) && !this.tab.window) {
        const pic = this.doc.labels === "icon" ? 7 : 5;
        inner += `<div class="tb ${this.bar} ${this.doc.code?.menu ? "own" : ""}" style="height:${px(this.app.info.bar + (this.doc.code?.menu ? 1 : 0))}">${this.doc.code?.menu ? '<img alt="">' : ""}${this.doc.tabs.map((t, i) => t.hidden ? "" : `<button type="button" data-tab="${i}" style="border-radius:${px(1.8)}" ${i === this.cur ? 'aria-current="true"' : ""} aria-label="${esc(t.name)}">${this.doc.code?.menu ? "" : this.doc.labels !== "name" ? ic(t.icon, (pic * M).toFixed(1)) : ""}${this.doc.labels !== "icon" && !this.doc.code?.menu ? `<span style="font-size:${px(Math.min(3.2, g.width / this.inBar.length / 4.6))}">${esc(t.name)}</span>` : ""}${open.has(i) ? '<i class="left"></i>' : ""}</button>`).join("")}</div>`;
      }
    } else if (this.trial) {
      const k = (g.width * M) / this.trial.width;
      inner = `<img alt="The page as on the reader" src="${this.trial.image}">${this.trial.areas.map(([id, x, y, w, h, , press]) => `<button type="button" class="hot ${press ? "press" : ""}" data-hot="${id}" aria-label="Touch" style="left:${x * k}px;top:${y * k}px;width:${w * k}px;height:${h * k}px"></button>`).join("")}`;
    }
    this.$("#dev").innerHTML = `<div class="case" style="padding:${px(6)}"><div class="page ${edit && this.tab.code === undefined ? "edit" : ""}" id="page" tabindex="${edit ? 0 : -1}" aria-label="Page of the reader" style="width:${px(g.width)};height:${px(g.height)}">${inner}</div></div>`;
    if (edit) {
      this.drawPapers();
      this.askPictures();
    }
  }

  /* while something is dragged the page is not made anew, so that the others glide to their new places */
  glide(ghost, lift) {
    const page = this.$("#page");
    page.classList.add("moving");
    for (const el of page.querySelectorAll(".it")) {
      const x = this.card(el.dataset.id);
      if (!x) continue;
      const own = lift?.ids.includes(x.id);
      el.classList.toggle("lift", !!own);
      if (!own) Object.assign(el.style, this.css(x));
      else el.style.transform = `translate(${lift.dx}px,${lift.dy}px)`;
    }
    let g = page.querySelector(".ghost");
    if (!ghost) return g?.remove();
    if (!g) page.append((g = Object.assign(document.createElement("div"), { className: "ghost" })));
    g.classList.toggle("bad", !!ghost.bad);
    Object.assign(g.style, this.css(ghost));
  }

  /* what a card is called for a person */
  called(x) {
    return x.options.name || x.options.title || (x.options.widget && Object.values(x.options.with || {}).map((v) => this.ent[v]?.name).find(Boolean)) || (x.entities.length === 1 && this.ent[x.entities[0]]?.name) || (x.kind === "slot" ? "Empty place" : this.kindOf(x)?.name || "Card");
  }

  widgetButton(kind, action) {
    const k = this.kind(kind),
      sample = this.samples.kinds[kind];
    return `<button type="button" class="wb" data-a="${action}|${kind}" ${action === "lib" ? `data-drag="${kind}"` : ""}><span class="mini">${sample ? `<img alt="" src="${sample}" draggable="false">` : this.pic(k.icon, 34)}</span><b>${esc(k.name)}</b><small>${esc(k.hint)}</small></button>`;
  }

  deviceRow(e, action, more = "") {
    return `<button type="button" class="er" data-a="${action}|${esc(e.id)}" ${action === "libdev" ? `data-dragdev="${esc(e.id)}"` : ""} ${more}>${ic(e.icon, 22)}<span><b>${lab(e.name)}</b><small>${lab(e.id)}</small></span><em>${esc(e.text)}</em></button>`;
  }

  ownNames() {
    return Object.entries(this.doc?.code?.widgets || {}).map(([id, w]) => [id, w.name, w.icon, w.hint].join()).join();
  }

  widgets(action, skip = []) {
    const q = this.query.toLowerCase(),
      own = Object.entries(this.doc?.code?.widgets || {}).filter(([, w]) => (w.name + w.hint).toLowerCase().includes(q));
    return (
      (own.length ? `<details class="own" ${own.length < 9 || q || this.ownOpen ? "open" : ""}><summary>Of this dashboard <small>${own.length}</small></summary><div class="wg ${action === "choose" ? "big" : ""}">${own.map(([id]) => this.widgetButton("w:" + id, action)).join("")}</div></details>` : "") +
      this.app.info.groups
        .map((group) => {
          const found = Object.entries(this.app.info.kinds).filter(([id, k]) => k.group === group && !skip.includes(id) && (k.name + k.hint).toLowerCase().includes(q));
          return found.length ? `<h4>${group}</h4><div class="wg ${action === "choose" ? "big" : ""}">${found.map(([id]) => this.widgetButton(id, action)).join("")}</div>` : "";
        })
        .join("") || '<p class="mut">Nothing found.</p>'
    );
  }

  /* what a widget of the dashboard asks for */
  widgetSide(x, k) {
    const has = x.options.with || {};
    let h = k.hint ? `<p class="mut">${esc(k.hint)}</p>` : "";
    for (const [id, f] of Object.entries(k.fields)) {
      const v = has[id] ?? f.default,
        name = esc(f.name || id),
        choose = (list) => `<select data-with="${esc(id)}" aria-label="${name}">${list.map(([key, one]) => `<option value="${esc(key)}" ${String(v) === key ? "selected" : ""}>${esc(one)}</option>`).join("")}</select>`;
      if (f.type === "switch") h += field(name, seg(`wset|${id}`, { 0: "No", 1: "Yes" }, v ? 1 : 0));
      else if (f.type === "choice") h += field(name, choose(Object.entries(f.options)));
      else if (f.type === "page") h += field(name, choose([["", "Nothing"], ...this.goals.map((t) => [t.id, t.name])]) + this.jump(v));
      else if (f.type === "icon") h += field(name, btn(`icons|with ${id}`, (v ? this.pic(v, 24) : "") + "Choose", "sec"));
      else if (f.type === "entity" || f.type === "entities") h += `<div class="f"><span>${name}</span>${[v].flat().filter(Boolean).map((e) => this.deviceRow(this.ent[e] || { id: e, name: e, area: "", text: "Not found", icon: "alert" }, `wdev|${id}`)).join("")}${btn(`wdev|${id}`, "Choose", "sec")}</div>`;
      else h += field(name, `<input type="${f.type === "number" ? "number" : "text"}" step="any" maxlength="200" data-with="${esc(id)}" value="${esc(v)}" aria-label="${name}">`);
    }
    return `${h}<p class="err" id="flaw" role="status"></p><p>${btn(`wcode|${k.own}`, ic("code", 20) + "Open its code", "sec")}</p>`;
  }

  with(x, id, value) {
    x.options.with = { ...x.options.with, [id]: value };
  }

  devices(list, action, more) {
    const q = this.query.toLowerCase(),
      groups = {};
    let count = 0;
    for (const e of list) if ((e.name + " " + e.area + " " + e.id).toLowerCase().includes(q) && ++count <= 200) (groups[e.area || "Everywhere"] ??= []).push(e);
    return (
      Object.entries(groups)
        .map(([area, found]) => `<h4>${esc(area)}</h4>${found.map((e) => this.deviceRow(e, action, more ? more(e) : "")).join("")}`)
        .join("") + (count > 200 ? '<p class="mut">There are more. Type a part of the name.</p>' : "") || '<p class="mut">Nothing found.</p>'
    );
  }

  drawLib() {
    const own = this.$("#libbody details.own");
    if (own && !this.query) this.ownOpen = own.open;
    this.libOf = this.ownNames();
    this.$("#libbody").innerHTML = this.libTab === "widgets" ? this.widgets("lib") : this.devices(Object.values(this.ent), "libdev");
    this.$("#libseg").innerHTML = this.libTabs();
    roll(this.$("#lib"));
  }

  libTabs() {
    return btn("libtab|widgets", "Widgets", "", `aria-pressed="${this.libTab === "widgets"}"`) + btn("libtab|devices", "My devices", "", `aria-pressed="${this.libTab === "devices"}"`);
  }

  found(card) {
    return card.entities.map((id) => this.ent[id] || { id, name: id, area: "", text: "Not found", icon: "alert" });
  }

  drawSide() {
    const x = this.mode === "edit" && this.chosen;
    this.$("#side").innerHTML = this.mode === "try" ? `<h3>Try it</h3><p class="mut">Tap lamps, lists and tabs as on the reader. It only pretends: nothing in your home is switched, and the page stays as it is.</p>${btn("mode|edit", "Back to editing", "pri")}` : x ? this.cardSide(x) : this.tabSide();
  }

  cardSide(x) {
    const k = this.kindOf(x),
      o = x.options,
      E = this.found(x),
      room = this.rooms.find((r) => r.id === o.area),
      steps = (label, action, value) => `<span class="stp">${btn(`${action}|-1`, "−", "", `aria-label="${label} less"`)}<b>${value}</b>${btn(`${action}|1`, "+", "", `aria-label="${label} more"`)}</span>`,
      input = (id, value, most, hint) => `<input type="text" id="${id}" maxlength="${most}" value="${esc(value)}" placeholder="${esc(hint)}" aria-label="${id.slice(2)}">`;
    let h = `<h3>${this.pic(k.icon, 22)}${esc(k.name)}</h3>`;
    if (x.kind === "page") h += field("Opens", btn("target", lab(this.doc.tabs.find((t) => t.id === o.goto)?.name || room?.name || "Choose a page"), "sec " + (this.needy(x) ? "need" : "")) + this.jump(o.goto));
    if (k.domains.length && x.kind !== "room") h += `<div class="f"><span>${x.kind === "page" ? "Tells how these are" : x.kind === "back" ? "Shows beside the name" : k.many ? "Connected to" : x.kind === "list" ? "List" : "Device"}</span>${E.map((e) => this.deviceRow(e, "change")).join("")}${btn("change", E.length ? (k.many ? "Choose others" : "Change") : k.many ? "Choose…" : "Choose a device", "sec " + (E.length || k.free ? "" : "need"))}</div>`;
    if (k.room) {
      h += field("Room", btn("change", lab(o.area ? room?.name || o.area : "Choose a room"), "sec " + (this.needy(x) ? "need" : "")));
      h += `<div class="f"><span>Lamps and thermometer</span>${E.map((e) => this.deviceRow(e, "lamps")).join("")}${E.length && o.area && (x.entities.every((id) => id.startsWith("sensor.")) || !x.entities.some((id) => id.startsWith("sensor."))) ? `<small>${x.entities.some((id) => id.startsWith("sensor.")) ? "And all lamps of the room" : "And the temperature of the room"}</small>` : ""}<span class="row">${btn("lamps", E.length ? "Choose others" : "All of the room", "sec")}${E.length && o.area ? btn("alllamps", "All of the room", "sec") : ""}</span></div>`;
    }
    if (k.own) h += this.widgetSide(x, k);
    else if (x.kind === "code") h += `<div class="f"><span>Code</span><textarea id="f-code" class="mono" rows="14" wrap="off" spellcheck="false" autocapitalize="off" autocorrect="off" aria-label="Code of the card">${esc(o.code)}</textarea><p class="err" id="flaw" role="status"></p><small>w and h are the size of the card.</small><span class="row">${btn("yguide", "How to write it", "sec")}</span></div>`;
    else if (x.kind === "section") h += field("Title", input("f-title", o.title, 30, "No title"));
    else if (x.kind === "text") h += field("Text", input("f-text", o.text, 80, "")) + field("Size", seg("opt|size", { s: "Small", m: "Medium", l: "Large" }, o.size || "m")) + field("Side", seg("opt|align", { left: "Left", centre: "Middle" }, o.align || "left"));
    else if (!["clock", "date", "line", "weather", "screen"].includes(x.kind)) h += field("Name", input("f-name", o.name, 30, (x.kind === "back" && this.tab.name) || (x.kind === "page" && this.doc.tabs.find((t) => t.id === o.goto)?.name) || room?.name || (E.length === 1 ? E[0].name : k.name)));
    if (Object.keys(k.looks).length) h += field("Look", seg("opt|look", k.looks, o.look));
    if (["tile", "action", "light", "room", "page", "climate", "cover", "lock", "vacuum", "media", "graph"].includes(x.kind)) h += field("Icon", `<span class="row">${btn("icons|w", ic(o.icon || E[0]?.icon || k.icon, 24) + "Choose", "sec")}${o.icon ? btn("noicon", "Usual icon", "sec") : ""}</span>`);
    if (NO_FRAME.includes(x.kind)) h += field("Frame", seg("box", { 0: "None", 1: "Frame" }, o.box ? 1 : 0));
    if (k.goes && x.kind !== "page" && o.look !== "modes") {
      const usual = x.kind === "room" ? (o.area ? "Everything in the room" : "Nothing") : x.kind === "back" ? "Nothing" : x.kind === "tile" ? "What is chosen below" : "Nothing more",
        pages = this.goals;
      h += field(x.kind === "back" ? "Arrow to a next page" : x.kind === "room" ? "A tap on the name opens" : "A tap opens", `<select id="f-goto" aria-label="Page"><option value="">${usual}</option>${pages.map((t) => `<option value="${esc(t.id)}" ${t.id === o.goto ? "selected" : ""}>${t.hidden ? "Page" : "Tab"}: ${esc(t.name)}</option>`).join("")}<option value="+">${x.kind === "room" && o.area ? "An own page of this room, to change" : "A new page"}</option></select>${this.jump(o.goto)}`);
    }
    if (x.kind === "room")
      for (const [key, name] of [["run_dim", "Dim"], ["run_bright", "Bright"], ["run_off", "Off"]]) h += field(name, `<span class="row">${btn(`runs|${key}`, lab(o[key] ? this.ent[o[key]]?.name || o[key] : key === "run_off" ? "Turns the lamps off" : `Lamps to ${key === "run_dim" ? 30 : 100}%`), "sec")}</span>`, key === "run_off" && o[key] ? "And turns off what is still on." : "");
    if (x.kind === "action") h += field("Ask first", seg("ask", { 0: "No", 1: "Yes" }, o.ask ? 1 : 0));
    if (["tile", "light"].includes(x.kind) && !o.goto && (x.kind === "tile" || o.look === "tile")) h += field("When tapped", seg("opt|tap", { switch: "Switch", open: "Open", none: "Nothing" }, o.tap || "switch"), "“Open” shows its brightness and other controls.");
    h += field("Size in squares", `<span class="row"><span class="size">Wide ${steps("Wide", "grow|w", x.w)}</span><span class="size">High ${steps("High", "grow|h", x.h)}</span></span>`);
    if (this.goals.some((t) => t.code === undefined)) h += field("Move to tab", `<select id="f-tab">${this.doc.tabs.map((t, i) => t.code !== undefined ? "" : `<option value="${i}" ${i === this.cur ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select>`);
    return h + `<div class="row end">${btn("dup", "Copy", "sec")}${x.kind === "section" && this.kids(x).some((q) => q.kind !== "slot") ? btn("delall", "Delete with cards", "sec red") : ""}${btn("del", "Delete", "sec red")}</div>`;
  }

  tabSide() {
    const t = this.tab,
      n = this.inBar.length,
      at = this.inBar.indexOf(t),
      own = t.code !== undefined,
      from = openers(this.doc, t.id),
      all = everywhere(this.doc).has(t.id);
    return `<h3>${ic(t.window ? "layers" : t.icon, 22)}${t.window ? "Window" : t.hidden ? "Page" : "Tab"}</h3>${own ? `<p class="mut">Written as code. The picture shows it with the present states of your home.</p><p class="err" id="flaw" role="status"></p><p>${btn("mode|code", ic("code", 20) + "Open the code", "pri")}</p>` : ""}${field("Name", `<input type="text" id="t-name" maxlength="16" value="${esc(t.name)}" aria-label="Name of the tab">`)}${t.window ? "" : field("Icon", btn("icons|t", ic(t.icon, 24) + "Choose", "sec"))}
${t.hidden ? field("Opened from", from.length ? `<span class="row">${from.map((q) => btn(`tab|${this.doc.tabs.indexOf(q)}`, ic(q.icon, 18) + lab(q.name), "sec")).join("")}</span>` : `<p class="mut">${all ? "The code that all pages share, or a program." : t.window ? "No page yet. A code opens it with open()." : "Nothing yet. Choose a card on another page and set “A tap opens”."}</p>`) : ""}
${t.hidden && !t.window ? field("Belongs to the tab", `<select id="t-under" aria-label="Belongs to the tab"><option value="">${from.length ? "The one it opens from" : "None"}</option>${this.inBar.map((q) => `<option value="${esc(q.id)}" ${q.id === t.under ? "selected" : ""}>${esc(q.name)}</option>`).join("")}</select>`) : ""}
<div class="row">${own ? "" : btn("addcard", ic("plus", 18) + "Add a card", "sec")}${t.hidden ? btn("deltab", t.window ? "Delete window" : "Delete page", "sec red") : n > 1 ? btn("shift|-1", "Move left", "sec", at ? "" : "disabled") + btn("shift|1", "Move right", "sec", at < n - 1 ? "" : "disabled") + btn("deltab", "Delete tab", "sec red") : ""}</div>
${!t.window && (t.hidden || n > 1) ? field("In the tab bar", seg("inbar", { 1: "Yes", 0: "No, another page opens it" }, t.hidden ? 0 : 1)) : ""}
<h3>Tab bar</h3>${n > 1 ? field("Place", seg("bar", { bottom: "Bottom", top: "Top" }, this.doc.bar)) + field("Shows", seg("labels", { both: "Icon and name", name: "Name", icon: "Icon" }, this.doc.labels)) : `<p class="mut">Appears by itself when there are two tabs or more.</p><p>${btn("newtab", "Add a tab", "sec")}</p>`}
<h3>Screen</h3><p class="mut">${esc(this.panel.device.model)}, ${this.panel.device.inches}″, ${this.grid.columns} × ${this.grid.rows} squares</p>${this.panel.device.turns ? field("Position", seg("pos", { up: "Upright", side: "Sideways" }, this.doc.position)) : '<p class="mut">Turn the device itself to use it upright or sideways, then take over its size under “Readers”.</p>'}
<h3>Time</h3>${field("Clock", seg("time|clock", { "": "As in your country", 24: "19:50", 12: "7:50 PM" }, this.doc.clock || ""))}${field("The week begins on", seg("time|week", { "": "As in your country", monday: "Monday", sunday: "Sunday" }, this.doc.week || ""))}`;
  }

  drawSheet() {
    const P = this.pick,
      el = this.$("#sheet");
    if (!P) {
      if (el.dataset.of === "editor") {
        el.hidden = true;
        el.innerHTML = "";
        el.dataset.of = "";
      }
      return;
    }
    const field1 = el.dataset.of === "editor" && el.dataset.s === P.s && this.$("#b-name"),
      typing = field1 && this.app.shadowRoot.activeElement === field1 && [field1.selectionStart, field1.selectionEnd];
    if (field1) {
      P.name = field1.value; /* what was typed stays when news arrive */
      P.to = this.$("#b-to")?.value;
    }
    let title = "",
      body = "",
      foot = "",
      find = `<input type="search" id="sq" placeholder="Search" aria-label="Search" value="${esc(this.query)}">`;
    if (P.s === "widget") {
      title = "What goes here?";
      find += `<span class="seg">${this.libTabs()}</span>`;
      body = this.libTab === "widgets" ? this.widgets("choose", P.inSection ? ["section"] : []) : this.devices(Object.values(this.ent), "chooseDev");
    } else if (P.s === "device") {
      const k = P.wants || this.kind(P.kind),
        list = Object.values(this.ent).filter((e) => !k.domains.length || k.domains.includes(e.id.split(".")[0]));
      title = P.wants ? k.name : P.kind === "list" ? "Which list?" : P.kind === "agenda" ? "Which calendars?" : k.many ? "Which sensors?" : `Which device for “${k.name}”?`;
      body = list.length ? this.devices(list, k.many ? "toggle" : "device", k.many ? (e) => `role="checkbox" aria-checked="${P.e.includes(e.id)}"` : null) : `<p>There is nothing of this kind in your Home Assistant yet.</p><p class="mut">${P.kind === "list" ? "Add an integration with to-do lists, such as AnyList, Todoist, Bring! or Local to-do, and it appears here." : P.kind === "agenda" ? "Add an integration with calendars, such as Google Calendar, CalDAV or Local calendar, and it appears here." : "Add the device in Home Assistant, and it appears here."}</p>`;
      if (["list", "agenda"].includes(P.kind) && list.length) body += `<p class="mut">Another ${P.kind === "list" ? "list" : "calendar"}? Add its integration in Home Assistant, and it appears here.</p>`;
      body += `<p><a href="/config/integrations/dashboard" data-nav="/config/integrations/dashboard">Open the integrations</a></p>`;
      if (k.many) foot = btn("devices", P.e.length ? `Use ${P.e.length}` : k.free ? "Use none" : "Choose at least one", "pri", P.e.length || k.free ? "" : "disabled");
      if (P.edit && !P.wants && this.card(P.edit) && this.needy(this.card(P.edit))) foot = btn("unwanted", "Delete this card", "sec red") + foot;
    } else if (P.s === "goto") {
      title = "What does it open?";
      find = "";
      const row = (action, icon, name, small) => `<button type="button" class="er" data-a="${esc(action)}">${ic(icon, 22)}<span><b>${esc(name)}</b><small>${esc(small)}</small></span></button>`,
        pages = this.goals;
      body = row("togo|+", "plus", "A new page", "Empty, for the cards you choose") + (pages.length ? "<h4>Pages and tabs</h4>" : "") + pages.map((t) => row(`togo|t|${t.id}`, t.icon, t.name, t.hidden ? "Page" : "In the tab bar")).join("") + (this.rooms.length ? "<h4>Rooms</h4>" : "") + this.rooms.map((r) => row(`togo|r|${r.id}`, "sofa", r.name, "Everything in it, made by itself")).join("");
    } else if (P.s === "run") {
      title = `What does “${{ run_off: "Off", run_dim: "Dim", run_bright: "Bright" }[P.key]}” start?`;
      body = this.devices(Object.values(this.ent).filter((e) => RUN.includes(e.id.split(".")[0])), "runwith");
      foot = btn("runwith|", "Only the lamps", "sec");
    } else if (P.s === "match") {
      title = "Some devices have other names here";
      find = "";
      const row = (id, name, now) => `<button type="button" class="er" data-a="match|${esc(id)}">${ic(now ? "ok" : "alert", 22)}<span><b>${esc(name)}</b><small>${esc(now ? (this.ent[now]?.name || this.rooms.find((r) => r.id === now)?.name || now) + (now.includes(".") ? ` (${now})` : "") : `${id}: not found here`)}</small></span><em>${now ? "Change" : "Choose"}</em></button>`;
      body = `<p class="mut">The file is from another home. Choose which device takes the place of each one. What you leave out can be chosen later on its card.</p>${P.rooms.map((id) => row(id, P.file.rooms[id] || id, P.map[id])).join("")}${P.lost.map((id) => row(id, P.file.names[id] || id, P.map[id])).join("")}`;
      foot = btn("pour", "Open the dashboard", "pri");
    } else if (P.s === "swap") {
      title = `Instead of “${P.from.file.names[P.id] || P.from.file.rooms[P.id] || P.id}”`;
      const kinds = [...(used(P.from.file.doc, this.isDevice).devices[P.id] || [])],
        fits = (e) => kinds.every((kind) => (kind === "action" ? RUN : kind === "code" ? [P.id.split(".")[0]] : this.kind(kind)?.domains || []).includes(e.id.split(".")[0]));
      body = P.id.includes(".") ? this.devices(Object.values(this.ent).filter(fits), "swap") : this.rooms.map((r) => `<button type="button" class="er" data-a="swap|${esc(r.id)}">${ic("sofa", 22)}<span><b>${esc(r.name)}</b></span></button>`).join("");
      foot = btn("swap|", "Leave it out", "sec");
    } else if (P.s === "room") {
      title = "Which room?";
      find = "";
      foot = btn("noroom", "No room: choose lamps myself", "sec");
      body = this.rooms.map((r) => `<button type="button" class="er" data-a="room|${esc(r.id)}">${ic("sofa", 22)}<span><b>${esc(r.name)}</b><small>${esc(r.lights.join(", ") || "No lamps")}</small></span></button>`).join("") || "<p>There are no areas in your Home Assistant yet.</p>";
    } else if (P.s === "icon") {
      title = "Choose an icon";
      const q = this.query.toLowerCase();
      body = `<div class="ig">${Object.entries(this.app.info.choice)
        .filter(([id, name]) => icons[id] && (name + id).toLowerCase().includes(q))
        .map(([id, name]) => btn("icon|" + id, ic(id, 30) + `<small>${esc(name)}</small>`))
        .join("")}</div>`;
    } else if (P.s === "templates") {
      title = "Templates";
      find = "";
      body = `<p class="mut">The page is set up as in the picture. Then tap the yellow cards and choose your own devices. You can change all of it.${this.doc.tabs.some((t) => t.cards.length || t.code !== undefined) ? " A template takes the place of the present pages; Undo brings them back." : ""}</p><div class="exs">${this.samples.templates.map((x, i) => `<button type="button" class="ex" data-a="template|${i}"><img alt="" src="${x.image}"><b>${esc(x.name)}</b><small>${esc(x.hint)}</small></button>`).join("")}</div>`;
    } else if (P.s === "boards") {
      title = `Dashboards of ${this.panel.name}`;
      find = "";
      body =
        this.panel.boards
          .map((b) => {
            const on = b.id === this.panel.shown,
              cards = b.layout.tabs.flatMap((t) => t.cards).filter((x) => x.kind !== "slot" && x.kind !== "section").length,
              tabs = b.layout.tabs.filter((t) => !t.hidden).length,
              own = b.layout.tabs.filter((t) => t.code !== undefined).length;
            return `<div class="bd" ${b.id === this.panel.board ? 'aria-current="true"' : ""}><button type="button" class="bdn" data-a="board|${b.id}">${ic(b.layout.tabs[0].icon, 24)}<span><b>${esc(b.name)}</b><small>${on ? "On the reader now · " : ""}${tabs > 1 ? `${tabs} tabs, ` : ""}${own ? `${own} ${own === 1 ? "page" : "pages"} of code${cards ? ", " : ""}` : ""}${cards || !own ? `${cards} ${cards === 1 ? "card" : "cards"}` : ""}</small></span></button><span class="bdo">${on ? "" : btn(`show|${b.id}`, "Show", "sec")}${btn(`bname|${b.id}`, ic("pen", 20), "ico", `aria-label="Rename ${esc(b.name)}"`)}${btn(`bcopy|${b.id}`, ic("layers", 20), "ico", `aria-label="Copy ${esc(b.name)}"`)}${this.panel.boards.length > 1 ? btn(`bdel|${b.id}`, ic("trash", 20), "ico", `aria-label="Delete ${esc(b.name)}"`) : ""}</span></div>`;
          })
          .join("") + '<p class="mut">The reader shows one of them. Change it here, with a button on the reader (add the card “Switch or device” and choose “Dashboard” of this reader), or from an automation.</p>';
      foot = btn("bsave", "Save to a file", "sec") + btn("bopen", "Open a file", "sec") + btn("bnew", ic("plus", 18) + "New dashboard", "pri");
    } else if (P.s === "trust") {
      title = "This dashboard has code";
      find = "";
      body = `<p>Code can read everything in your home and switch everything, as you can. Open it only when it is from you or from somebody you trust.</p>`;
      foot = btn("close", "Leave it", "sec") + btn("trust", "Open it", "pri");
    } else if (P.s === "bname") {
      const others = this.app.info.panels;
      title = P.do === "add" ? "New dashboard" : P.do === "copy" ? `Copy “${this.board(P.id)?.name}”` : "Rename";
      find = "";
      body = field("Name", `<input type="text" id="b-name" maxlength="30" value="${esc(P.name)}" placeholder="Evening" aria-label="Name of the dashboard">`);
      if (P.do === "copy" && others.length > 1) body += field("For the reader", `<select id="b-to" aria-label="For the reader">${others.map((p) => `<option value="${esc(p.id)}" ${p.id === (P.to || this.panel.id) ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>`, "On another screen size the cards find new places.");
      foot = btn("bdone", P.do === "add" ? "Make it" : P.do === "copy" ? "Copy" : "Rename", "pri");
    } else if (P.s === "bdel") {
      title = `Delete “${this.board(P.id)?.name}”?`;
      find = "";
      body = `<p>${P.id === this.panel.shown ? `The reader shows “${esc(this.panel.boards.find((b) => b.id !== P.id)?.name)}” then. ` : ""}This cannot be undone.</p>`;
      foot = btn("boards", "Keep it", "sec") + btn("bgone", "Delete", "pri");
    } else if (P.s === "lost") {
      title = "Some cards have no place";
      find = "";
      body = `<p>The screen of this reader has fewer squares now. ${this.lost} ${this.lost > 1 ? "cards" : "card"} of the saved pages did not fit on the tabs and would be gone.</p>`;
      foot = btn("close", "Not now", "sec") + btn("without", "Save without them", "pri");
    } else if (P.s === "conflict") {
      title = "Changed somewhere else";
      find = "";
      body = "<p>Somebody saved this reader’s pages while you were editing them.</p>";
      foot = btn("theirs", "Take the saved pages", "sec") + btn("mine", "Save mine over them", "pri");
    }
    const code = this.code.sheet(P);
    if (code) [title, body, foot, find] = [code.title, code.body, code.foot || "", ""];
    const active = this.app.shadowRoot.activeElement?.id === "sq",
      same = el.dataset.s === P.s && el.dataset.of === "editor",
      scroll = this.$("#sheet .sb")?.scrollTop || 0;
    el.dataset.s = P.s;
    el.dataset.of = "editor";
    el.hidden = false;
    el.innerHTML = dialog(title, body, { back: P.s === "device" && P.from ? "again" : P.s === "bname" ? "boards" : P.s === "swap" ? "matching" : "", foot, find, small: ["conflict", "lost", "bname", "bdel", "boards", "trust", "ybad"].includes(P.s) });
    roll(el);
    if (same) this.$("#sheet .sb").scrollTop = scroll;
    if (P.s === "bname" && (typing || !same)) {
      const i = this.$("#b-name");
      i.focus({ preventScroll: true });
      if (typing) i.setSelectionRange(...typing);
      else i.select();
    } else if (active) {
      const i = this.$("#sq");
      i?.focus();
      i?.setSelectionRange(i.value.length, i.value.length);
    } else if (!same) this.$("#sheet .sh1 [data-a=close]")?.focus({ preventScroll: true });
  }

  /* ---- choosing */

  suits(id) {
    return BY_DOMAIN[id.split(".")[0]] || "tile";
  }

  openPick(r, inSection) {
    if (this.tab.code !== undefined) return void this.add("text", null);
    this.pick = { s: "widget", r, inSection };
    this.query = "";
    this.libTab = "widgets";
  }

  start(kind, r) {
    const k = this.kind(kind);
    this.query = "";
    if (kind === "page") this.pick = { s: "goto", kind, r };
    else if (k.domains.length && !k.free) this.pick = { s: "device", kind, r, e: [], from: this.pick?.s === "widget", inSection: this.pick?.inSection };
    else if (k.room) this.pick = { s: "room", kind, r };
    else {
      this.pick = { r };
      this.finish(kind);
    }
  }

  finish(kind, entities = [], options = {}) {
    const P = this.pick;
    this.push();
    if (P.wants) {
      const x = this.card(P.edit);
      if (x) this.with(x, P.field, P.wants.many ? entities : entities[0]);
      this.pick = null;
      this.query = "";
      return;
    }
    if (P.edit) {
      const x = this.card(P.edit);
      if (x) {
        const was = this.needy(x);
        x.entities = entities;
        Object.assign(x.options, options);
        if (was && !this.needy(x)) this.connected(x.id);
      }
    } else if (!this.add(kind, P.r, entities, options)) this.hist.pop();
    this.pick = null;
    this.query = "";
  }

  connected(id) {
    this.fresh = { ids: [id], at: Date.now() };
    this.advance(id);
  }

  async save(rev = this.panel.rev, without = false) {
    if (this.saving) return;
    if (this.mode === "code") {
      const right = await this.code.read();
      if (right === null || this.saving) return;
      if (!right) return this.app.say("The code has a mistake. Correct it, then save.");
    }
    if (this.lost && !without) {
      this.pick = { s: "lost", rev };
      this.draw();
      return;
    }
    const id = this.panel.id,
      board = this.panel.board,
      here = () => this.panel?.id === id && this.panel.board === board && this.doc,
      key = this.draftKey(),
      sent = JSON.stringify(this.doc);
    this.saving = true;
    const missing = this.doc.tabs.flatMap((t) => t.cards).filter((x) => x.kind !== "slot" && this.needy(x)).length;
    try {
      const raw = await this.app.call("save", { panel: id, board, layout: JSON.parse(sent), rev }),
        panel = look(raw, board);
      this.drop(key, sent, panel.rev);
      if (here()) {
        if (this.pick?.s === "conflict" || this.pick?.s === "lost") this.pick = null;
        if (JSON.stringify(this.doc) === sent) {
          const cur = this.cur;
          this.take(panel);
          this.cur = Math.min(cur, this.doc.tabs.length - 1);
        } else {
          this.panel = panel; /* edited while the answer was on its way: those edits stay */
          this.saved = JSON.stringify(panel.layout);
        }
      }
      this.app.replace(raw);
      const { name, wrote } = this.code;
      if (here() && this.mode === "code" && name && name !== wrote) {
        this.code.wrote = this.code.title = name;
        await this.boards({ do: "name", board, name }); /* the text says another name */
      }
      this.app.say(missing ? `Saved. ${missing} ${missing > 1 ? "cards still need" : "card still needs"} a device.` : panel.shown !== board ? "Saved. The reader shows another dashboard now." : panel.online ? "Saved. The reader shows it now." : "Saved. The reader shows it when it is connected.");
    } catch (e) {
      const now = this.app.info.panels.find((p) => p.id === id)?.boards.find((b) => b.id === board);
      if (now && now.rev !== rev && here()) this.pick = { s: "conflict" };
      else this.app.say(e.message);
    } finally {
      this.saving = false;
    }
    if (this.doc) this.draw();
  }

  /* the draft of what was sent is not needed any more; newer work in it stays */
  drop(key, sent, rev) {
    try {
      const draft = JSON.parse(localStorage.getItem(key) || "null");
      if (!draft || !sent || JSON.stringify(draft.doc) === sent) localStorage.removeItem(key);
      else localStorage.setItem(key, JSON.stringify({ ...draft, rev }));
    } catch {
      /* no store, no draft */
    }
  }

  /* ---- the dashboards of this reader */

  board(id) {
    return this.panel.boards.find((b) => b.id === id);
  }

  async boards(ask) {
    if (this.asking) return null;
    this.asking = true;
    try {
      const answer = await this.app.call("board", { panel: this.panel.id, ...ask });
      this.app.replace(answer.panel);
      return answer;
    } catch (e) {
      this.app.say(e.message);
      return null;
    } finally {
      this.asking = false;
    }
  }

  async named() {
    const P = this.pick,
      name = this.$("#b-name").value.trim(),
      to = this.$("#b-to")?.value || this.panel.id;
    if (!name) return this.app.say("Give it a name.");
    if (P.do === "name") {
      if (await this.boards({ do: "name", board: P.id, name })) this.pick = { s: "boards" };
      return this.draw();
    }
    const from = P.do === "copy" && copy(P.id === this.panel.board ? this.doc : this.board(P.id).layout),
      made = await this.boards({ panel: to, do: "add", name });
    if (!made) return;
    this.app.edit(to, made.board);
    if (!from) return this.app.say("An empty dashboard. Begin with a square, or take one of the templates.");
    this.doc = from;
    this.repack();
    if (this.lost) this.app.say(`This screen has fewer squares, and ${this.lost} cards found no place. Look it over, then save.`);
    else await this.save();
    this.draw();
  }

  /* ---- pages that a card opens */

  jump(id) {
    const i = this.doc.tabs.findIndex((t) => t.id === id);
    return i < 0 ? "" : `<p>${btn(`tab|${i}`, `Go to “${esc(this.doc.tabs[i].name)}”`, "sec")}</p>`;
  }

  /* adds a page that is not in the bar; returns its id. The caller has kept the state for Undo */
  page(name, icon, cards = null, under = "") {
    if (this.doc.tabs.length - this.inBar.length >= this.app.info.pages) {
      this.app.say(`${this.app.info.pages} pages are the most.`);
      return "";
    }
    const id = this.id();
    this.doc.tabs.push({ id, name: name.slice(0, 16).trim() || "Page", icon, hidden: true, ...(under && { under }), cards: cards || [{ id: id + "b", kind: "back", x: 0, y: 0, w: this.grid.columns, h: 2, entities: [], options: {} }] });
    return id;
  }

  async link(to) {
    const x = this.chosen;
    if (to !== "+") {
      this.push();
      if (to) x.options.goto = to;
      else delete x.options.goto;
      return this.draw();
    }
    const room = this.rooms.find((r) => r.id === x.options.area),
      name = x.options.name || room?.name || this.ent[x.entities[0]]?.name || this.kindOf(x).name,
      icon = x.options.icon || (x.kind === "room" ? "sofa" : this.ent[x.entities[0]]?.icon) || "star",
      doc = this.doc,
      was = JSON.stringify([x.options, doc.position]);
    let pages = [null];
    if (x.kind === "room" && room) {
      try {
        pages = (await this.app.call("room", { panel: this.panel.id, area: room.id, position: this.doc.position })).pages;
      } catch (e) {
        return this.app.say(e.message);
      }
      if (this.doc !== doc || this.chosen !== x || JSON.stringify([x.options, doc.position]) !== was) return this.app.say("The card was changed in the meantime. Choose it once more.");
    }
    this.push();
    let before = x;
    for (const [i, cards] of pages.entries()) {
      const id = this.page(i ? `${name.slice(0, 14)} ${i + 1}` : name, this.app.info.choice[icon] ? icon : "star");
      if (!id) break;
      if (cards) {
        const tab = this.doc.tabs.at(-1);
        tab.cards = [];
        for (const c of cards) tab.cards.push({ ...copy(c), id: this.id() + tab.cards.length });
        delete tab.cards[0].options.title; /* the name of the page is there */
      }
      before.options.goto = id;
      before = this.doc.tabs.at(-1).cards[0];
    }
    const at = this.doc.tabs.findIndex((t) => t.id === x.options.goto);
    if (at >= 0) {
      this.cur = at;
      this.sel = null;
      this.app.say(`This is the new page “${this.tab.name}”. Put cards on it.`);
    }
    this.draw();
  }

  /* a page keeps its way back */
  onlyWay(...going) {
    const ids = going.map((q) => q.id);
    if (!this.tab.hidden || this.tab.cards.some((q) => (q.kind === "back" || q.kind === "code") && !ids.includes(q.id))) return false;
    this.app.say("This card is the way back from the page. It can be moved and changed, but not deleted.");
    return true;
  }

  /* cards that led to a page lead to the one after it, or nowhere */
  forgetPage(gone) {
    const next = gone.hidden && gone.cards.find((c) => c.kind === "back" && c.options.goto)?.options.goto,
      there = this.doc.tabs.find((t) => t.id === next);
    for (const t of this.doc.tabs)
      for (const c of t.cards)
        if (c.options.goto === gone.id) {
          if (there && there !== t) c.options.goto = next;
          else delete c.options.goto;
        }
  }

  /* ---- a dashboard as a file */

  isDevice = (id) => {
    const [domain, name] = id.split("."),
      hass = this.app._hass;
    return !!hass.states[id] || (!hass.services[domain]?.[name] && (this.domains ??= new Set(Object.keys(hass.states).map((one) => one.split(".")[0]))).has(domain));
  };

  async toFile() {
    let text;
    try {
      if (this.mode === "code" && !(await this.code.read())) throw new Error("The code has a mistake. Correct it first.");
      ({ text } = await this.app.call("text", { panel: this.panel.id, layout: this.doc, name: this.panel.title, more: beside(this.doc, this.grid, this.ent, this.rooms, this.isDevice) }));
    } catch (e) {
      return this.app.say(e.message);
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([text], { type: "application/yaml" }));
    link.download = `stillpanel-${this.panel.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "dashboard"}.yaml`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    this.app.say("The file holds the pages and the names of your devices, but no keys and no PIN.");
  }

  fromFile() {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".yaml,.yml,.json,application/json,application/yaml";
    input.onchange = async () => {
      const file = input.files[0];
      if (!file) return;
      try {
        if (file.size > 2e6) throw new Error("This file is not a dashboard of Stillpanel.");
        const { layout, more } = await this.app.call("read", { panel: this.panel.id, text: await file.text(), loose: true }),
          found = read(layout, more, this.app.info.kinds, this.app.info.choice);
        if (coded(found.doc)) {
          this.pick = { s: "trust", file: found };
          this.draw();
        } else this.opened(found);
      } catch (e) {
        this.app.say(e.message);
      }
    };
    input.click();
  }

  /* what is not in this home is asked for; a device with the same name is proposed */
  opened(file) {
    const states = this.app._hass.states,
      have = used(file.doc, this.isDevice),
      lost = Object.keys(have.devices).filter((id) => !states[id]),
      rooms = [...have.rooms].filter((id) => !this.rooms.some((r) => r.id === id)),
      map = {},
      same = (a, b) => a && b && a.trim().toLowerCase() === b.trim().toLowerCase();
    for (const id of lost) {
      const found = Object.values(this.ent).filter((e) => e.id.split(".")[0] === id.split(".")[0] && same(e.name, file.names[id]));
      if (found.length === 1) map[id] = found[0].id;
    }
    for (const id of rooms) {
      const found = this.rooms.find((r) => same(r.name, file.rooms[id]));
      if (found) map[id] = found.id;
    }
    this.pick = { s: "match", file, lost, rooms, map };
    if (lost.length || rooms.length) this.draw();
    else this.pour();
  }

  async pour() {
    if (this.asking) return;
    const { file, map } = this.pick,
      id = this.panel.id,
      board = this.panel.board,
      empty = !this.dirty() && !coded(this.doc) && !this.doc.tabs.some((t) => t.cards.length);
    if (empty) {
      if (!(await this.boards({ do: "name", board, name: file.name }))) return;
      if (this.panel.id !== id || this.panel.board !== board || this.dirty()) return this.app.say("Another dashboard was opened in the meantime. Open the file once more.");
    } else {
      const made = await this.boards({ do: "add", name: file.name });
      if (!made) return;
      this.app.edit(id, made.board); /* the new one, wherever the person has gone since */
    }
    this.pick = null;
    this.doc = swap(copy(file.doc), map);
    if (!this.panel.grids[this.doc.position]) this.doc.position = "up";
    this.cur = 0;
    this.repack();
    if (this.lost) this.app.say(`This screen has fewer squares, and ${this.lost} cards found no place. Look it over, then save.`);
    else await this.save();
    if (file.strange) this.app.say(`${file.strange} cards of the file are not known to this version and were left out.`);
    this.draw();
  }

  async tryIt(touch) {
    const mine = (this.trying = (this.trying || 0) + 1);
    try {
      const answer = await this.app.call("try", touch ? { panel: this.panel.id, touch } : { panel: this.panel.id, layout: this.doc, tab: this.cur });
      if (mine !== this.trying || this.mode !== "try") return;
      const image = new Image();
      image.src = answer.image;
      await image.decode();
      this.trial = { ...answer, width: image.naturalWidth };
    } catch (e) {
      this.app.say(e.message);
      this.mode = "edit";
    }
    this.draw();
  }

  act(name, ...r) {
    const x = this.chosen,
      set = (change) => {
        this.push();
        change();
      };
    const A = {
      mode: async (m) => {
        if (m === this.mode) return;
        const right = this.mode !== "code" || (await this.code.read());
        if (right === null) return;
        if (!right) this.pick = { s: "ybad", m };
        else this.turn(m);
        this.draw();
      },
      yleave: () => {
        this.code.clear();
        this.turn(this.pick.m);
      },
      yline: (n) => this.code.line_(+n),
      yguide: async () => {
        this.pick = { s: "yguide", text: (await this.app.call("guide")).text };
        this.draw();
      },
      yai: () => (this.pick = { s: "yai" }),
      ycopy: async () => {
        const done = await toClipboard(await this.code.prompt(), this.$("#sheet .sh"));
        this.app.say(done ? "Copied. Paste it to your AI and write your wish at its end." : "The browser does not allow copying here.");
      },
      tocode: () => {
        set(() => (this.tab.code = CodeMode.start));
        this.turn("code");
      },
      trust: () => {
        const { file } = this.pick;
        this.pick = null;
        this.opened(file);
      },
      wset: (id, v) => set(() => this.with(x, id, !!+v)),
      wdev: (id) => {
        const f = this.kindOf(x).fields[id];
        this.query = "";
        this.pick = { s: "device", kind: "code", edit: x.id, field: id, wants: { name: f.name || id, domains: f.domains || [], many: f.type === "entities", free: true }, e: [x.options.with?.[id] ?? f.default].flat().filter((one) => this.ent[one]) };
      },
      wcode: async (id) => {
        this.mode = "code";
        this.sel = this.pick = null;
        await this.code.enter();
        this.draw();
        this.code.jump("widget:" + id);
      },
      rm: (id) => {
        this.sel = id;
        const gone = this.chosen;
        if (gone?.kind === "slot") {
          set(() => (this.tab.cards = this.tab.cards.filter((q) => q !== gone)));
          this.sel = null;
        } else if (gone) this.act("del");
      },
      undo: () => this.back(this.hist, this.redo),
      redo: () => this.back(this.redo, this.hist),
      save: () => this.save(),
      without: () => this.save(this.pick.rev, true),
      boards: () => (this.pick = { s: "boards" }),
      board: (id) => {
        if (id === this.panel.board) this.pick = null;
        else this.app.edit(this.panel.id, id);
      },
      show: async (id) => {
        const answer = await this.boards({ do: "show", board: id });
        if (answer) this.app.say(`${answer.panel.online ? "The reader shows" : "When it is connected, the reader shows"} “${this.board(id)?.name}”.`);
        this.draw();
      },
      bnew: () => (this.pick = { s: "bname", do: "add", name: "" }),
      bname: (id) => (this.pick = { s: "bname", do: "name", id, name: this.board(id).name }),
      bcopy: (id) => (this.pick = { s: "bname", do: "copy", id, name: this.board(id).name }),
      bdone: () => this.named(),
      bdel: (id) => (this.pick = { s: "bdel", id }),
      bgone: async () => {
        const id = this.pick.id,
          key = this.draftKey(id);
        if (await this.boards({ do: "remove", board: id })) this.drop(key);
        this.pick = { s: "boards" };
        this.draw();
      },
      mine: () => this.save(look(this.app.info.panels.find((p) => p.id === this.panel.id), this.panel.board).rev),
      theirs: () => {
        this.pick = null;
        this.take(look(this.app.info.panels.find((p) => p.id === this.panel.id), this.panel.board));
        this.refit();
        if (this.mode === "code") this.code.enter();
      },
      tab: (i) => {
        this.cur = +i;
        this.sel = null;
      },
      newtab: () => {
        if (this.inBar.length >= this.app.info.tabs) return this.app.say(`${this.app.info.tabs} tabs are the most that fit.`);
        const [tabName, icon] = NEW_TABS.find((p) => !this.doc.tabs.some((t) => t.name === p[0])) || ["Tab", "star"];
        const at = this.doc.tabs.findLastIndex((t) => !t.hidden) + 1;
        set(() => this.doc.tabs.splice(at, 0, { id: this.id(), name: tabName, icon, cards: [] }));
        this.cur = at;
        this.sel = null;
        this.focus = "t-name";
      },
      newpage: (under) => {
        this.push();
        if (!this.page("Page", "star", null, under)) return void this.hist.pop();
        this.cur = this.doc.tabs.length - 1;
        this.sel = null;
        this.focus = "t-name";
      },
      inbar: (v) => {
        const t = this.tab;
        if (!!t.hidden !== !!+v) return;
        if (+v && this.inBar.length >= this.app.info.tabs) return this.app.say(`${this.app.info.tabs} tabs are the most that fit.`);
        this.push();
        if (!+v && t.code === undefined && !t.cards.some((q) => q.kind === "back")) {
          const { columns } = this.grid;
          if (!this.fits({ x: 0, y: 0, w: columns, h: 2 })) {
            this.hist.pop();
            return this.app.say("Make room in the first two rows. The name of the page and the way back stand there.");
          }
          t.cards.push({ id: this.id(), kind: "back", x: 0, y: 0, w: columns, h: 2, entities: [], options: {} });
          this.tidy();
        }
        delete t.under;
        if (+v) delete t.hidden;
        else t.hidden = true;
        this.doc.tabs = [...this.inBar, ...this.doc.tabs.filter((q) => q.hidden)];
        this.cur = this.doc.tabs.indexOf(t);
      },
      target: () => this.connect(x),
      togo: (what, id) => {
        const P = this.pick,
          own = P.edit && this.card(P.edit),
          to = what === "t" ? { goto: id } : what === "r" ? { area: id } : {};
        if (own) {
          const was = this.needy(own);
          this.push();
          delete own.options.goto;
          delete own.options.area;
          Object.assign(own.options, to);
          this.pick = null;
          if (was && what !== "+") this.connected(own.id);
        } else this.finish("page", [], to);
        if (what === "+" && this.chosen?.kind === "page") {
          this.link("+");
          this.hist.pop(); /* card and page are one step */
        }
      },
      lamps: () => {
        this.query = "";
        this.pick = { s: "device", kind: "room", edit: x.id, e: x.entities.filter((id) => this.ent[id]) };
      },
      alllamps: () => set(() => (x.entities = [])),
      noroom: () => {
        const P = this.pick;
        this.query = "";
        this.pick = { ...P, s: "device", e: P.edit ? x.entities.filter((id) => this.ent[id]) : [], noarea: true };
      },
      runs: (key) => {
        this.query = "";
        this.pick = { s: "run", key };
      },
      runwith: (id) => {
        const key = this.pick.key;
        set(() => (id ? (x.options[key] = id) : delete x.options[key]));
        this.pick = null;
      },
      ask: (v) => set(() => (+v ? (x.options.ask = true) : delete x.options.ask)),
      bsave: () => this.toFile(),
      bopen: () => this.fromFile(),
      match: (id) => {
        this.query = "";
        this.pick = { s: "swap", id, from: this.pick };
      },
      matching: () => (this.pick = this.pick.from),
      swap: (to) => {
        const { id, from } = this.pick;
        if (to) from.map[id] = to;
        else delete from.map[id];
        this.pick = from;
      },
      pour: () => this.pour(),
      shift: (n) => {
        const T = this.doc.tabs,
          j = T.indexOf(this.inBar[this.inBar.indexOf(this.tab) + +n]);
        set(() => ([T[this.cur], T[j]] = [T[j], T[this.cur]]));
        this.cur = j;
      },
      deltab: () => {
        const gone = this.tab;
        set(() => {
          this.doc.tabs.splice(this.cur, 1);
          this.forgetPage(gone);
          for (const t of this.doc.tabs) if (t.under === gone.id) delete t.under;
        });
        this.cur = Math.max(0, this.cur - 1);
        this.sel = null;
        this.app.say(`${gone.window ? "Window" : gone.hidden ? "Page" : "Tab"} deleted. Undo brings it back.`);
      },
      time: (key, v) => set(() => (v ? (this.doc[key] = v) : delete this.doc[key])),
      bar: (v) => set(() => (this.doc.bar = v)),
      labels: (v) => set(() => (this.doc.labels = v)),
      pos: (v) => {
        if (v === this.doc.position) return;
        const was = copy(this.doc),
          lost = this.lost;
        set(() => (this.doc.position = v));
        this.sel = null;
        this.repack();
        if (this.lost) {
          this.doc = was;
          this.hist.pop();
          this.app.say(`No room for ${this.lost} cards that way. Make room on the tabs first.`);
        }
        this.lost = lost;
      },
      libtab: (v) => {
        this.libTab = v;
        this.query = "";
        this.$("#lq").value = "";
        this.drawLib();
      },
      addcard: () => this.openPick(null, false),
      lib: (k) => {
        if (this.mode !== "edit") return;
        this.pick = null;
        this.start(k, null);
      },
      libdev: (id) => {
        if (this.mode !== "edit") return;
        this.push();
        if (!this.add(this.suits(id), null, [id])) this.hist.pop();
      },
      choose: (k) => this.start(k, this.pick.r),
      chooseDev: (id) => this.finish(this.suits(id), [id]),
      again: () => this.openPick(this.pick.r, this.pick.inSection),
      close: () => {
        this.passed = this.pick?.edit;
        this.pick = null;
        this.query = "";
      },
      device: (id) => this.finish(this.pick.kind, [id]),
      toggle: (id) => {
        const e = this.pick.e,
          i = e.indexOf(id);
        if (i >= 0) e.splice(i, 1);
        else if (e.length < 30) e.push(id);
      },
      devices: () => {
        const own = this.pick.noarea && this.pick.edit && this.card(this.pick.edit);
        this.finish(this.pick.kind, this.pick.e);
        if (own && own.entities.length) delete own.options.area;
      },
      room: (id) => this.finish(this.pick.kind, this.pick.edit && x ? x.entities : [], { area: id }),
      change: () => this.connect(x),
      next: () => {
        const left = this.unconnected(),
          at = left.findIndex((q) => q.x.id === this.sel),
          to = at < 0 ? left.find((q) => q.i === this.cur) || left[0] : left[(at + (this.passed === this.sel)) % left.length]; /* one that was closed without a choice is passed over */
        if (!to) return;
        this.cur = to.i;
        this.connect(to.x);
      },
      unwanted: () => {
        const at = this.tab.cards[this.tab.cards.indexOf(x) - 1]?.id;
        this.pick = null;
        A.del();
        if (!this.tab.cards.includes(x)) this.advance(at);
      },
      opt: (key, v) => set(() => (x.options[key] = v)),
      box: (v) =>
        set(() => {
          if (+v) x.options.box = true;
          else delete x.options.box;
        }),
      icons: (w) => {
        this.pick = { s: "icon", w };
        this.query = "";
      },
      icon: (id) => {
        set(() => (this.pick.w === "t" ? (this.tab.icon = id) : this.pick.w.startsWith("with ") ? this.with(x, this.pick.w.slice(5), id) : (x.options.icon = id)));
        A.close();
      },
      noicon: () => set(() => delete x.options.icon),
      grow: (d, n) => {
        const q = { x: x.x, y: x.y, w: x.w, h: x.h };
        q[d] += +n;
        this.resize(x, q, true);
      },
      dup: () => {
        const q = this.place(x.w, x.h, x.w, x.h, x.kind === "section");
        if (!q) return this.app.say("No room for a copy on this tab.");
        this.push();
        this.loosen();
        const n = { ...copy(x), ...q, id: this.id() };
        const kids = x.kind === "section" ? this.kids(x) : [];
        this.tab.cards.push(n);
        for (const k of kids) this.tab.cards.push({ ...copy(k), id: this.id(), x: k.x + q.x - x.x, y: k.y + q.y - x.y });
        this.sel = n.id;
        this.tidy();
      },
      del: () => {
        if (this.onlyWay(x)) return;
        const slots = x.kind === "section" ? this.kids(x).filter((q) => q.kind === "slot").map((q) => q.id) : [];
        set(() => (this.tab.cards = this.tab.cards.filter((q) => q.id !== x.id && !slots.includes(q.id))));
        this.sel = null;
        this.app.say(`“${this.called(x)}” deleted. Undo brings it back.`);
      },
      delall: () => {
        if (this.onlyWay(x, ...this.kids(x))) return;
        const kids = this.kids(x).map((q) => q.id);
        set(() => (this.tab.cards = this.tab.cards.filter((q) => q.id !== x.id && !kids.includes(q.id))));
        this.sel = null;
      },
      places: (n) => this.places(+n),
      templates: () => {
        if (this.mode !== "edit") this.turn("edit");
        this.pick = { s: "templates" };
      },
      template: (i) => this.template(this.samples.templates[i]),
    };
    if (!A[name]) return false;
    A[name](...r);
    this.draw();
    if (this.focus) {
      const el = this.$("#" + this.focus);
      this.focus = "";
      if (this.app.clientWidth > 700) {
        el?.focus();
        el?.select();
      }
    }
    return true;
  }

  /* another way to look at the same pages */
  turn(m) {
    this.mode = m;
    this.sel = this.pick = this.trial = null;
    if (m === "try") this.tryIt();
    if (m === "code") this.code.enter();
  }

  places(n) {
    this.push();
    const { columns: C, rows: R } = this.grid,
      section = (y, h, i) => this.add("section", { x: 0, y, w: C, h }, [], { title: `Section ${i}` }),
      half = Math.floor(R / 2);
    if (n === 1) section(0, R, 1);
    if (n === 2) {
      section(0, half, 1);
      section(half, R - half, 2);
    }
    if (n === 3) {
      const wide = Math.ceil((C * 2) / 3),
        high = Math.max(3, Math.round(R / 4)),
        h = Math.floor((R - high) / 2);
      this.slot(0, 0, wide, high);
      this.slot(wide, 0, C - wide, high);
      section(high, h, 1);
      section(high + h, R - high - h, 2);
    }
    if (n === 4) {
      const h = Math.floor(R / 4);
      const left = Math.floor(C / 2);
      for (let i = 0; i < 8; i++) this.slot(i % 2 ? left : 0, Math.floor(i / 2) * h, i % 2 ? C - left : left, h);
    }
    this.sel = null;
  }

  template(x) {
    this.push();
    this.pick = null;
    if (this.panel.device.turns) this.doc.position = "up";
    delete this.doc.code;
    this.doc.tabs = [];
    for (const t of x.tabs) {
      this.doc.tabs.push({ id: this.id(), name: t.name, icon: t.icon, cards: [] });
      this.cur = this.doc.tabs.length - 1;
      const { columns: C, rows: R } = this.grid,
        fx = (n) => Math.round((n * C) / 12),
        fy = (n) => Math.round((n * R) / 16);
      for (const c of t.cards) {
        const k = this.kindOf(c),
          section = c.kind === "section";
        let r = { x: fx(c.x), y: fy(c.y), w: fx(c.x + c.w) - fx(c.x), h: fy(c.y + c.h) - fy(c.y) };
        if (r.w < k.least[0] || r.h < k.least[1] || !this.fits(r, [], section)) r = this.place(Math.max(r.w, k.least[0]), Math.max(r.h, k.least[1]), ...k.least, section);
        if (r) this.tab.cards.push({ id: this.id(), kind: c.kind, ...r, entities: [], options: { ...(Object.keys(k.looks)[0] ? { look: Object.keys(k.looks)[0] } : {}), ...c.options } });
      }
    }
    const done = {};
    for (const { x: c } of this.unconnected()) {
      const k = this.kindOf(c),
        fit = ALONE.includes(c.kind) ? Object.values(this.ent).filter((e) => k.domains.includes(e.id.split(".")[0])) : [];
      if (fit.length !== 1) continue;
      c.entities = [fit[0].id];
      (done[k.name] ??= []).push(c.id);
    }
    const names = Object.keys(done);
    this.fresh = { ids: Object.values(done).flat(), at: Date.now() };
    this.cur = 0;
    this.sel = this.unconnected().find((q) => q.i === 0)?.x.id || null;
    this.app.say(names.length ? `Connected by itself, because your home has only one: ${names.join(", ")}.` : "Tap a yellow card and choose your device for it.");
  }

  /* ---- pointer: mark squares, move, resize, drag from the library */

  square(e) {
    const b = this.$("#page").getBoundingClientRect(),
      a = this.area(),
      M = this.M;
    return { x: Math.floor(((e.clientX - b.left) / M - a.x) / a.cw), y: Math.floor(((e.clientY - b.top) / M - a.y) / a.ch), in: e.clientX > b.left && e.clientX < b.right && e.clientY > b.top && e.clientY < b.bottom };
  }

  down(e) {
    this.swallow = false;
    this.began = e.target.closest(".rm")?.dataset.a;
    if (e.button || !this.doc || this.mode !== "edit") return;
    const from = e.target.closest("[data-drag],[data-dragdev]");
    if (from && e.pointerType !== "touch") {
      const device = from.dataset.dragdev;
      this.drag = { was: JSON.stringify(this.tab.cards), t: "lib", kind: from.dataset.drag || this.suits(device), device, x0: e.clientX, y0: e.clientY };
      return;
    }
    const page = this.tab.code === undefined && e.target.closest("#page");
    if (!page || e.target.closest(".start,.tb,.plus,.slot .rm")) return;
    const c = this.square(e),
      el = e.target.closest(".it"),
      x = el && this.card(el.dataset.id),
      base = { c, x0: e.clientX, y0: e.clientY, touch: e.pointerType === "touch" };
    if (e.target.closest(".grip")) {
      this.drag = { t: "size", id: this.sel, r: copy(this.chosen), was: JSON.stringify(this.tab.cards), ...base };
      e.preventDefault();
      return;
    }
    if (x && x.kind !== "slot" && !(x.kind === "section" && this.sel !== x.id && c.y > x.y)) {
      if (base.touch && this.sel !== x.id) this.drag = { t: "tap", id: x.id, ...base };
      else {
        this.drag = { t: "move", id: x.id, ids: [x.id, ...(x.kind === "section" ? this.kids(x).map((q) => q.id) : [])], was: JSON.stringify(this.tab.cards), ...base };
        if (!this.began) page.focus({ preventScroll: true });
      }
      return;
    }
    this.drag = { t: "area", ...base };
  }

  move(e) {
    const d = this.drag;
    if (!d) return;
    const far = Math.hypot(e.clientX - d.x0, e.clientY - d.y0) > 5,
      c = this.square(e),
      { columns: C, rows: R } = this.grid;
    if (d.t === "area" && !d.touch && (far || d.go)) {
      d.go = true;
      const q = { x: clamp(c.x, 0, C - 1), y: clamp(c.y, 0, R - 1) };
      this.ghost = { x: Math.min(d.c.x, q.x), y: Math.min(d.c.y, q.y), w: Math.abs(d.c.x - q.x) + 1, h: Math.abs(d.c.y - q.y) + 1 };
      this.ghost.bad = !this.fits(this.ghost);
      this.drawPage();
    }
    if (d.t === "move" && (far || d.go)) {
      this.sel = d.id;
      this.tab.cards = JSON.parse(d.was);
      this.loosen();
      if (!d.go) this.drawPage();
      d.go = true;
      const x = this.card(d.id),
        over = { x: clamp(c.x, 0, C - 1), y: clamp(c.y, 0, R - 1) };
      d.bad = !this.settle(d.id, { ...x, x: x.x + c.x - d.c.x, y: x.y + c.y - d.c.y }, over);
      this.glide({ ...this.card(d.id), bad: d.bad }, { ids: d.ids, dx: e.clientX - d.x0, dy: e.clientY - d.y0 });
    }
    if (d.t === "size") {
      const now = this.card(d.id),
        w = clamp(d.r.w + c.x - d.c.x, 1, C - d.r.x),
        h = clamp(d.r.h + c.y - d.c.y, 1, R - d.r.y);
      if (w !== now.w || h !== now.h) {
        const kept = this.tab.cards;
        this.tab.cards = JSON.parse(d.was); /* what made room comes back when the card gets smaller again */
        if (!this.resize(this.card(d.id), { x: d.r.x, y: d.r.y, w, h })) this.tab.cards = kept;
        else {
          d.go = true;
          this.glide(null);
        }
      }
    }
    if (d.t === "lib" && (far || d.go)) {
      if (!d.go) this.box.classList.add("dragging");
      d.go = true;
      this.ghost = null;
      this.tab.cards = JSON.parse(d.was);
      if (c.in && this.tab.code === undefined) {
        this.loosen();
        const k = this.kind(d.kind),
          w = Math.min(k.size[0], C),
          h = Math.min(k.size[1], R),
          section = d.kind === "section",
          g = { x: clamp(c.x - Math.floor(w / 2), 0, C - w), y: clamp(c.y - 1, 0, R - h), w, h };
        g.bad = !this.fits(g, [], section);
        const other = g.bad && !section && this.around(c.x, c.y);
        this.ghost = other && other.w >= k.least[0] && other.h >= k.least[1] ? other : g;
        if (this.ghost.bad && !section) {
          const { room, others } = this.around_(null, { ...c, w: 1, h: 1 }),
            r = drop(others, null, g, c, room);
          if (r) {
            this.give(r.moved);
            this.ghost = r.to;
            this.ghost.bad = false;
          }
        }
      }
      if (this.tab.code === undefined) this.glide(this.ghost);
    }
  }

  up(e) {
    const d = this.drag,
      g = this.ghost;
    if (!d) return;
    this.drag = this.ghost = null;
    if (this.began && !d.go) return; /* a tap on the delete button; a drag may begin on it as anywhere on the card */
    if (this.began) {
      this.swallow = true;
      setTimeout(() => (this.swallow = false), 60);
    }
    this.box.classList.remove("dragging");
    const moved = () => {
      this.hist.push(JSON.stringify([{ ...this.doc, tabs: this.doc.tabs.map((t, i) => (i === this.cur ? { ...t, cards: JSON.parse(d.was) } : t)) }, this.cur]));
      this.redo = [];
    };
    if (d.t === "lib") {
      if (!d.go) return;
      this.tab.cards = JSON.parse(d.was); /* the card makes its room when its device is chosen */
      this.swallow = true; /* the click that ends this drag */
      setTimeout(() => (this.swallow = false), 60);
      if (g && !g.bad) {
        if (d.device) {
          this.push();
          if (!this.add(d.kind, g, [d.device])) this.hist.pop();
        } else {
          this.pick = null;
          this.start(d.kind, g);
        }
      } else if (g) this.app.say("There is no room for it on this page.");
    }
    if (d.t === "area") {
      const c = this.square(e),
        still = Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 12,
        r = d.go ? (g && !g.bad && g.w >= 2 ? g : null) : still ? this.around(d.c.x, d.c.y) : null;
      this.sel = null;
      if (d.go && !r) this.app.say(g?.bad ? "Something is in the way there." : "Mark at least two squares side by side.");
      if (r) this.openPick({ x: r.x, y: r.y, w: r.w, h: r.h }, this.tab.cards.some((s) => s.kind === "section" && inside(r, s)));
      else if (!d.go && still) this.sel = this.tab.cards.find((s) => s.kind === "section" && inside({ ...c, w: 1, h: 1 }, s))?.id || null;
    }
    if (d.t === "tap" && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 12) this.sel = d.id;
    if (["tap", "move"].includes(d.t) && !d.go && this.card(d.id) && this.needy(this.card(d.id)) && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 12) this.connect(this.card(d.id));
    if (this.pick && d.touch) {
      this.swallow = true; /* the click of this tap would fall on the list that has just opened */
      setTimeout(() => (this.swallow = false), 300);
    }
    if (d.t === "move") {
      this.sel = d.id;
      const places = (cards) => cards.map((q) => [q.id, q.x, q.y].join()).join(" ");
      if (d.go && (d.bad || places(this.tab.cards) === places(JSON.parse(d.was)))) {
        this.tab.cards = JSON.parse(d.was);
        if (d.bad) this.app.say("There is no room for it there.");
      } else if (d.go) {
        this.tidy();
        moved();
      }
    }
    if (d.t === "size" && JSON.stringify(this.tab.cards) !== d.was) moved();
    this.draw();
    if (this.sel && !this.pick && d.t !== "lib") this.$("#page")?.focus({ preventScroll: true });
  }

  cancel() {
    if (this.drag?.was) this.tab.cards = JSON.parse(this.drag.was);
    if (!this.drag) return;
    this.drag = this.ghost = null;
    this.box.classList.remove("dragging");
    this.draw();
  }

  /* ---- events; the app calls act() for buttons */

  listen() {
    const root = this.app.shadowRoot;
    root.addEventListener("pointerdown", (e) => this.app.view === "editor" && this.down(e));
    root.addEventListener("click", (e) => {
      if (this.app.view !== "editor" || !this.doc) return;
      const place = e.target.closest("[data-place]"),
        tab = e.target.closest("[data-tab]"),
        hot = e.target.closest("[data-hot]");
      if (place && this.mode === "edit") {
        const s = this.card(place.dataset.place);
        this.sel = null;
        this.openPick({ x: s.x, y: s.y, w: s.w, h: s.h }, this.tab.cards.some((q) => q.kind === "section" && inside(s, q)));
        this.draw();
      } else if (tab) {
        this.cur = +tab.dataset.tab;
        this.sel = null;
        this.draw();
      } else if (hot) {
        hot.classList.add("busy");
        this.tryIt(hot.dataset.hot);
      }
    });
    root.addEventListener("input", (e) => {
      const t = e.target;
      if (t.dataset.with !== undefined && t.tagName === "INPUT") {
        const field = t.dataset.with + this.sel;
        if (this.typed !== field) this.push();
        this.typed = field;
        this.with(this.chosen, t.dataset.with, t.type === "number" ? Number(t.value) || 0 : t.value);
        this.drawPage();
        this.drawTop();
        this.keepDraft();
      } else if (t.id === "lq") {
        this.query = t.value;
        this.drawLib();
      } else if (t.id === "sq") {
        this.query = t.value;
        this.drawSheet();
      } else if (/^[ft]-(name|title|text|code)$/.test(t.id)) {
        const field = t.id + (this.sel || this.cur);
        if (this.typed !== field) {
          this.push();
          this.typed = field;
        }
        const key = t.id.slice(2);
        if (key === "title" && !this.chosen.options.title && t.value.trim() && !this.titleFits()) return;
        if (t.id === "t-name") this.tab.name = t.value.trim() || "Tab";
        else if (t.value.trim() || key === "text" || key === "code") this.chosen.options[key] = t.value;
        else delete this.chosen.options[key];
        if (key === "title") this.tidy();
        this.drawTabs();
        this.drawPage();
        this.drawTop();
        roll(this.$("#mid"));
        this.keepDraft();
      }
    });
    root.addEventListener("focusout", () => (this.typed = ""));
    root.addEventListener("change", (e) => {
      if (e.target.dataset.with !== undefined && e.target.tagName === "SELECT") {
        this.push();
        this.with(this.chosen, e.target.dataset.with, e.target.value);
        this.draw();
      } else if (e.target.id === "f-goto") this.link(e.target.value);
      else if (e.target.id === "f-tab") this.moveTo(+e.target.value);
      else if (e.target.id === "y-page") this.code.page(e.target.value);
      else if (e.target.id === "t-under") {
        this.push();
        if (e.target.value) this.tab.under = e.target.value;
        else delete this.tab.under;
        this.draw();
      }
      else if (e.target.id === "which") {
        const panel = this.app.info.panels.find((p) => p.id === e.target.value);
        if (panel) this.app.edit(panel.id);
      }
    });
    root.addEventListener("keydown", (e) => this.key(e));
  }

  /* a title takes the first row of a section: no card may stand there */
  titleFits() {
    const s = this.chosen,
      row = { x: s.x, y: s.y, w: s.w, h: 1 };
    if (!this.tab.cards.some((x) => x.kind !== "slot" && x.kind !== "section" && hit(x, row))) return true;
    this.$("#f-title").value = "";
    this.app.say("The title needs the first row. Move the cards of this section down first.");
    return false;
  }

  moveTo(to) {
    const x = this.chosen,
      moving = [x, ...(x.kind === "section" ? this.kids(x) : [])].map(copy),
      from = this.cur;
    if (this.onlyWay(...moving)) return this.draw();
    this.push();
    this.cur = to;
    const r = this.place(x.w, x.h, x.w, x.h, x.kind === "section");
    if (!r) {
      this.cur = from;
      this.hist.pop();
      this.app.say("No room on that tab.");
    } else {
      this.doc.tabs[from].cards = this.doc.tabs[from].cards.filter((q) => !moving.some((m) => m.id === q.id));
      this.loosen();
      this.tab.cards.push(...moving.map((m) => ({ ...m, x: m.x + r.x - x.x, y: m.y + r.y - x.y })));
      this.sel = x.id;
      this.tidy();
    }
    this.draw();
  }

  key(e) {
    if (this.app.view !== "editor" || !this.doc) return;
    const typing = /INPUT|SELECT|TEXTAREA/.test(e.target.tagName),
      onPage = this.$("#page")?.contains(this.app.shadowRoot.activeElement),
      x = this.chosen;
    if (e.key === "Escape") {
      if (this.drag) return this.cancel();
      if (this.pick) this.act("close");
      else {
        this.sel = null;
        this.draw();
      }
      return;
    }
    if (e.key === "Enter" && e.target.id === "b-name") return this.act("bdone");
    if (typing || this.mode !== "edit" || this.pick) return;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      this.act(e.shiftKey ? "redo" : "undo");
      return;
    }
    if (!x || !onPage) return;
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (way) {
      e.preventDefault();
      if (e.shiftKey) this.resize(x, { x: x.x, y: x.y, w: x.w + way[0], h: x.h + way[1] }, true);
      else {
        const was = JSON.stringify([this.doc, this.cur]),
          want = { ...x, x: x.x + way[0], y: x.y + way[1] },
          { others } = this.around_(x, x),
          on = others.find((q) => hit(q, want)); /* the next card makes room */
        this.loosen();
        if (want.x >= 0 && want.y >= 0 && want.x + x.w <= this.grid.columns && want.y + x.h <= this.grid.rows && this.settle(x.id, want, on ? { x: on.x, y: on.y } : { x: want.x, y: want.y })) {
          this.hist.push(was);
          this.redo = [];
          this.tidy();
        } else [this.doc, this.cur] = JSON.parse(was);
      }
      this.draw();
    } else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      this.act("del");
    } else return;
    e.stopPropagation();
    this.$("#page").focus({ preventScroll: true });
  }
}
