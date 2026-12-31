/* The whole way: pages made in the editor, shown and touched on a reader with a browser. Needs a fresh test Home Assistant. */
const { open, ok, end, url, out } = require("./lib.cjs");
const APP = "stillpanel-app ";
(async () => {
  const { browser, context, page, errors } = await open();
  const reader = await browser.newPage({ viewport: { width: 758, height: 1024 } });
  reader.on("pageerror", (e) => errors.push("reader: " + e.message));
  const el = (s) => page.locator(APP + s), act = (a) => el(`[data-a="${a}"]`).first().click();
  const app = (run, arg) => page.evaluate(([r, a]) => { const find = (n) => { for (const x of n.querySelectorAll("*")) { if (x.localName === "stillpanel-app") return x; const y = x.shadowRoot && find(x.shadowRoot); if (y) return y; } }; window.__app ??= find(document); return new Function("app", "ed", "a", "return " + r)(window.__app, window.__app.editor, a); }, [run, arg]);
  const state = (id) => page.evaluate((i) => { const h = document.querySelector("home-assistant").hass.states[i]; return h && { s: h.state, a: h.attributes }; }, id);
  const until = async (what, run, ms = 6000) => { const end = Date.now() + ms; let v; while (Date.now() < end) { v = await run(); if (v) break; await page.waitForTimeout(80); } ok(what, v); return v; };
  const cards = () => app("ed.tab.cards.map(c => ({...c}))");
  const spot = async (x, y) => { const b = await el("#page").boundingBox(), a = await app("({...ed.area(), M: ed.M})"); return [b.x + (a.x + (x + 0.5) * a.cw) * a.M, b.y + (a.y + (y + 0.5) * a.ch) * a.M]; };
  const drag = async (a, b, steps = 6) => { const p = await spot(...a), q = await spot(...b); await page.mouse.move(...p); await page.mouse.down(); await page.mouse.move(...q, { steps }); await page.mouse.up(); };
  const tap = async (x, y) => page.mouse.click(...(await spot(x, y)));
  const clear = () => app("(ed.push(), ed.doc.tabs = [{id:'home',name:'Home',icon:'home',cards:[]}], ed.cur = 0, ed.sel = null, ed.draw())");

  /* connect */
  await page.goto(url + "/stillpanel");
  await page.waitForSelector(APP + ".headline", { timeout: 60000 });
  await reader.goto(url + "/stillpanel-reader");
  const code = await reader.textContent("#words i");
  await act("add"); await act("kind|browser");
  await el("#code").fill("000001"); await act("pair");
  await until("a wrong number is refused", () => el(".err").textContent());
  await until("the sheet names who waits", async () => /Waiting: Browser/.test(await el("#sheet").textContent()));
  await el("#code").fill(code); await el("#s-name").fill("Hall <b>panel</b>"); await el("#s-inches").selectOption("6"); await act("pair");
  await page.waitForSelector(APP + "#page .start");
  ok("a name is text, not HTML", (await el(".who b").textContent()) === "Hall <b>panel</b>");
  ok("12 by 16 squares", (await app("[ed.grid.columns, ed.grid.rows].join()")) === "12,16");
  await until("the reader is connected", () => app("ed.panel.online"), 9000);

  /* a tap on a square, a choice, a device */
  await until("samples of all widgets", () => app("Object.keys(ed.samples.kinds).length === 26"));
  await tap(1, 1);
  await page.waitForSelector(APP + "#sheet .wg.big");
  await act("choose|clock");
  ok("a clock stands there", (await cards())[0]?.kind === "clock");
  await until("its picture comes", () => el(".it .paper img:visible").count());
  await act("undo"); ok("undo takes it back", !(await cards()).length);
  await act("redo"); ok("redo brings it again", (await cards()).length === 1);
  await clear();

  /* drag over squares */
  await drag([0, 0], [11, 2]);
  await page.waitForSelector(APP + "#sheet .wg.big"); await act("choose|light");
  ok("lamps of the demo home are offered", (await el('#sheet [data-a^="device|light."]').count()) > 3);
  await el("#sq").pressSequentially("ceiling");
  ok("the search finds one", (await el('#sheet [data-a^="device|light."]').count()) === 1 && (await el("#sq").inputValue()) === "ceiling");
  await act("device|light.ceiling_lights");
  let c = (await cards())[0];
  ok("the lamp fills the marked squares", c.x === 0 && c.y === 0 && c.w === 12 && c.h === 3 && c.entities[0] === "light.ceiling_lights", JSON.stringify(c));

  /* from the library, by drag */
  const lib = await el('#lib [data-drag="tile"]'); await lib.scrollIntoViewIfNeeded(); const b = await lib.boundingBox(), to = await spot(3, 6);
  await page.mouse.move(b.x + 20, b.y + 20); await page.mouse.down(); await page.mouse.move(b.x + 60, b.y + 40, { steps: 3 }); await page.mouse.move(...to, { steps: 8 }); await page.mouse.up();
  await page.waitForSelector(APP + '#sheet [data-a^="device|"]'); await act("device|switch.decorative_lights");
  c = (await cards())[1]; ok("the dropped card stands under the pointer", c?.kind === "tile" && c.y === 5, JSON.stringify(c));
  await act("libtab|devices"); await el("#lq").fill("front door"); await act("libdev|lock.front_door"); await act("libtab|widgets");
  ok("a device from the list brings its own card", (await cards())[2]?.kind === "lock");

  /* move, change places, resize */
  await drag([1, 6], [1, 9]); c = (await cards()).find((x) => x.kind === "tile"); ok("a card moves", c.y === 8, JSON.stringify(c));
  const was = JSON.stringify(await cards()); await drag([1, 9], [-6, 9]); ok("a card stays on the page", (await cards()).every((x) => x.x >= 0));
  let grip = await el(".grip").boundingBox(); await page.mouse.move(grip.x + 17, grip.y + 17); await page.mouse.down(); await page.mouse.move(grip.x + 120, grip.y + 60, { steps: 6 }); await page.mouse.up();
  let c2 = (await cards()).find((x) => x.kind === "tile"); ok("it grows", c2.w > c.w && c2.h > c.h, JSON.stringify(c2));
  await until("the picture follows the size", () => app("ed.tab.cards.every(c => ed.pics[c.id]?.look === ed.look(c))"));
  await act("grow|w|-1"); ok("a step smaller", (await cards()).find((x) => x.kind === "tile").w === c2.w - 1);
  await app("(ed.push(), ed.tab.cards = [{id:'a',kind:'clock',x:0,y:0,w:6,h:4,entities:[],options:{look:'digital'}},{id:'b',kind:'date',x:6,y:0,w:6,h:4,entities:[],options:{}}], ed.sel = null, ed.draw())");
  await drag([1, 1], [7, 1]); const sw = await cards(); ok("two cards change places", sw.find((x) => x.id === "a").x === 6 && sw.find((x) => x.id === "b").x === 0, JSON.stringify(sw));
  await el("#page").focus(); await page.keyboard.press("ArrowDown"); ok("arrow keys move", (await cards()).find((x) => x.id === "a").y === 1);
  await page.keyboard.press("Delete"); ok("Delete removes", (await cards()).length === 1);

  /* sections and places */
  await clear(); await act("places|2");
  ok("two sections with places", (await cards()).filter((x) => x.kind === "section").length === 2 && (await cards()).filter((x) => x.kind === "slot").length > 3);
  await page.screenshot({ path: out + "/e1-places.png" });
  await el(".plus").first().click(); ok("a section cannot go into a section", !(await el('#sheet [data-a="choose|section"]').count()));
  await act("choose|weather"); await act("device|weather.demo_weather_south"); c = (await cards()).find((x) => x.kind === "weather");
  ok("the place is filled", c && !(await cards()).some((s) => s.kind === "slot" && s.x === c.x && s.y === c.y));
  await tap(3, 0); await until("the section is chosen", async () => /Section/.test(await el("#side h3").first().textContent()));
  await el("#f-title").fill("Outside"); ok("the title changes", (await cards()).find((x) => x.id && x.kind === "section").options.title === "Outside");

  /* the template, tabs, bar */
  await act("templates"); await act("template|0"); ok("three tabs", (await app("ed.doc.tabs.length")) === 3);
  await app("(ed.sel = null, ed.draw())"); await act("bar|top"); await act("labels|icon"); await until("the bar is at the top", () => el(".tb.top").count()); await act("bar|bottom"); await act("labels|both");
  await act("newtab"); await el("#t-name").fill("Doors"); await act("icons|t"); await act("icon|door"); ok("a new tab with name and icon", (await app("ed.tab.name + ed.tab.icon")) === "Doorsdoor");
  for (const id of ["lock.front_door", "cover.garage_door", "todo.shopping", "climate.hvac"]) await app("ed.act('libdev', a)", id);
  ok("four cards of devices", (await cards()).map((x) => x.kind).join() === "lock,cover,list,climate", JSON.stringify(await cards()));
  await act("tab|0");
  await app("(() => { const T = ed.tab.cards, L = T.filter(c => c.kind === 'light'); L[0].entities = ['light.ceiling_lights']; L[1].entities = ['light.kitchen_lights']; T.find(c => c.kind === 'weather').entities = ['weather.demo_weather_south']; T.find(c => c.kind === 'status').entities = ['lock.front_door']; T.find(c => c.kind === 'agenda').entities = ['calendar.family']; ed.draw(); })()");
  await page.reload(); await page.waitForSelector(APP + "#page .it"); await page.evaluate(() => { delete window.__app; });
  ok("unsaved work is back after a reload", (await app("ed.doc.tabs.length")) === 4 && (await app("ed.dirty()")));

  /* try it: nothing is switched */
  await act("mode|try"); await until("the trial shows the page", () => el("[data-hot]").count());
  const before = await state("light.ceiling_lights");
  const hot = async (test) => app("(() => { const t = ed.trial.areas.filter(new Function('q', 'return ' + a)); return t.length ? t[0][0] : null })()", test);
  const off = await app("(() => { const t = ed.trial.areas.filter(q => q[6]).sort((p, q) => p[2] - q[2] || p[1] - q[1]); return t[0][0] })()");
  const image0 = await app("ed.trial.image"); await el(`[data-hot="${off}"]`).click(); await until("the picture answers", async () => (await app("ed.trial.image")) !== image0);
  ok("the lamp itself is not switched", JSON.stringify(await state("light.ceiling_lights")) === JSON.stringify(before));
  await page.screenshot({ path: out + "/e2-try.png" }); await act("mode|edit");

  /* save: the reader shows the same picture */
  await act("save"); await until("saved", async () => !(await app("ed.dirty()")));
  const whole = async () => reader.evaluate(() => { const k = document.getElementById("c"); return [k.width, k.height, k.getContext("2d").getImageData(0, 0, k.width, k.height).data.reduce((s, v, i) => (i % 4 ? s : s + (v < 128)), 0)]; });
  await until("the reader draws the page", async () => (await whole())[2] > 30000); await reader.waitForTimeout(500);
  await reader.screenshot({ path: out + "/e3-reader.png" }); await page.screenshot({ path: out + "/e3-editor.png" });

  /* touches on the reader; places are in mm of the 6-inch page */
  const touch = async (mmx, mmy) => { const s = await reader.evaluate(() => { const k = document.getElementById("c").getBoundingClientRect(); return [k.left, k.top, k.width]; }), k = s[2] / (await app("ed.grid.width")); await reader.mouse.click(s[0] + mmx * k, s[1] + mmy * k); };
  const at = async (id, fx, fy) => { const a = await app("ed.area()"), q = (await cards()).find((x) => x.id === id || x.kind === id); return [a.x + (q.x + q.w * fx) * a.cw, a.y + (q.y + q.h * fy) * a.ch]; };
  await touch(...(await at("light", 0.07, 0.7))); await until("the first button turns the lamp off", async () => (await state("light.ceiling_lights")).s === "off");
  await touch(...(await at("light", 0.94, 0.7))); await until("the last one makes it full", async () => (await state("light.ceiling_lights")).a.brightness === 255);
  const n = await whole(); await page.evaluate(() => document.querySelector("home-assistant").hass.callService("light", "turn_off", { entity_id: "light.ceiling_lights" }));
  await until("a change in the home reaches the reader", async () => (await whole())[2] !== n[2], 4000);
  const tabAt = (i, of) => [(i + 0.5) * (91 / of), 123 - 6];
  await touch(...tabAt(3, 4)); await act("tab|3"); await reader.waitForTimeout(900); await reader.screenshot({ path: out + "/e4-doors.png" });
  await touch(...(await at("lock", 0.5, 0.5))); await reader.waitForTimeout(700); await reader.screenshot({ path: out + "/e5-lock.png" });
  ok("an unlock is asked first", (await state("lock.front_door")).s === "locked");
  await touch(65, 73); await until("Unlock unlocks", async () => (await state("lock.front_door")).s === "unlocked", 8000);
  await reader.waitForTimeout(1500); /* the question is gone from the reader a moment after the lock has moved */
  await touch(...(await at("list", 0.5, 0.35))); await until("a tick on the list is saved", async () => (await state("todo.shopping")).s === "3");
  await touch(...(await at("list", 0.93, 0.09))); await reader.waitForTimeout(700); await reader.screenshot({ path: out + "/e6-keys.png" });
  await browser.contexts()[0]; ok("no errors in the pages", !errors.length, JSON.stringify(errors));

  /* somebody else saves */
  await app("(ed.push(), ed.doc.tabs[0].name = 'Mine', ed.draw())"); await app("app.call('save', {panel: ed.panel.id, board: ed.panel.board, layout: ed.panel.layout, rev: ed.panel.rev})");
  await page.waitForTimeout(400); await act("save"); await until("two editors: a question", () => el('[data-a="mine"]').count()); await act("mine"); await until("mine is saved", async () => !(await app("ed.dirty()")));

  /* settings, PIN, removal */
  await act("view|setup"); await until("what the reader shows", () => el("[data-shot] img").count()); await page.waitForTimeout(1600);
  ok("the green dot stays beside its word", await el(".dot.ok").first().evaluate((d) => { const a = d.getBoundingClientRect(), b = d.parentElement.getBoundingClientRect(); return a.width === 10 && a.top >= b.top && a.bottom <= b.bottom && getComputedStyle(d).opacity === "1"; }));
  await page.screenshot({ path: out + "/e7-readers.png", fullPage: true });
  const id = await app("app.info.panels[0].id");
  await act(`set|${id}|guard|pin`); await el("#s-pin").fill("12"); await act("savepin"); await until("a short PIN is refused", () => el(".err").textContent()); await el("#s-pin").fill("2580"); await act("savepin");
  await until("the PIN is on", () => app("app.info.panels[0].settings.guard === 'pin' && app.info.panels[0].has_pin"));
  ok("no key and no PIN reach the editor", !/"(key|hash|salt|pin)":/.test(JSON.stringify(await app("app.call('get')"))));
  await act(`set|${id}|home_after|5`); await until("a setting is kept", () => app("app.info.panels[0].settings.home_after === 5"));
  await reader.setViewportSize({ width: 1024, height: 700 }); await until("another size is noticed", () => el(`[data-a="size|${id}"]`).count(), 9000); await act(`size|${id}`); await until("and taken over", () => app("app.info.panels[0].device.width === 1024")); await act(`edit|${id}`);
  await until("the cards find places on the wide screen", async () => (await app("ed.grid.columns > ed.grid.rows")) && (await app("ed.doc.tabs.every(t => t.cards.every(c => c.x + c.w <= ed.grid.columns && c.y + c.h <= ed.grid.rows))"))); await page.waitForTimeout(700); await page.screenshot({ path: out + "/e8-wide.png" });
  await act("save"); await until("and can be saved", async () => !(await app("ed.dirty()")));
  await act("view|setup"); await act(`remove|${id}`); await act("yes"); await until("the reader notices that it was removed", async () => /removed/.test(await reader.textContent("#words")), 9000);
  ok("no errors at the end", !errors.length, JSON.stringify(errors));
  await browser.close(); end();
})().catch((e) => { console.log("FAILED", (e.stack || e.message).slice(0, 1500)); end(); process.exit(1); });
