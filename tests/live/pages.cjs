/* Pages that a card opens, own pages of rooms, and a dashboard that goes to a file and into another reader. Uses the test home of start.sh. */
const { ok, end, open, url, out } = require("./lib.cjs"), path = require("path"), fs = require("fs");
const copy = (x) => JSON.parse(JSON.stringify(x));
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
  const shot = (n) => page.screenshot({ path: path.join(out, `pages-${n}.png`) }), saved = () => app("!ed.dirty()");
  const reader = (name, model) => app(`app.call("package", { host: "192.168.1.10", name: arg.name, model: arg.model }).then((a) => { app.replace(a.panel); return a.panel.id; })`, { name, model });
  const area = await app(`app._hass.callWS({ type: "config/area_registry/create", name: "Test den" }).then((a) => a.area_id).catch(() => "test_den")`);
  for (const id of ["light.bed_light", "light.ceiling_lights", "switch.decorative_lights", "climate.ecobee"]) await app(`app._hass.callWS({ type: "config/entity_registry/get", entity_id: arg[0] }).then((e) => app._hass.callWS({ type: "config/device_registry/update", device_id: e.device_id, area_id: arg[1] }))`, [id, area]);
  await app("app.entities()"); await wait(400);
  const a = await reader("One", "623"), b = await reader("Two", "623");
  await app("(app.edit(arg), 0)", a); await wait(300);

  /* a page button makes its page */
  await app("(ed.start('page', {x:0,y:0,w:6,h:4}), ed.draw())"); await wait(150); await shot("1-target"); await act("togo|+"); await wait(300);
  ok("a page button makes its page and goes there", await app("ed.tab.hidden && ed.tab.cards.length === 1 && ed.tab.cards[0].kind === 'back' && ed.doc.tabs[0].cards[0].options.goto === ed.tab.id"));
  await el("#t-name").fill("Cellar"); await wait(200); ok("no tab bar for one tab and a page", (await el("#page .tb").count()) === 0);
  await app("(ed.sel = ed.tab.cards[0].id, ed.draw())"); await act("del"); ok("the way back cannot be deleted", await app("ed.tab.cards.length === 1"));
  await app("(ed.sel = null, ed.draw())"); await act("undo"); await wait(100); await act("undo"); await wait(100); ok("Undo takes card and page together", await app("ed.doc.tabs.length === 1 && ed.doc.tabs[0].cards.length === 0")); await act("redo"); await wait(100); await act("redo"); await wait(100);

  /* a room, its own page, lamps and automations */
  await app("(ed.cur = 0, ed.start('room', {x:0,y:4,w:12,h:4}), ed.draw())"); await act(`room|${area}`); await wait(300);
  ok("a room asks for nothing more", await app("!ed.needy(ed.chosen)")); await shot("2-room");
  await el("#f-goto").selectOption("+"); await until("an own page of the room is made of its devices", () => app("ed.tab.hidden && ed.tab.name === 'Test den' && ed.tab.cards.length >= 4"));
  await wait(500); await shot("3-own-page"); ok("its cards are in their squares", await app("ed.tab.cards.every(c => ed.fits(c, [c.id]))"));
  await app("(ed.cur = 0, ed.sel = ed.doc.tabs[0].cards[1].id, ed.draw())"); await act("lamps"); await wait(150); ok("lamps can be chosen", (await el('[data-a="toggle|light.bed_light"]').count()) === 1); await act("toggle|light.bed_light"); await act("devices"); await wait(200);
  ok("only the chosen lamp is on the card, the room stays", await app("ed.chosen.entities.join() === 'light.bed_light' && !!ed.chosen.options.area"));
  await act("runs|run_dim"); await wait(100); const runs = await el('[data-a^="runwith|"]').count(); ok("a button of the room can start a script", runs > 1); await el('[data-a^="runwith|"]').first().click(); await wait(100); ok("and it is kept", await app("!!ed.chosen.options.run_dim")); await shot("4-room-side");
  await act("newtab"); await wait(200); ok("a new tab stands before the pages", await app("ed.doc.tabs.map(t => +!!t.hidden).join('') === '0011'"));
  await act("inbar|0"); await wait(100); ok("a tab can become a page, with a way back", await app("ed.tab.hidden && ed.tab.cards[0].kind === 'back' && ed.doc.tabs.map(t => +!!t.hidden).join('') === '0111'")); await act("inbar|1"); await wait(100); ok("and a tab again", await app("!ed.tab.hidden && ed.inBar.length === 2"));
  await act("save"); await until("all of it can be saved", saved);

  /* try it: there and back */
  await app("(ed.cur = 0, ed.draw())"); await act("mode|try"); await until("the trial begins", () => app("!!ed.trial"));
  const touch = async (x, y) => { const box = await el("#page").boundingBox(), g = await app("[ed.grid.width, ed.grid.height]"); await page.mouse.click(box.x + (x / g[0]) * box.width, box.y + (y / g[1]) * box.height); await wait(700); };
  await touch(20, 14); ok("a tap on the button opens its page", (await app("ed.trial.tab")) === 2); await shot("5-try-page"); await touch(7, 8); ok("the arrow leads back", (await app("ed.trial.tab")) === 0);
  await touch(12, 34); ok("the name of the room opens its page", (await app("ed.trial.tab")) === 3); await shot("6-try-room"); await act("mode|edit");

  /* to a file, and into the second reader */
  await app("(ed.cur = 0, ed.draw())"); await act("boards"); await wait(100); await shot("7-boards");
  const [down] = await Promise.all([page.waitForEvent("download"), act("bsave")]), file = path.join(out, "dashboard.yaml"); await down.saveAs(file);
  const text = fs.readFileSync(file, "utf8"), raw = { stillpanel: 1, name: "One", squares: [12, 16], layout: await app("ed.doc"), names: { "light.bed_light": "Bed Light" }, rooms: { [area]: "Test den" } }; /* as files were before they were YAML */
  ok("the file has pages and names, and no key", /^stillpanel: 1\n/.test(text) && (text.match(/^ +- id: /gm) || []).length === 4 && /^names:\n(  .*\n)*  light\.bed_light: /m.test(text) && !/^\w*(key|pin)\w*:/im.test(text), text.slice(0, 1500));
  const give = async (name) => { const [choose] = await Promise.all([page.waitForEvent("filechooser"), act("bopen")]); await choose.setFiles(name); await wait(500); };
  await app("(app.edit(arg), 0)", b); await wait(300); await act("boards"); await give(file);
  await until("it opens on an empty reader as its dashboard and is saved", async () => (await saved()) && (await app("ed.panel.id")) === b && (await app("ed.panel.boards.length")) === 1);
  ok("exactly the same pages", await app("(() => { const plain = (d) => JSON.stringify([d, d.tabs.map((t) => t.cards.map((c) => [c.kind, c.x, c.y, c.w, c.h, c.entities, Object.entries(c.options).sort()]))].map((x, i) => i ? x : { ...x, tabs: x.tabs.map((t) => ({ ...t, cards: 0 })) })); return plain(ed.doc) === plain(app.info.panels.find(p => p.id === arg).boards[0].layout); })()", a));
  const pics = async (id) => app("Promise.all([0,1,2,3].map(tab => app.call('draw', { panel: arg, layout: ed.doc, tab }))).then(x => JSON.stringify(x.map((y) => Object.values(y))))", id); ok("and exactly the same picture", (await pics(a)) === (await pics(b)));

  /* from another home: other ids */
  const other = path.join(out, "other.yaml"); fs.writeFileSync(other, text.replaceAll("light.bed_light", "light.from_far").replaceAll(area, "far_room").replace("kind: page", "kind: hologram"));
  await act("boards"); await give(other); await wait(200); await shot("8-match"); ok("what is not here is asked for, what has the same name is proposed", (await app("ed.pick?.s")) === "match" && (await app("ed.pick.map['light.from_far'] === 'light.bed_light' && ed.pick.map.far_room === arg", area)));
  await act("match|light.from_far"); await wait(150); await act("swap|light.ceiling_lights"); await wait(150); await act("pour");
  await until("a second dashboard with the chosen lamp", async () => (await app("ed.panel.boards.length")) === 2 && (await app("ed.doc.tabs[0].cards.some(c => c.entities[0] === 'light.ceiling_lights')")) && (await saved()));
  ok("a card that nobody knows is left out", await app("ed.doc.tabs[0].cards.length === 1"));
  /* a file that wants to do harm */
  const bad = copy(raw), evil = '"><img src=x onerror="window.hurt=1">'; bad.name = evil; bad.layout.bar = evil; bad.layout.labels = evil; bad.layout.tabs[0].name = evil; bad.layout.tabs[0].icon = evil; bad.names["light.bed_light"] = evil;
  bad.layout.tabs[0].cards.push({ id: evil, kind: "text", x: 0, y: 8, w: 4, h: 2, entities: [], options: {} }, { id: "fine1", kind: "tile", x: 0, y: 10, w: 6, h: 2, entities: [evil, "light.gone_far"], options: { look: evil, icon: evil, name: evil, goto: evil } }); bad.names["light.gone_far"] = evil;
  fs.writeFileSync(other, JSON.stringify(bad)); await act("boards"); await give(other); await act("pour"); await until("a strange file opens without its strange parts", async () => (await app("ed.panel.boards.length")) === 3 && !(await app("ed.dirty()"))); await app("(ed.sel = 'fine1', ed.draw())"); await wait(300);
  ok("and none of its words becomes a part of the editor", (await page.evaluate(() => window.hurt === undefined)) && (await app("app.shadowRoot.querySelectorAll('img[src=x]').length")) === 0 && (await app("ed.doc.bar === 'bottom' && !ed.doc.tabs.some(t => t.cards.some(c => c.id.includes('<')))")));

  /* chains of pages */
  await app("(app.edit(arg), 0)", a); await wait(300); await act("newpage|" + (await app("ed.doc.tabs[0].id"))); await wait(100); const one = await app("ed.tab.id"); await act("newpage|" + (await app("ed.doc.tabs[0].id"))); await wait(100); const two = await app("ed.tab.id"); await act("newpage|" + (await app("ed.doc.tabs[0].id"))); await wait(100); const three = await app("ed.tab.id");
  await app("(() => { const t = (id) => ed.doc.tabs.find((q) => q.id === id), b = (id) => t(id).cards[0].options; b(arg[0]).goto = arg[1]; b(arg[1]).goto = arg[2]; ed.cur = ed.doc.tabs.indexOf(t(arg[1])); ed.sel = null; ed.draw(); })()", [one, two, three]); await act("deltab"); await wait(100);
  ok("a page deleted in the middle leaves the pages after it within reach", await app("ed.doc.tabs.find((q) => q.id === arg[0]).cards[0].options.goto === arg[2]", [one, two, three]));
  await app("(() => { const t = ed.doc.tabs.find((q) => q.id === arg); ed.cur = ed.doc.tabs.indexOf(t); t.cards.push({ id: 'sec1', kind: 'section', x: 0, y: 4, w: 12, h: 6, entities: [], options: {} }); Object.assign(t.cards[0], { x: 0, y: 5, w: 12, h: 2 }); ed.sel = 'sec1'; ed.draw(); })()", three); await act("delall"); await wait(100); ok("a section does not take the only way back with it", await app("ed.tab.cards.some((c) => c.kind === 'back')"));
  await app("(ed.moveTo(0), 0)"); ok("nor to another tab", await app("ed.doc.tabs.find((q) => q.id === arg).cards.some((c) => c.kind === 'back')", three));
  await app("(() => { const t = ed.doc.tabs.find((q) => q.id === arg[0]); t.cards = [t.cards[0]]; for (let i = 0; i < 9; i++) t.cards.push({ id: 'big' + i, kind: 'text', x: 0, y: 2 + i, w: 12, h: 4, entities: [], options: { text: 'x' } }); t.cards.push({ id: 'wide', kind: 'text', x: 0, y: 20, w: 14, h: 3, entities: [], options: {} }); ed.repack(); })()", [one, two, three]);
  ok("a page that is spread over several keeps what came after it", await app("(() => { let id = arg[0], n = 0; while (id && id !== arg[2] && n++ < 20) id = ed.doc.tabs.find((q) => q.id === id)?.cards.find((c) => c.kind === 'back')?.options.goto; return id === arg[2] && n > 1; })()", [one, two, three]));
  await app("(() => { while (ed.hist.length) ed.act('undo'); })()"); await wait(200); await app("(app.edit(arg), 0)", b); await wait(300);
  fs.writeFileSync(other, '{"a": 1}'); await act("boards"); await give(other); ok("another file is refused in words", /no dashboard/.test(await app("app.shadowRoot.querySelector('#toast').textContent"))); await act("close");

  await page.setViewportSize({ width: 390, height: 800 }); await app("(app.edit(arg), 0)", a); await wait(400); await shot("9-phone"); await act("boards"); await wait(150); await shot("10-phone-boards");
  ok("nothing sticks out on a phone", await app("(() => { const s = app.shadowRoot.querySelector('#sheet .sh'); return s.scrollWidth <= s.clientWidth + 1; })()")); await act("close");
  for (const id of [a, b]) await app("app.call('remove', { panel: arg })", id);
  ok("no errors", !errors.length, errors.join(" | ")); await browser.close(); end();
})().catch((e) => { console.log("STOPPED", e.message.slice(0, 600)); process.exit(1); });
