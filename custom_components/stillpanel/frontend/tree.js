/* What belongs to what: every page stands under the page that opens it, and so under one tab of the bar. */
const GO = /\b(?:go|swap)\(\s*['"]([A-Za-z0-9_-]{1,24})['"]/g,
  OPEN = /\bopen\(\s*['"]([A-Za-z0-9_-]{1,24})['"]/g;

const goals = (text) => [...text.matchAll(GO), ...text.matchAll(OPEN)].map((m) => m[1]);
const texts = (doc, tab) => [tab.code || "", ...tab.cards.map((c) => (c.options.widget ? doc.code?.widgets?.[c.options.widget]?.code : c.options.code) || "")];
/* pages that are chosen in the fields of a widget */
const chosen = (doc, tab) => tab.cards.flatMap((c) => Object.entries(c.options.with || {}).filter(([id]) => doc.code?.widgets?.[c.options.widget]?.fields?.[id]?.type === "page").map(([, v]) => v));

/* the ids of the pages and windows that a page opens */
export const opens = (doc, tab) => new Set([...tab.cards.map((c) => c.options.goto), ...chosen(doc, tab), ...texts(doc, tab).flatMap(goals)].filter(Boolean));

/* those that the code of all pages opens, or a program */
export const everywhere = (doc) => new Set([...goals((doc.code?.shared || "") + "\n" + (doc.code?.menu || "")), ...[...JSON.stringify(doc.code?.programs || {}).matchAll(/"(?:page|window)":"([A-Za-z0-9_-]{1,24})"/g)].map((m) => m[1])]);

/* the pages that open this one */
export const openers = (doc, id) => doc.tabs.filter((t) => t.id !== id && opens(doc, t).has(id));

/* [{ tab, deep, linked }] in the order of a tree: tabs with their pages, then the pages and windows that no page opens */
export const tree = (doc) => {
  const by = Object.fromEntries(doc.tabs.map((t) => [t.id, t])),
    links = Object.fromEntries(doc.tabs.map((t) => [t.id, opens(doc, t)])),
    root = Object.fromEntries(doc.tabs.filter((t) => t.under && by[t.under]).map((t) => [t.id, t.under])),
    parent = {},
    seen = new Set();
  let front = doc.tabs.filter((t) => !t.hidden).map((t) => [t.id, t.id]);
  for (const [id] of front) seen.add(id);
  const linked = new Set([...seen, ...everywhere(doc)]);
  while (front.length) {
    const next = [];
    for (const [from, tab] of front)
      for (const t of doc.tabs)
        if (links[from].has(t.id)) {
          linked.add(t.id);
          if (seen.has(t.id)) continue;
          seen.add(t.id);
          root[t.id] ??= tab;
          parent[t.id] = from;
          next.push([t.id, tab]);
        }
    front = next;
  }
  const over = (t) => (parent[t.id] && (root[parent[t.id]] || parent[t.id]) === root[t.id] ? parent[t.id] : root[t.id]),
    out = [],
    put = (t, deep) => {
      out.push({ tab: t, deep, linked: linked.has(t.id) });
      for (const c of doc.tabs) if (c.hidden && over(c) === t.id) put(c, deep + 1);
    };
  for (const t of doc.tabs) if (!t.hidden) put(t, 0);
  return { tree: out, loose: doc.tabs.filter((t) => t.hidden && !over(t)).map((tab) => ({ tab, deep: 0, linked: linked.has(tab.id) })) };
};
