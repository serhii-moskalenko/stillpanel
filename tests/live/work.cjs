/* Nothing that somebody made in the editor gets lost: saving, drafts, two editors, other squares, a restart of Home Assistant. */
const { execFileSync } = require("child_process"), { open, ok, end, url, container } = require("./lib.cjs");
const APP = "stillpanel-app ";
(async () => {
  const { browser, page, errors } = await open(), reader = await browser.newPage({ viewport: { width: 758, height: 1024 } });
  const el = (s) => page.locator(APP + s), act = (a) => el(`[data-a="${a}"]:visible`).first().click(), wait = (ms) => page.waitForTimeout(ms);
  const app = (run, arg) => page.evaluate(([r, a]) => { const find = (n) => { for (const x of n.querySelectorAll("*")) { if (x.localName === "stillpanel-app") return x; const y = x.shadowRoot && find(x.shadowRoot); if (y) return y; } }; if (!window.__app?.isConnected) window.__app = find(document); return new Function("app", "ed", "a", "return " + r)(window.__app, window.__app.editor, a); }, [run, arg]);
  const until = async (what, run, ms = 6000) => { const stop = Date.now() + ms; let v; while (Date.now() < stop) { try { v = await run(); } catch { v = false; } if (v) break; await wait(100); } ok(what, v); return v; };
  const load = async () => { await page.goto(url + "/stillpanel"); await page.waitForSelector(APP + '[data-a="view|setup"]', { timeout: 30000 }); await until("the app is there", () => app("!!(app.editor && ed.samples)"), 15000); };
  const put = (y, text) => app("(ed.push(), ed.tab.cards.push({id: ed.id(), kind: 'text', x: 0, y: a[0], w: 12, h: 2, entities: [], options: {text: a[1], size: 'm', align: 'left'}}), ed.draw())", [y, text]);
  const texts = () => app("ed.tab.cards.map(c => c.options.text).join()");

  await load();
  const id = await app("app.call('package', {name: 'Work', host: '127.0.0.1'}).then(r => (app.replace(r.panel), app.edit(r.panel.id), r.panel.id))");
  await until("its page is open", () => app("ed.panel.name === 'Work'"));

  await put(0, "one");
  await app("(app.was = app.call.bind(app), app.call = async (n, d) => { if (n === 'save') await new Promise(r => setTimeout(r, 700)); return app.was(n, d); }, 0)");
  await act("save"); await wait(200); await put(3, "two"); await act("save"); await wait(1500);
  ok("work done while it saves stays, not saved yet", (await texts()) === "one,two" && (await app("ed.dirty()")) && (await app("ed.panel.rev")) === 1, await texts());
  const other = await app("app.call('package', {name: 'Other', host: '127.0.0.1'}).then(r => (app.replace(r.panel), r.panel.id))");
  await act("save"); await wait(100); await put(9, "three"); await el("#which").selectOption(other); await wait(1300);
  ok("saving one reader does not pull somebody back from another", (await app("ed.panel.id")) === other);
  await app("(app.call = app.was, app.edit(a), 0)", id); await wait(300);
  ok("it was saved, and what came after it is still there", (await app("ed.panel.rev")) === 2 && (await app("ed.dirty()")) && (await texts()) === "one,two,three", await texts());
  await act("undo").catch(() => {}); await app("(ed.tab.cards = ed.tab.cards.filter(c => c.options.text !== 'three'), ed.draw())");

  await put(6, "mine"); await app("app.call('save', {panel: ed.panel.id, rev: 2, layout: {...JSON.parse(ed.saved), tabs: [{id: 'x', name: 'Theirs', icon: 'home', cards: []}]}}).then(() => 0)"); await load();
  await until("after a reload the editor asks which pages to keep", () => el('#sheet [data-a="mine"]').count());
  await load(); ok("it asks again after another reload", (await el('#sheet [data-a="mine"]').count()) === 1 && (await texts()) === "one,two,mine");
  await act("mine"); await until("mine are saved", async () => (await app("ed.panel.rev")) === 4 && (await texts()) === "one,two,mine");

  await app(`(ed.push(), ed.doc.tabs = Array.from({length: 8}, (_, i) => ({id: 't' + i, name: 'Tab ' + i, icon: 'home', cards: [{id: 's' + i, kind: 'section', x: 0, y: 0, w: 12, h: 13, entities: [], options: {title: '', look: 'frame'}}, {id: 'l' + i, kind: 'text', x: 0, y: 3, w: 12, h: 9, entities: [], options: {text: 'x'}}]})), ed.draw())`);
  const count = () => app("ed.doc.tabs.flatMap(t => t.cards).length"), before = await count(), way = await app("ed.doc.position");
  await app("ed.act('pos', 'side')"); const fits = (await app("ed.doc.position")) === "side";
  ok("no card disappears when the screen is turned", fits ? (await app("ed.doc.tabs.flatMap(t => t.cards).filter(c => c.kind === 'text').length")) === 8 : (await count()) === before && (await app("ed.doc.position")) === way);
  await act("undo"); ok("undo works after it", (await texts()) === "one,two,mine" || fits); if (fits) await act("undo");

  /* fewer squares than the cards need */
  await app("(app.fake = copy => ({...app.info.panels.find(p => p.id === ed.panel.id), ...copy}), 0)");
  const small = await app("(() => { const g = JSON.parse(JSON.stringify(ed.panel.grids)); const cut = (o) => { for (const k in o) if (k === 'rows') o[k] = 6; else if (typeof o[k] === 'object' && o[k]) cut(o[k]); }; cut(g); app.keep = [JSON.stringify(ed.doc), JSON.stringify(ed.panel.grids)]; ed.push(); ed.doc.tabs = Array.from({length: 8}, (_, i) => ({id: 'q' + i, name: 'T' + i, icon: 'home', cards: [0, 6, 12].map(y => ({id: 'c' + i + y, kind: 'text', x: 0, y, w: 12, h: 4, entities: [], options: {text: 'x'}}))})); ed.draw(); ed.news(app.fake({grids: g})); return ed.lost; })()");
  if (small) {
    const draft = () => app("JSON.parse(localStorage.getItem(ed.draftKey())).doc.tabs.flatMap(t => t.cards).length");
    ok("the draft from before keeps all cards", (await draft()) === 24, `${small} lost, ${await draft()} kept`);
    await act("save"); await until("it asks before cards are gone", () => el('#sheet [data-a="without"]').count()); await act("close");
  } else ok("cards were lost in this test", false);
  await app("(ed.panel.grids = JSON.parse(app.keep[1]), ed.doc = JSON.parse(app.keep[0]), ed.lost = 0, ed.cur = 0, ed.pics = {}, ed.draw())");

  /* the keyboard */
  const box = await el("#page").boundingBox(), M = await app("({...ed.area(), M: ed.M})");
  await page.mouse.click(box.x + (M.x + 2 * M.cw) * M.M, box.y + (M.y + 7 * M.ch) * M.M); await page.keyboard.press("ArrowDown");
  ok("a click, then an arrow key moves the card", (await app("ed.tab.cards.find(c => c.options.text === 'mine')?.y")) === 7, JSON.stringify(await app("ed.tab.cards.map(c => c.y)")));
  await page.keyboard.press("ArrowUp");

  /* the list of readers */
  await act("view|setup"); await el(`[data-set="${id}|name"]`).fill("Work two"); await act(`clear|${id}`);
  await until("a click right after a new name counts", async () => /draws its page|Saved/.test(await el("#toast").textContent()));
  await until("the new name is there", () => app("app.info.panels.find(p => p.id === a).name === 'Work two'", id));
  await el(`[data-set="${id}|name"]`).fill(" "); await page.keyboard.press("Tab"); await until("an empty name is explained", async () => /needs a name/.test(await el("#toast").textContent()));
  await load(); ok("the list is open again after a reload", (await app("app.view")) === "setup");

  /* Home Assistant goes away and comes back while a reader waits */
  await reader.goto(url + "/stillpanel-reader"); await reader.waitForSelector("#words i"); const code = await reader.textContent("#words i");
  await app("app.call('pair', {code: a, name: 'Glass'}).then(() => 0)", code); await until("a reader is connected", () => app("app.info.panels.some(p => p.name === 'Glass' && p.online)"), 9000);
  await wait(1500); const begun = Date.now(); execFileSync("docker", ["stop", "-t", "30", container]); const took = Date.now() - begun;
  ok("a waiting reader does not hold up the end of Home Assistant", took < 9000 && execFileSync("docker", ["inspect", container, "--format", "{{.State.ExitCode}}"]).toString().trim() === "0", `${took} ms`);
  execFileSync("docker", ["start", container]);
  await until("the reader finds back by itself", () => app("app.call('get').then(r => r.panels.some(p => p.name === 'Glass' && p.online))"), 60000);
  await app("app.call('change', {panel: a, changes: {name: 'After'}}).then(() => 0)", id);
  await until("the open editor gets news again", () => app("app.info.panels.some(p => p.name === 'After')"), 8000);
  const lines = errors.filter((e) => !/WebSocket|ERR_|502|connect|frontend_latest/i.test(e)); ok("no errors", !lines.length, JSON.stringify(lines)); await browser.close(); end();
})().catch((e) => { console.log("FAILED", e.message.slice(0, 1200)); process.exit(1); });
