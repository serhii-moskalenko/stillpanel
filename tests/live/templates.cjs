/* A template: the page stands at once, yellow cards ask for a device, and one leads to the next. Needs a fresh test Home Assistant. */
const { open, ok, end, url, out } = require("./lib.cjs");
const APP = "stillpanel-app ";
const helpers = (page) => {
  const el = (s) => page.locator(APP + s), wait = (ms) => page.waitForTimeout(ms);
  const app = (run, arg) => page.evaluate(([r, a]) => { const find = (n) => { for (const x of n.querySelectorAll("*")) { if (x.localName === "stillpanel-app") return x; const y = x.shadowRoot && find(x.shadowRoot); if (y) return y; } }; if (!window.__app?.isConnected) window.__app = find(document); return new Function("app", "ed", "a", "return " + r)(window.__app, window.__app.editor, a); }, [run, arg]);
  const until = async (what, run, ms = 6000) => { const stop = Date.now() + ms; let v; while (Date.now() < stop) { try { v = await run(); } catch { v = false; } if (v) break; await wait(80); } ok(what, v); return v; };
  const load = async () => { await page.goto(url + "/stillpanel"); await page.waitForSelector(APP + '[data-a="view|setup"]', { timeout: 60000 }); await until("the app is there", () => app("!!(app.editor && ed.samples.templates.length && Object.keys(ed.ent).length)"), 20000); };
  return { el, app, until, load, wait, act: (a) => el(`[data-a="${a}"]:visible`).first().click(), left: () => app("ed.unconnected().length"), pics: () => until("the pictures are there", () => app("ed.tab.cards.every(c => c.kind === 'section' || c.kind === 'slot' || !ed.$(`[data-of=\"${c.id}\"] img`)?.hidden)")) };
};
(async () => {
  const { browser, page, errors } = await open({ width: 1440, height: 940 }), { el, app, until, load, wait, act, left, pics } = helpers(page);
  await load();
  const id = await app("app.call('package', {name: 'Hallway', model: '623', host: '127.0.0.1'}).then(r => (app.replace(r.panel), app.edit(r.panel.id), r.panel.id))");
  ok("no yellow bar on an empty page", !(await el("#todo").isVisible()));
  await page.screenshot({ path: out + "/t-start.png" });
  await el(".start .pri").click(); await until("three templates", async () => (await el(".ex").count()) === 3); await wait(200); await page.screenshot({ path: out + "/t-list.png" });
  await app("(ed.ent = Object.fromEntries(Object.entries(ed.ent).filter(([k]) => k !== 'todo.shopping_list')), 0)"); /* a home with one list */
  await act("template|0"); await pics();
  const all = await app("ed.bindable().length"), first = await left();
  ok("the only list connected itself", await app("ed.doc.tabs[1].cards.find(c => c.kind === 'list').entities.length === 1"));
  ok("nothing that starts something connected itself", await app("ed.doc.tabs[1].cards.filter(c => c.kind === 'action').every(c => !c.entities.length)"));
  ok("the bar counts", (await el("#todo b").textContent()) === `${all - first} of ${all} connected`, await el("#todo b").textContent());
  ok("yellow marks say what to choose", (await el(".need .ask").allTextContents()).join() === "Choose weather,Choose sensors,Choose a lamp,Choose a lamp,Choose calendars", (await el(".need .ask").allTextContents()).join());
  await wait(500); await page.screenshot({ path: out + "/t-used.png" });

  /* one tap opens the list, one more connects, and the next card is chosen */
  const lamp = await app("ed.tab.cards.filter(c => c.kind === 'light').map(c => c.id)");
  await el(`.it[data-id="${lamp[0]}"]`).click(); ok("a tap opens the list", (await app("ed.pick?.s + ed.pick?.edit")) === "device" + lamp[0]);
  ok("only what fits", await app("[...ed.$('#sheet').querySelectorAll('[data-a^=\"device|\"]')].every(b => b.dataset.a.startsWith('device|light.'))"));
  await page.screenshot({ path: out + "/t-choose.png" });
  await act("device|light.ceiling_lights"); ok("it is connected and checked", (await left()) === first - 1 && (await el(`.it[data-id="${lamp[0]}"] .ok`).count()) === 1);
  ok("the next one is chosen", (await app("ed.sel")) === lamp[1]);
  await wait(500); await page.screenshot({ path: out + "/t-next.png" });

  /* Next passes over what was closed */
  await act("next"); ok("Next opens the chosen card", (await app("ed.pick.edit")) === lamp[1]);
  await act("close"); await act("next"); ok("Next goes on after a card that was closed", (await app("ed.pick.edit")) !== lamp[1]); await act("close");

  /* a card is dragged as before, and not opened by it */
  const box = await el(`.it[data-id="${lamp[1]}"]`).boundingBox(); await page.mouse.move(box.x + 60, box.y + 20); await page.mouse.down(); await page.mouse.move(box.x + 60, box.y + 140, { steps: 6 }); await page.mouse.up();
  ok("a drag moves a yellow card and opens nothing", await app("!ed.pick")); if (await app("ed.hist.length > 2")) await act("undo");

  /* delete, undo, the other tabs */
  const now = await left(); await app("(ed.connect(ed.card(a)), ed.draw())", lamp[1]); await act("unwanted"); ok("an unwanted card is gone", (await left()) === now - 1 && !(await app("!!ed.card(a)", lamp[1])));
  await act("undo"); ok("Undo brings it back", (await left()) === now);
  await app("(ed.connect(ed.card(a)), ed.draw())", lamp[1]); await act("device|light.kitchen_lights");
  await act("save"); await until("it can be saved in between", () => app("!ed.dirty()")); ok("and tells what is open", /still need/.test(await page.locator(APP + "#toast").textContent()));
  ok("the reader is not shown made-up things", await app("app.call('try', {panel: ed.panel.id, layout: ed.doc, tab: 0}).then(r => !r.image.includes('undefined'))"));
  for (let i = 0; i < 20 && (await left()); i++) {
    const was = await left();
    if (!(await app("!!ed.pick"))) await act("next");
    const many = await el('#sheet [data-a^="toggle|"]').count();
    await el(`#sheet [data-a^="${many ? "toggle" : "device"}|"]`).first().click(); if (many) await act("devices");
    if ((await left()) !== was - 1) { ok("each choice connects one card", false, await app("JSON.stringify(ed.pick)")); break; }
    if (i === 0) await wait(300);
  }
  ok("everything is connected", (await left()) === 0 && !(await el("#todo").isVisible()) && /Everything is connected/.test(await page.locator(APP + "#toast").textContent()));
  await act("save"); await until("it is saved", () => app("!ed.dirty()")); await pics();

  /* a finished tab leads to the next one by itself */
  await act("templates"); await act("template|2"); const last = await app("ed.tab.cards.filter(c => ed.needy(c)).map(c => c.id)");
  for (const one of last) { await app("(ed.connect(ed.card(a)), ed.draw())", one); const many = await el('#sheet [data-a^="toggle|"]').count(); await el(`#sheet [data-a^="${many ? "toggle" : "device"}|"]`).first().click(); if (many) await act("devices"); }
  if (await left()) await until("the next tab opens by itself", () => app("ed.cur === 1 && !!ed.sel"), 3000);
  await act("templates"); await act("template|1"); ok("Bedside has one page", (await app("ed.doc.tabs.length")) === 1);

  /* with a finger, on a phone */
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, storageState: undefined });
  await phone.addInitScript((t) => localStorage.setItem("hassTokens", t), await page.evaluate(() => localStorage.getItem("hassTokens")));
  const p = await phone.newPage(), q = helpers(p); p.on("pageerror", (e) => errors.push(e.message)); await q.load(); await q.app("(app.edit(a), 0)", id);
  await q.el('[data-a="templates"]:visible').first().tap(); await q.wait(400); await p.screenshot({ path: out + "/t-phone-list.png" }); await q.el('[data-a="template|1"]').tap(); await q.pics(); await q.wait(400); await p.screenshot({ path: out + "/t-phone.png" });
  const bulb = await q.app("ed.tab.cards.find(c => c.kind === 'light').id"); await q.app("(ed.sel = null, ed.draw())"); await q.el(`.it[data-id="${bulb}"]`).tap(); await q.wait(500);
  ok("a finger opens the list, and it stays", (await q.app("ed.pick?.edit")) === bulb && !(await q.app("ed.card(a).entities.length", bulb))); await p.screenshot({ path: out + "/t-phone-choose.png" });
  await q.el('[data-a^="device|light."]').first().tap(); await q.wait(300); ok("and connects", (await q.app("ed.card(a).entities.length", bulb)) === 1);
  ok("nothing is wider than the phone", await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));

  ok("no errors", !errors.length, JSON.stringify(errors)); await app("app.call('remove', {panel: a})", id); await browser.close(); end();
})().catch((e) => { console.log("FAILED", e.message.slice(0, 900)); process.exit(1); });
