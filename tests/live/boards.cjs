/* Several dashboards for a reader: make, copy, show, rename, delete; copy to another reader. Uses the test home of start.sh. */
const { ok, end, open, url, out } = require("./lib.cjs"), path = require("path");
(async () => {
  const { browser, page, errors } = await open();
  await page.goto(url + "/stillpanel"); await page.waitForFunction(() => document.querySelector("home-assistant")?.hass?.callWS, null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  const app = (code, arg) => page.evaluate(([code, arg]) => {
    const find = (root) => { for (const el of root.querySelectorAll("*")) { if (el.localName === "stillpanel-app") return el; const inner = el.shadowRoot && find(el.shadowRoot); if (inner) return inner; } return null; };
    const app = find(document), ed = app?.editor; return new Function("app", "ed", "arg", "return " + code)(app, ed, arg);
  }, [code, arg]);
  const el = (s) => page.locator("stillpanel-app").locator(s), act = (a) => el(`[data-a="${a}"]:visible`).first().click();
  const wait = (ms) => page.waitForTimeout(ms), until = async (what, test) => { for (let i = 0; i < 60; i++) { if (await test()) return ok(what, true); await wait(100); } ok(what, false); };
  const names = () => app("ed.panel.boards.map(b => b.name).join()"), shown = () => app("ed.panel.boards.find(b => b.id === ed.panel.shown).name");
  const shot = (n) => page.screenshot({ path: path.join(out, `boards-${n}.png`) });
  const reader = (name, w, h, dpi) => app(`app.call("package", { host: "192.168.1.10", name: arg.name, model: arg.model }).then((a) => { app.replace(a.panel); return a.panel.id; })`, { name, model: w });
  const a = await reader("First", "623"), b = await reader("Second", "622");
  await app("(app.edit(arg), 0)", a); await wait(300);
  ok("a reader begins with one dashboard", (await names()) === "Main" && (await shown()) === "Main");

  await act("templates"); await act("template|0"); await wait(200); await act("save"); await until("Main is saved", async () => !(await app("ed.dirty()")));
  const cards = await app("ed.doc.tabs.flatMap(t => t.cards).length");
  await act("boards"); await act(`bcopy|${await app("ed.panel.board")}`); await el("#b-name").fill("Night");
  await app("(ed.draw(), 0)"); ok("a typed name outlives news", (await el("#b-name").inputValue()) === "Night");
  await page.keyboard.press("Enter");
  await until("a copy is there and saved", async () => (await names()) === "Main,Night" && (await app("ed.panel.title")) === "Night" && !(await app("ed.dirty()")));
  ok("with all cards, and Main still on the reader", (await app("ed.doc.tabs.flatMap(t => t.cards).length")) === cards && (await shown()) === "Main");
  await shot("1-other");
  await act(`show|${await app("ed.panel.board")}`); await until("“Show it” shows it", async () => (await shown()) === "Night"); ok("then the button is Save again", await el('#top [data-a="save"]').count());

  await act("boards"); await act("bnew"); await el("#b-name").fill("Guests"); await act("bdone"); await until("a new one is empty", async () => (await app("ed.panel.title")) === "Guests" && (await app("ed.doc.tabs[0].cards.length")) === 0);
  await app("(ed.add('text', {x:0,y:0,w:6,h:2}, [], {text:'Hello'}), ed.draw())"); ok("work on it is not saved yet", await app("ed.dirty()"));
  await act("boards"); await wait(150); await shot("2-list"); await act("board|main"); await wait(200); ok("another one opens", (await app("ed.panel.title")) === "Main" && !(await app("ed.dirty()")));
  await act("boards"); await act(`board|${await app("ed.panel.boards[2].id")}`); await wait(200); ok("the unsaved work waits in its own dashboard", (await app("ed.dirty()")) && (await app("ed.doc.tabs[0].cards.length")) === 1);
  await act("save"); await wait(500); ok("saving one leaves the others alone", (await app("ed.panel.boards.map(b => b.layout.tabs.flatMap(t => t.cards).length).join()")) === `${cards},${cards},1` && (await shown()) === "Night");

  await act("boards"); await act(`bname|${await app("ed.panel.board")}`); await el("#b-name").fill("main"); await act("bdone"); await until("two never have the same name", async () => (await names()) === "Main,Night,main 2"); await act("close");
  const gone = await app("ed.panel.board"); await act("boards"); await act(`bdel|${gone}`); await shot("3-delete"); await act("bgone"); await until("deleted, and the shown one opens", async () => (await names()) === "Main,Night" && (await app("ed.panel.title")) === "Night");
  await act("close");

  await act("boards"); await act("bcopy|main"); await el("#b-name").fill("From the hall"); await el("#b-to").selectOption(b); await shot("4-copy"); await act("bdone");
  await until("a copy goes to another reader", async () => (await app("ed.panel.id")) === b && (await names()) === "Main,From the hall");
  await wait(600); const g = await app("[ed.grid.columns, ed.grid.rows]");
  ok("its cards stand in the squares of that screen", await app("ed.doc.tabs.every(t => t.cards.every(c => c.x + c.w <= arg[0] && c.y + c.h <= arg[1]))", g)); ok("and nothing changed on the first", (await app("app.info.panels.find(p => p.id === arg).boards.length", a)) === 2);

  await act("view|setup"); await wait(300); await el(`[data-board="${b}"]`).selectOption({ label: "From the hall" }); await until("Readers changes it too", () => app("app.info.panels.find(p => p.id === arg).shown !== 'main'", b));
  const night = await app("Object.values(app._hass.states).find(s => s.entity_id.startsWith('select.first') && s.attributes.options?.includes('Night'))?.state"); ok("Home Assistant has it as an entity", night === "Night", night); await shot("5-readers");
  await page.setViewportSize({ width: 390, height: 800 }); await app("(app.edit(arg), 0)", a); await wait(400); await shot("6-phone"); await act("boards"); await wait(150); await shot("7-phone-list");
  ok("nothing sticks out on a phone", await app("(() => { const s = app.shadowRoot.querySelector('#sheet .sh'); return s.scrollWidth <= s.clientWidth + 1; })()"));
  await act("close"); for (const id of [a, b]) await app("app.call('remove', { panel: arg })", id);
  ok("no errors", !errors.length, errors.join(" | ")); await browser.close(); end();
})();
