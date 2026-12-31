/* Small helpers for the editor and the setup page. */
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt()};`);
export const copy = (x) => JSON.parse(JSON.stringify(x));

export const icons = {};
export const ic = (name, size = 24, style = "") =>
  `<svg aria-hidden="true" style="width:${size}px;height:${size}px;${style}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${icons[name] || ""}</svg>`;

/* A button that starts an action: "name|argument|argument" */
export const btn = (action, html, cls = "", more = "") => `<button type="button" data-a="${esc(action)}" class="${cls}" ${more}>${html}</button>`;
/* A name that is never cut: when it is longer than its place, roll() lets it pass by */
export const lab = (text) => `<span class="lab" title="${esc(text)}"><i>${esc(text)}</i></span>`;
export const roll = (root) => {
  for (const el of root.querySelectorAll(".lab")) {
    const more = el.firstElementChild.offsetWidth - el.clientWidth;
    el.classList.toggle("long", more > 1);
    if (more > 1) el.style.cssText = `--by:${-more - 2}px;--in:${Math.max(3, more / 28 + 2).toFixed(1)}s`;
  }
};
export const field = (label, html, hint = "") => `<div class="f"><span>${label}</span>${html}${hint ? `<small>${hint}</small>` : ""}</div>`;
export const seg = (action, choices, value) =>
  `<span class="seg w">${Object.entries(choices)
    .map(([k, n]) => btn(`${action}|${k}`, n, "", `aria-pressed="${String(value) === k}"`))
    .join("")}</span>`;
export const dialog = (title, body, { back = "", foot = "", find = "", small = false } = {}) =>
  `<div class="sh ${small ? "small" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="sh1">${back ? btn(back, ic("prev", 22), "ico", 'aria-label="Back"') : ""}<h3>${esc(title)}</h3>${btn("close", ic("x", 22), "ico", 'aria-label="Close"')}</div>${find ? `<div class="sh2">${find}</div>` : ""}<div class="sb">${body}</div>${foot ? `<div class="row end sh3">${foot}</div>` : ""}</div>`;
