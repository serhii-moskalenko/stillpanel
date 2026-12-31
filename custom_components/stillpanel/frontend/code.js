/* The dashboard as code: one YAML text beside a picture of the page in which the cursor stands. */
import { tree } from "./tree.js";
import { btn, dialog, esc, ic } from "./tools.js";

/* a short sign for the pages: a text with notes belongs to them as long as it is the same */
const sign = (doc) => {
  const { source, ...rest } = doc,
    text = JSON.stringify(rest);
  let a = 5381,
    b = 52711;
  for (let i = 0; i < text.length; i++) {
    a = Math.imul(a, 33) ^ text.charCodeAt(i);
    b = Math.imul(b, 31) ^ text.charCodeAt(i);
  }
  return `${text.length}-${(a >>> 0).toString(36)}-${(b >>> 0).toString(36)}`;
};

const START = `{{ text(24, 20, W - 48, 90, now().strftime('%H:%M'), 72) }}
{{ button(24, 140, 320, 90, say('It works'), 'Touch me', 'star') }}`;
export const CARD = `{{ box(1, 1, w - 2, h - 2) }}
{{ text(20, 0, w - 40, h, now().strftime('%H:%M'), 48) }}`;

/* puts a text on the clipboard, also where the page has no https */
export const toClipboard = async (text, root) => {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const el = document.createElement("textarea");
    el.value = text;
    el.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    root.append(el);
    el.focus({ preventScroll: true });
    el.select();
    el.setSelectionRange(0, text.length);
    const done = document.execCommand("copy");
    el.remove();
    return done;
  }
};

/* the few forms of Markdown that the guide uses */
export const markdown = (text) => {
  const words = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>"),
    out = [];
  let table = [],
    list = [],
    code = null;
  const close = () => {
    if (table.length) out.push(`<div class="tw"><table>${table.map((r, i) => `<tr>${r.map((c) => (i ? `<td>${words(c)}</td>` : `<th>${words(c)}</th>`)).join("")}</tr>`).join("")}</table></div>`);
    if (list.length) out.push(`<ul>${list.map((l) => `<li>${words(l)}</li>`).join("")}</ul>`);
    table = [];
    list = [];
  };
  for (const line of text.split("\n")) {
    if (line.startsWith("```")) {
      close();
      if (code) out.push(`<pre>${esc(code.join("\n"))}</pre>`);
      code = code ? null : [];
    } else if (code) code.push(line);
    else if (/^\|[-|\s]+\|$/.test(line)) continue;
    else if (line.startsWith("|")) table.push(line.slice(1, -1).split(/(?<!\\)\|/).map((c) => c.trim()));
    else if (line.startsWith("- ")) list.push(line.slice(2));
    else {
      close();
      const head = /^(#+) (.*)/.exec(line);
      if (head) out.push(`<h${Math.min(4, head[1].length + 2)}>${words(head[2])}</h${Math.min(4, head[1].length + 2)}>`);
      else if (line.trim()) out.push(`<p>${words(line)}</p>`);
    }
  }
  close();
  return out.join("");
};

export class CodeMode {
  constructor(ed) {
    this.ed = ed;
    this.ask = this.look = 0;
    this.clear();
  }

  clear() {
    clearTimeout(this.timer);
    this.ask++;
    this.look++;
    this.running = null;
    Object.assign(this, { text: null, clean: null, pending: null, from: "", name: "", wrote: "", title: "", lines: {}, error: "", line: 0, flaw: "", src: "", asked: "", kept: false, scroll: 0 });
  }

  /* what is typed and not taken over yet */
  get changed() {
    return this.text !== null && this.text !== this.clean;
  }

  $(s) {
    return this.ed.$(s);
  }

  /* writes the pages as text; draft: what somebody typed the last time and that has a mistake */
  async enter(draft = null) {
    const { ed } = this,
      doc = JSON.stringify(ed.doc),
      title = ed.panel.title,
      mine = (this.clear(), this.ask);
    this.pending = draft; /* kept in the browser until it stands in the field again */
    if (this.$("#y-text")) this.$("#y-text").readOnly = true; /* the former text: what is typed there would be lost */
    try {
      const own = ed.doc.source?.of === sign(ed.doc) ? ed.doc.source.text.replace(/^name:.*$/m, () => `name: ${JSON.stringify(title)}`) : null,
        a = own === null ? await ed.app.call("text", { panel: ed.panel.id, layout: ed.doc, name: title }) : { text: own, lines: (await ed.app.call("read", { panel: ed.panel.id, text: own })).lines };
      if (mine !== this.ask || ed.mode !== "code") return;
      Object.assign(this, { text: draft ?? a.text, clean: a.text, pending: null, from: doc, name: title, wrote: title, title, lines: a.lines });
    } catch (e) {
      if (mine !== this.ask) return;
      ed.app.say(e.message);
      ed.mode = "edit";
      return ed.draw();
    }
    this.build();
    ed.draw();
    if (draft !== null) this.read();
    else this.jump(ed.tab.id, false);
  }

  /* the text field stays the same element: a new one would lose the cursor and its own Undo */
  build() {
    this.$("#yaml").innerHTML = `<div class="cb"><select id="y-page" aria-label="Page"></select>${btn("yai", ic("star", 20) + "Write with an AI", "sec")}${btn("yguide", ic("list", 20) + "How to write it", "sec")}</div>
<div class="cw"><div class="ce"><pre id="y-n" aria-hidden="true"></pre><textarea id="y-text" wrap="off" spellcheck="false" autocapitalize="off" autocomplete="off" autocorrect="off" aria-label="The dashboard as YAML"></textarea></div><div id="y-say" role="status"></div></div>
<div class="cp"><div class="case"><div class="page" id="y-pic"></div></div><p class="mut" id="y-of"></p></div>`;
    const t = this.$("#y-text");
    t.value = this.text;
    t.addEventListener("input", () => {
      this.text = t.value;
      this.numbers();
      this.later();
    });
    t.addEventListener("scroll", () => (this.$("#y-n").scrollTop = t.scrollTop), { passive: true });
    for (const e of ["keyup", "click"]) t.addEventListener(e, () => this.follow());
    t.addEventListener("keydown", (e) => {
      if (e.key !== "Tab" || e.shiftKey || e.ctrlKey || e.metaKey || e.altKey) return;
      e.preventDefault();
      if (!document.execCommand("insertText", false, "  ")) {
        t.setRangeText("  ", t.selectionStart, t.selectionEnd, "end");
        t.dispatchEvent(new Event("input"));
      }
    });
    this.numbers();
  }

  numbers() {
    const el = this.$("#y-n"),
      n = this.text.split("\n").length;
    if (el.dataset.n === `${n}|${this.line}`) return;
    el.dataset.n = `${n}|${this.line}`;
    el.innerHTML = Array.from({ length: n }, (_, i) => (i + 1 === this.line ? `<b>${i + 1}</b>` : i + 1)).join("\n") + "\n\n";
    el.scrollTop = this.$("#y-text").scrollTop;
  }

  later() {
    clearTimeout(this.timer);
    this.ed.drawTop();
    this.timer = setTimeout(() => this.read(), 600);
  }

  /* takes the text over when it is right; tells whether it is, or null when the text was closed meanwhile. One at a time */
  read() {
    clearTimeout(this.timer);
    if (this.running) return this.running;
    const work = this.take().finally(() => this.running === work && (this.running = null));
    return (this.running = work);
  }

  async take() {
    const { ed } = this,
      mine = this.ask;
    if (!this.changed && this.error) {
      this.error = ""; /* taken back to where it was right */
      this.line = 0;
      ed.keepDraft();
      this.draw();
    }
    while (this.changed) {
      const text = this.text;
      let a;
      try {
        a = await ed.app.call("read", { panel: ed.panel.id, text });
      } catch (e) {
        a = { error: e.message, lines: {} };
      }
      if (mine !== this.ask) return null;
      if (Object.keys(a.lines).length) this.lines = a.lines;
      if (a.error) {
        this.wrong(a.error, a.page);
        if (text !== this.text) continue;
        ed.keepDraft();
        this.draw();
        return false;
      }
      const at = ed.tab.id;
      if (!this.kept) ed.push(); /* all that is written now is one step for Undo */
      this.kept = true;
      ed.doc = { ...a.layout, source: { text, of: sign(a.layout) } };
      ed.cur = Math.max(0, ed.doc.tabs.findIndex((t) => t.id === at));
      ed.sel = null;
      Object.assign(this, { clean: text, from: JSON.stringify(ed.doc), name: String(a.more.name ?? this.wrote).trim().slice(0, 30), error: "", line: 0 });
      ed.keepDraft();
      ed.drawTop();
      this.draw();
      this.follow();
    }
    return !this.error;
  }

  /* finds the line of the whole text for a mistake in the code of a page */
  wrong(words, page) {
    this.error = words;
    this.line = this.place(words, page);
  }

  place(words, page = this.ed.tab.id) {
    const whole = /^Line (\d+)/.exec(words);
    if (whole && !/^Line \d+ of/.test(words)) return +whole[1];
    const inside = /line (\d+) of (?:the shared code|the menu|(?:the widget |a card on )?“(.+?)”)/i.exec(words),
      same = (l, name) => l.name.trim().slice(0, 16).trim() === name, /* names are cut there */
      all = Object.entries(this.lines);
    if (inside) {
      const one = (inside[2] === undefined ? all.find(([id]) => id === (/of the menu/.test(words) ? "menu:" : "")) : all.find(([id, l]) => id === page && same(l, inside[2])) || all.find(([id, l]) => id && same(l, inside[2])))?.[1];
      if (one) return one.code === null ? one.from : one.code + +inside[1];
    }
    const named = /“(.+?)”/.exec(words);
    return (named && all.find(([id, l]) => id && (same(l, named[1]) || l.name === named[1]))?.[1].from) || 0;
  }

  /* the page in which the cursor stands is the one in the picture */
  follow() {
    const t = this.$("#y-text"),
      { ed } = this;
    if (!t || this.changed) return;
    const line = t.value.slice(0, t.selectionStart).split("\n").length;
    let best = null;
    for (const [id, l] of Object.entries(this.lines)) if (id && line >= l.from && line <= l.to && (!best || l.from > this.lines[best].from)) best = id;
    const at = ed.doc.tabs.findIndex((q) => q.id === best);
    if (at < 0 || at === ed.cur) return;
    ed.cur = at;
    this.draw();
  }

  jump(id, focus = true) {
    const l = this.lines[id];
    if (l) this.line_(l.from, focus);
  }

  line_(line, focus = true) {
    const t = this.$("#y-text"),
      rows = t.value.split("\n"),
      at = rows.slice(0, line - 1).join("\n").length + (line > 1 ? 1 : 0);
    t.setSelectionRange(at, focus ? at + (rows[line - 1] || "").length : at);
    if (focus) t.focus({ preventScroll: true });
    t.scrollTop = Math.max(0, (line - 3) * parseFloat(getComputedStyle(t).lineHeight));
  }

  async page(id) {
    const at = this.ed.doc.tabs.findIndex((t) => t.id === id);
    if (at < 0) return;
    this.ed.cur = at;
    this.jump(id);
    this.draw();
  }

  /* what is around the text; ed.draw() calls it */
  draw() {
    const { ed } = this;
    if (this.text === null) return;
    if (!this.changed && !this.running && (this.from !== JSON.stringify(ed.doc) || this.title !== ed.panel.title)) return void this.enter(); /* saved by somebody else, or another dashboard */
    if (!this.$("#y-text")) this.build();
    const { tree: all, loose } = tree(ed.doc),
      option = ({ tab, deep }) => `<option value="${esc(tab.id)}" ${tab === ed.tab ? "selected" : ""}>${"\u2003".repeat(deep)}${esc(tab.name)}${tab.window ? " (window)" : ""}</option>`;
    this.$("#y-page").innerHTML = all.map(option).join("") + (loose.length ? `<optgroup label="Others">${loose.map(option).join("")}</optgroup>` : "");
    this.numbers();
    this.tell();
    this.picture();
  }

  tell() {
    const words = this.error || this.flaw,
      line = this.error ? this.line : this.place(this.flaw);
    this.$("#y-say").innerHTML = words ? `<div class="bad"><span>${esc(words)}</span>${line ? btn(`yline|${line}`, `Go to line ${line}`, "sec") : ""}</div>` : `<span class="mut">${this.changed ? "Reading…" : "The code is right. The picture shows it with the present states of your home."}</span>`;
  }

  async picture(again = false) {
    const { ed } = this,
      wants = JSON.stringify([ed.doc, ed.cur]);
    if (!again && wants === this.asked) return;
    this.asked = wants;
    const mine = ++this.look,
      name = ed.tab.name + (ed.tab.window ? ", a window" : ""),
      el = this.$("#y-pic");
    if (!again) el.classList.add("wait");
    try {
      const pics = await ed.app.call("draw", { panel: ed.panel.id, layout: ed.doc, tab: ed.cur, whole: true });
      if (mine !== this.look || !this.$("#y-pic")) return;
      this.flaw = pics["!"] || "";
      el.innerHTML = `<img alt="${esc(name)}, as on the reader" src="${pics.page}">`;
      this.$("#y-of").textContent = name;
      this.tell();
    } catch (e) {
      if (mine === this.look && !again) ed.app.say(e.message);
    }
    if (mine === this.look) el.classList.remove("wait");
  }

  /* ---- for an AI */

  async prompt() {
    const { ed } = this,
      { text } = await ed.app.call("guide"),
      g = ed.grid,
      d = ed.panel.device,
      now = this.text ?? (await ed.app.call("text", { panel: ed.panel.id, layout: ed.doc, name: ed.panel.title })).text,
      row = (e) => `${e.id} | ${e.name} | ${e.area}`;
    return `You write a dashboard for an e-ink reader that shows Home Assistant. Below are the guide, the screen, the devices and the present dashboard. My wish is at the end.
Answer with the whole YAML text of the dashboard in one code block and nothing left out, so that I can paste it over the present one. Use only the devices of the list. Keep what I did not ask to change.

${text}
## The screen of this reader

${d.model}, ${g.width.toFixed(0)} by ${g.height.toFixed(0)} mm, ${ed.doc.position === "side" ? Math.max(d.width, d.height) : d.width} by ${ed.doc.position === "side" ? Math.min(d.width, d.height) : d.height} pixels, ${g.columns} by ${g.rows} squares for cards.

## The devices (id | name | room)

${Object.values(ed.ent).map(row).join("\n")}

## The rooms (id | name)

${ed.rooms.map((r) => `${r.id} | ${r.name}`).join("\n")}

## The present dashboard

\`\`\`yaml
${now}\`\`\`

## My wish

`;
  }

  sheet(P) {
    if (P.s === "yguide") return { title: "How to write it", body: `<div class="md">${markdown(P.text)}</div>` };
    if (P.s === "yai")
      return {
        title: "Write it with an AI",
        body: `<ol><li>Copy the text below. It holds the guide to this code, the names of your devices and rooms, and this dashboard. It holds no states, no keys and no PIN.</li><li>Give it to an AI you use, and write your wish at its end: “Make the Home page a large clock with four lamps under it.”</li><li>Select all of the code here, paste the answer over it and look at the picture. A mistake is shown with its line: tell it to the AI.</li></ol><p class="mut">Read what it wrote before you save. Code can switch everything in your home.</p>`,
        foot: btn("ycopy", "Copy the text", "pri"),
      };
    if (P.s === "ybad") return { title: "The code has a mistake", body: `<p>${esc(this.error)}</p><p>Correct it first, or go on without what you wrote since the last time it was right.</p>`, foot: btn("yleave", "Throw it away", "sec red") + btn("close", "Back to the code", "pri"), small: true };
    return null;
  }

  /* begins a page of its own code */
  static start = START;
}
