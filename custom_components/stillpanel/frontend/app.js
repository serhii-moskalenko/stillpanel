/* Stillpanel in the sidebar of Home Assistant: the frame around the editor and the page of the readers. */
import { Editor } from "./editor.js";
import { Setup } from "./setup.js";
import { STYLE } from "./style.js";
import { btn, esc, icons } from "./tools.js";

class StillpanelApp extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `<style>${STYLE}</style>
<header class="app"><button type="button" class="ico" id="menu" aria-label="Menu" hidden><svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg></button><h1>Stillpanel</h1><button type="button" class="btn pri" id="fresh" data-a="fresh" title="Stillpanel was updated: load the new editor" hidden>Reload</button><span class="seg" role="group" aria-label="View">${btn("view|editor", "Dashboard editor", "", 'aria-pressed="false"')}${btn("view|setup", "Readers", "", 'aria-pressed="true"')}</span></header>
<div id="editor" hidden></div><div id="setup"></div><div class="sheet" id="sheet" hidden></div><div class="toast" id="toast" role="status" hidden></div>`;
    this.view = "setup";
    this.info = null;
    this.timers = [];
    this.onMove = (e) => this.editor?.move(e);
    this.onUp = (e) => {
      this.editor?.up(e);
      this.setup?.release();
    };
    this.onCancel = () => {
      this.editor?.cancel();
      this.setup?.release();
    };
    this.onReady = () => this.started && this.watch();
    this.onSize = () => {
      clearTimeout(this.sizeTimer);
      this.sizeTimer = setTimeout(() => this.view === "editor" && this.editor?.doc && this.editor.drawPage(), 80);
    };
    this.shadowRoot.addEventListener("click", (e) => this.click(e));
  }

  /* Home Assistant sets these */
  set hass(hass) {
    this._hass = hass;
    this.showMenu();
    if (!this.started && this.isConnected) this.start();
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this.showMenu();
  }

  showMenu() {
    this.shadowRoot.querySelector("#menu").hidden = !(this._narrow || this._hass?.dockedSidebar === "always_hidden");
  }

  connectedCallback() {
    window.addEventListener("pointermove", this.onMove);
    window.addEventListener("pointerup", this.onUp);
    window.addEventListener("pointercancel", this.onCancel);
    window.addEventListener("resize", this.onSize);
    if (this._hass && !this.started) this.start();
  }

  disconnectedCallback() {
    window.removeEventListener("pointermove", this.onMove);
    window.removeEventListener("pointerup", this.onUp);
    window.removeEventListener("pointercancel", this.onCancel);
    window.removeEventListener("resize", this.onSize);
    this.timers.forEach(clearInterval);
    this.timers = [];
    clearTimeout(this.watchTimer);
    this.link?.removeEventListener("ready", this.onReady);
    this.unsubscribe?.then((stop) => stop()).catch(() => {});
    this.link = this.unsubscribe = null;
    this.started = false;
  }

  async call(name, data = {}) {
    try {
      return await this._hass.callWS({ type: `stillpanel/${name}`, ...data });
    } catch (e) {
      throw new Error(e?.message || "Home Assistant does not answer.");
    }
  }

  async start() {
    this.started = true;
    try {
      this.info = await this.call("get");
    } catch (e) {
      this.shadowRoot.querySelector("#setup").innerHTML = `<div class="in"><div class="card empty"><h2>Stillpanel does not answer</h2><p class="mut">${esc(e.message)}</p>${btn("again", "Try again", "pri")}</div></div>`;
      this.started = false;
      return;
    }
    Object.assign(icons, this.info.icons);
    this.editor ??= new Editor(this);
    this.setup ??= new Setup(this);
    this.link = this._hass.connection;
    this.link.addEventListener("ready", this.onReady); /* the connection is new after Home Assistant was away */
    this.watch();
    this.timers = [setInterval(() => this.tick(), 20000), setInterval(() => this.entities(), 60000)];
    const [view, id, board] = this.where(),
      last = this.info.panels.find((p) => p.id === id) || this.info.panels[0];
    if (last) this.edit(last.id, last.id === id ? board : "");
    if (!last || view === "setup") this.show("setup");
    this.call("samples")
      .then((samples) => {
        this.editor.samples = samples;
        if (this.editor.doc) this.editor.drawLib();
      })
      .catch((e) => this.say(e.message));
    this.entities();
  }

  /* news about the readers; asked for again until Stillpanel runs */
  watch() {
    clearTimeout(this.watchTimer);
    const mine = this.link.subscribeMessage((news) => this.news(news), { type: "stillpanel/watch" }, { resubscribe: false });
    this.unsubscribe = mine;
    mine.catch(() => {
      if (this.started && this.unsubscribe === mine) this.watchTimer = setTimeout(() => this.watch(), 3000);
    });
  }

  /* where somebody was: Home Assistant takes the page away after five hidden minutes */
  remember() {
    try {
      sessionStorage.setItem("stillpanel-at", JSON.stringify([this.view, this.last, this.editor.panel?.id === this.last ? this.editor.panel.board : ""]));
    } catch {
      /* then it opens with the first reader */
    }
  }

  where() {
    try {
      return JSON.parse(sessionStorage.getItem("stillpanel-at")) || [];
    } catch {
      return [];
    }
  }

  /* the devices to choose from; new ones appear while the page is open */
  async entities() {
    if (document.hidden) return;
    try {
      const found = await this.call("entities");
      this.editor.ent = Object.fromEntries(found.entities.map((e) => [e.id, e]));
      this.editor.rooms = found.rooms;
      if (this.view === "editor" && this.editor.doc && !this.editor.drag && !/INPUT|SELECT/.test(this.shadowRoot.activeElement?.tagName)) {
        if (this.editor.libTab === "devices") this.editor.drawLib();
        this.editor.drawSide();
      }
    } catch {
      /* tried again in a minute */
    }
  }

  tick() {
    if (document.hidden) return;
    this.call("version")
      .then(({ version }) => {
        const el = this.shadowRoot.querySelector("#fresh"),
          same = version === this.info.version;
        if (el.hidden && !same) this.say("Stillpanel was updated. Save your changes, then press Reload.");
        el.hidden = same;
      })
      .catch(() => {}); /* it is away for a moment */
    if (this.view === "editor") this.editor.tick();
    else this.setup.tick();
  }

  news({ panels, waiting }) {
    this.info.panels = panels;
    this.info.waiting = waiting;
    const mine = panels.find((p) => p.id === this.editor.panel?.id);
    if (mine) this.editor.news(mine);
    else if (this.editor.panel) this.gone(this.editor.panel.id);
    if (this.view === "setup") this.setup.draw();
  }

  /* one reader changed by something done here */
  replace(panel) {
    const i = this.info.panels.findIndex((p) => p.id === panel.id);
    if (i < 0) this.info.panels.push(panel);
    else this.info.panels[i] = panel;
    if (this.editor.panel?.id === panel.id) this.editor.news(panel);
  }

  gone(id) {
    this.info.panels = this.info.panels.filter((p) => p.id !== id);
    if (this.editor.panel?.id === id) {
      this.editor.reset();
      this.editor.panel = null;
      if (this.view === "editor") this.show(this.info.panels.length ? "editor" : "setup");
    }
  }

  edit(id, board = "") {
    const panel = this.info.panels.find((p) => p.id === id);
    if (!panel) return;
    this.last = id;
    this.show("editor", panel, board);
  }

  show(view, panel = this.editor.panel || this.info.panels[0], board = "") {
    if (view === "editor" && !panel) {
      this.say("Connect a reader first.");
      view = "setup";
    }
    this.view = view;
    if (panel) this.last = panel.id;
    for (const b of this.shadowRoot.querySelectorAll('.app [data-a^="view|"]')) b.setAttribute("aria-pressed", String(b.dataset.a === `view|${view}`));
    this.shadowRoot.querySelector("#editor").hidden = view !== "editor";
    this.shadowRoot.querySelector("#setup").hidden = view !== "setup";
    this.editor.pick = null;
    this.editor.drawSheet();
    if (view === "editor") {
      this.setup.held = false;
      this.setup.sheet = null;
      this.setup.drawSheet();
      if (this.editor.panel?.id === panel.id && this.editor.doc && (!board || board === this.editor.panel.board)) this.editor.draw();
      else this.editor.open(this.info.panels.find((p) => p.id === panel.id), board);
    } else {
      this.setup.draw();
      this.setup.tick();
    }
    this.remember();
  }

  say(text) {
    const el = this.shadowRoot.querySelector("#toast");
    el.textContent = text;
    el.hidden = false;
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => (el.hidden = true), 4500);
  }

  click(e) {
    const menu = e.target.closest("#menu"),
      link = e.target.closest("[data-nav]"),
      b = e.target.closest("[data-a]"),
      now = this.view === "editor" ? this.editor : this.setup;
    if (menu) this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    else if (link) {
      e.preventDefault();
      history.pushState(null, "", link.dataset.nav);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    } else if (e.target.id === "sheet") now.act("close");
    else if (b && !b.disabled) {
      if (this.editor?.swallow) {
        this.editor.swallow = false;
        return;
      }
      if (b.matches(".rm") && e.detail && this.editor.began !== b.dataset.a) return; /* it came under the finger only now, with the tap that selected its card */
      const [name, ...r] = b.dataset.a.split("|");
      if (name === "view") this.show(r[0]);
      else if (name === "fresh") location.reload();
      else if (name === "again" && !this.info) this.start();
      else now.act(name, ...r);
    }
  }
}

if (!customElements.get("stillpanel-app")) customElements.define("stillpanel-app", StillpanelApp);
