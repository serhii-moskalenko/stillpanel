/* A dashboard as a file: to keep it, to give it to somebody, or to move it to another Home Assistant.
   The file holds the pages, the ids of the devices and their names. It never holds a key or a PIN. */
import { copy } from "./tools.js";

const RUNS = ["run_off", "run_dim", "run_bright"];
const NAMED = /(['"])([a-z_]+\.[a-z0-9_]+)\1/g; /* an id in quotes, in a code */
const obj = (o) => (o && typeof o === "object" && !Array.isArray(o) ? o : {});
const cards = (doc) => doc.tabs.flatMap((t) => t.cards);

/* everything written by hand: the code of pages, cards and all pages, variables and programs. change() may return another text */
const written = (doc, change) => {
  const deep = (o) => {
    for (const [k, v] of Object.entries(o || {})) {
      if (typeof v === "string") o[k] = change(v, true);
      else if (v && typeof v === "object") deep(v);
    }
  };
  for (const t of doc.tabs) {
    if (t.code) t.code = change(t.code);
    deep(t.vars);
    for (const c of t.cards) {
      if (c.options?.code) c.options.code = change(c.options.code);
      deep(c.options?.with);
    }
  }
  if (doc.code?.menu) doc.code.menu = change(doc.code.menu);
  for (const w of Object.values(obj(doc.code?.widgets))) {
    if (typeof w?.code === "string") w.code = change(w.code);
    for (const f of Object.values(obj(w?.fields))) if (f && typeof f === "object") {
      if (typeof f.default === "string") f.default = change(f.default, true);
      else deep(f.default);
    }
  }
  if (doc.code?.shared) doc.code.shared = change(doc.code.shared);
  deep(doc.code?.vars);
  deep(doc.code?.programs);
};

/* whether a dashboard has code */
export const coded = (doc) => !!doc.code && Object.keys(doc.code).length > 0 || doc.tabs.some((t) => t.code !== undefined || t.cards.some((c) => c.kind === "code"));

/* every device and room of the pages: id -> the kinds of cards that use it. isDevice tells the ids in code from the names of services */
export const used = (doc, isDevice = () => false) => {
  const devices = {},
    rooms = new Set(),
    note = (id) => isDevice(id) && (devices[id] ??= new Set()).add("code");
  written(doc, (text, whole) => {
    if (whole && ENTITY.test(text)) note(text);
    else for (const m of text.matchAll(NAMED)) note(m[2]);
    return text;
  });
  for (const c of cards(doc)) {
    for (const id of c.entities || []) (devices[id] ??= new Set()).add(c.kind);
    for (const key of RUNS) if (c.options?.[key]) (devices[c.options[key]] ??= new Set()).add("action");
    if (c.options?.area) rooms.add(c.options.area);
  }
  return { devices, rooms };
};

/* what a file says besides the pages: the squares they were made for, and the names of devices and rooms */
export const beside = (doc, grid, ent, rooms, isDevice) => {
  const have = used(doc, isDevice);
  return {
    squares: [grid.columns, grid.rows],
    names: Object.fromEntries(Object.keys(have.devices).sort().map((id) => [id, ent[id]?.name || id])),
    rooms: Object.fromEntries([...have.rooms].sort().map((id) => [id, rooms.find((r) => r.id === id)?.name || id])),
  };
};

const ID = /^[A-Za-z0-9_-]{1,24}$/,
  ENTITY = /^[a-z0-9_]{1,64}\.[a-z0-9_]{1,190}$/,
  WORDS = { name: 30, title: 30, text: 80, area: 80, icon: 40, look: 20, size: 10, align: 10, tap: 10, goto: 24 };

/* Only what is known is taken over, each in its own form: the file may come from anybody. */
const options = (raw) => {
  const o = obj(raw),
    out = {};
  for (const [key, most] of Object.entries(WORDS)) if (typeof o[key] === "string") out[key] = o[key].slice(0, most);
  for (const key of ["box", "ask"]) if (o[key] === true) out[key] = true;
  for (const key of RUNS) if (typeof o[key] === "string" && ENTITY.test(o[key])) out[key] = o[key];
  if (out.goto && !ID.test(out.goto)) delete out.goto;
  if (typeof o.code === "string") out.code = o.code;
  if (typeof o.widget === "string" && ID.test(o.widget)) out.widget = o.widget;
  if (out.widget && Object.keys(obj(o.with)).length) out.with = copy(o.with);
  if (Array.isArray(o.exact) && o.exact.length === 4 && o.exact.every((n) => Number.isInteger(n) && n >= 0 && n <= 5000)) out.exact = [...o.exact];
  return out;
};

/* takes over the pages of a file that Home Assistant has read; throws a sentence for the person when it is not a dashboard */
export const read = (layout, more, kinds, icons) => {
  const no = () => new Error("This file is not a dashboard of Stillpanel.");
  const from = obj(layout),
    raw = obj(more),
    ids = new Set(),
    fresh = (id) => typeof id === "string" && ID.test(id) && !ids.has(id) && !!ids.add(id),
    whole = (n) => Number.isInteger(n) && n >= 0 && n < 100,
    icon = (name, other) => (Object.hasOwn(icons, name) ? name : other);
  if (!Array.isArray(from.tabs) || !from.tabs.length || from.tabs.length > 90 || obj(from.tabs[0]).hidden || obj(from.tabs[0]).window) throw no();
  let strange = 0;
  const tabs = from.tabs.map((t) => {
    if (!fresh(obj(t).id) || !Array.isArray(t.cards)) throw no();
    return { id: t.id, name: String(t.name || "Page").slice(0, 16), icon: icon(t.icon, "home"), cards: t.cards, ...(typeof t.code === "string" && { code: t.code }), ...(t.full === true && { full: true }), ...(Object.keys(obj(t.vars)).length && { vars: t.vars }), ...((t.hidden === true || t.window === true) && { hidden: true }), ...(t.window === true && { window: true }), ...(typeof t.under === "string" && ID.test(t.under) && { under: t.under }) };
  });
  for (const t of tabs)
    t.cards = t.cards.flatMap((c) => {
      const kind = Object.hasOwn(kinds, obj(c).kind) && kinds[c.kind];
      if (!(kind || obj(c).kind === "slot") || !["x", "y", "w", "h"].every((k) => whole(c[k])) || !c.w || !c.h || !fresh(c.id)) return strange++, [];
      const o = options(c.options),
        entities = (Array.isArray(c.entities) ? c.entities : []).filter((id) => typeof id === "string" && ENTITY.test(id) && kind && kind.domains.includes(id.split(".")[0]));
      if (o.icon && !Object.hasOwn(icons, o.icon)) delete o.icon;
      return [{ id: c.id, kind: c.kind, x: c.x, y: c.y, w: c.w, h: c.h, entities, options: o }];
    });
  const one = (key, allowed) => (allowed.includes(from[key]) ? from[key] : allowed[0]),
    doc = { tabs, bar: one("bar", ["bottom", "top"]), labels: one("labels", ["both", "name", "icon"]), position: one("position", ["up", "side"]) };
  if (Object.keys(obj(from.code)).length) doc.code = from.code; /* Home Assistant checks it when it is saved */
  if (["24", "12"].includes(from.clock)) doc.clock = from.clock;
  if (["monday", "sunday"].includes(from.week)) doc.week = from.week;
  const words = (o) => Object.fromEntries(Object.entries(obj(o)).map(([k, v]) => [k, String(v).slice(0, 80)]));
  return { name: String(raw.name || "Dashboard").slice(0, 30), doc, names: words(raw.names), rooms: words(raw.rooms), strange };
};

/* puts other devices and rooms in the place of those that are not here */
export const swap = (doc, map) => {
  const to = (id) => map[id] || id;
  written(doc, (text, whole) => (whole && map[text]) || text.replace(NAMED, (all, q, id) => (map[id] ? q + map[id] + q : all)));
  for (const c of cards(doc)) {
    c.entities = [...new Set((c.entities || []).map(to))];
    for (const key of [...RUNS, "area"]) if (c.options?.[key]) c.options[key] = to(c.options[key]);
  }
  return doc;
};
