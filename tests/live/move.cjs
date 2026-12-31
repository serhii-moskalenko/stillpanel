/* Cards change their places: others make room, on the page and in a section, by mouse, by touch and by the keyboard; the delete button on a card; own widgets of a dashboard with exact places and their own menu. */
const { ok, end, open, url, out } = require("./lib.cjs"), path = require("path");
const YAML = `stillpanel: 1
name: Widgets
vars: {room: attic}
shared: |
  {% macro frame(words) %}{{ box(0, 0, w, h, 20) }}{{ text(20, 0, w - 40, h, words, 40) }}{% endmacro %}
menu: |
  {{ box(0, 912, 758, 112, 0, 0, 'black', 'black') }}
  {{ text(40, 912, 300, 112, 'Own menu', 40, color='white') }}{{ tap(400, 912, 300, 112, go('second')) }}
widgets:
  words:
    name: Words
    icon: star
    hint: Says something
    size: [6, 3]
    least: [2, 2]
    fields:
      says: {name: Says, default: Hello}
      loud: {name: Loud, type: switch}
      how: {name: How, type: choice, options: {soft: Softly, hard: Loudly}}
      lamp: {name: Lamp, type: entity, domains: [light]}
      opens: {name: Opens, type: page}
    code: |
      {{ frame(says | upper if loud else says) }}{% if opens %}{{ tap(0, 0, w, h, go(opens)) }}{% endif %}
tabs:
  - id: home
    name: Home
    icon: home
    cards:
      - widget: words
        at: [0, 0, 12, 4]
        exact: [20, 10, 718, 230]
        with: {says: One}
      - widget: words
        at: [0, 4, 12, 4]
        exact: [20, 250, 718, 230]
        with: {says: Two, opens: second}
  - id: second
    name: Second
    icon: star
    cards: []
`;
(async () => {
  const { browser, page, errors } = await open();
  const start = async (page) => {
    await page.goto(url + "/stillpanel"); await page.waitForFunction(() => document.querySelector("home-assistant")?.hass?.callWS, null, { timeout: 60000 }); await page.waitForTimeout(1500);
    const app = (code, arg) => page.evaluate(([code, arg]) => {
      const find = (root) => { for (const el of root.querySelectorAll("*")) { if (el.localName === "stillpanel-app") return el; const inner = el.shadowRoot && find(el.shadowRoot); if (inner) return inner; } return null; };
      const app = find(document), ed = app?.editor; return new Function("app", "ed", "arg", "return " + code)(app, ed, arg);
    }, [code, arg]);
    const el = (s) => page.locator("stillpanel-app").locator(s), wait = (ms) => page.waitForTimeout(ms);
    const T = {
      app, el, wait, act: (a) => el(`[data-a="${a}"]:visible`).first().click(),
      put: (cards) => app(`(ed.tab.cards = arg.map(([id, x, y, w, h, kind]) => ({ id, kind: kind || "tile", x, y, w, h, entities: kind ? [] : ["light.bed_light"], options: kind ? {} : { name: id } })), ed.sel = null, ed.hist = [], ed.draw(), 0)`, cards),
      where: () => app(`[...ed.tab.cards].sort((a, b) => a.y - b.y || a.x - b.x).map((c) => c.id + c.x + "," + c.y).join(" ")`),
      square: async (x, y) => { const b = await el("#page").boundingBox(), g = await app("({ a: ed.area(), M: ed.M })"); return [b.x + (g.a.x + (x + 0.5) * g.a.cw) * g.M, b.y + (g.a.y + (y + 0.5) * g.a.ch) * g.M]; },
      drag: async (id, from, to, look) => { const a = await T.square(...from), b = await T.square(...to); await page.mouse.move(...a); await page.mouse.down(); for (let i = 1; i <= 12; i++) { await page.mouse.move(a[0] + ((b[0] - a[0]) * i) / 12, a[1] + ((b[1] - a[1]) * i) / 12); await wait(12); } if (look) await look(); await page.mouse.up(); await wait(120); },
      shot: (n) => page.screenshot({ path: path.join(out, `move-${n}.png`) }),
      is: async (what, want) => { const got = await T.where(); ok(what, got === want, `${got}, wanted ${want}`); },
    };
    return T;
  };
  const m = await start(page), { app, el, wait, act, put, drag, is, shot } = m;
  const id = await app(`app.call("package", { host: "192.168.1.10", name: "Mover", model: "623" }).then((a) => { app.replace(a.panel); return a.panel.id; })`);
  await app("(app.edit(arg), 0)", id); await wait(400);

  /* others make room */
  const wide = [["A", 0, 0, 12, 4], ["B", 0, 4, 12, 4]];
  await put(wide); await wait(700);
  await drag("B", [5, 6], [5, 1], async () => { await wait(250); await shot("wide"); ok("a ghost shows the new place", await el("#page .ghost").count() === 1 && !(await el("#page .ghost.bad").count())); ok("the other card has already made room", await app("ed.card('A').y") === 4); });
  await is("a wide card on the one above it: that one goes down", "B0,0 A0,4");
  await act("undo"); await is("undo brings both back", "A0,0 B0,4"); await act("redo"); await is("and redo", "B0,0 A0,4");
  await drag("B", [5, 1], [5, 6]); await is("the upper one down: the other closes up", "A0,0 B0,4");
  const small = [["A", 0, 0, 3, 3], ["B", 3, 0, 3, 3], ["C", 6, 0, 3, 3], ["D", 9, 0, 3, 3], ["Z", 0, 8, 3, 3]];
  await put(small); await drag("Z", [1, 9], [1, 1]); await is("small ones go to the right, the last one down", "Z0,0 A3,0 B6,0 C9,0 D9,3");
  await put(small.slice(0, 4)); await drag("D", [10, 1], [1, 1]); await is("the last to the front", "D0,0 A3,0 B6,0 C9,0");
  await put([["A", 0, 0, 12, 16]]); await drag("A", [5, 5], [7, 9]); await is("a card as large as the page stays", "A0,0"); ok("and nothing was changed", await app("ed.hist.length") === 0);
  await put([["S", 0, 0, 12, 8, "section"], ["A", 0, 2, 6, 3], ["B", 6, 2, 6, 3], ["W", 0, 8, 12, 4]]);
  await drag("B", [8, 3], [2, 3]); await is("cards of a section change places in it", "S0,0 B0,2 A6,2 W0,8");
  await put([["S", 0, 0, 12, 8, "section"], ["A", 0, 2, 6, 3], ["B", 6, 2, 6, 3], ["W", 0, 8, 12, 4]]); await app("(ed.card('S').options.title = 'Room', ed.draw(), 0)");
  await drag("W", [5, 9], [5, 0]); await is("a card before a section: it goes down with its cards", "W0,0 S0,4 A0,6 B6,6");

  /* keys and size */
  await put(wide); await app("(ed.sel = 'B', ed.draw(), 0)"); await el("#page").focus(); await page.keyboard.press("ArrowUp"); await wait(150);
  ok("an arrow key moves a card past the next one", /^B0,0 A/.test(await m.where()), await m.where());
  await put([["A", 0, 0, 6, 4], ["B", 6, 0, 6, 4]]); await app("(ed.sel = 'A', ed.draw(), 0)");
  const grip = await el(".grip").boundingBox(), to = await m.square(11, 3);
  await page.mouse.move(grip.x + 17, grip.y + 17); await page.mouse.down(); await page.mouse.move(to[0] - 60, to[1], { steps: 6 }); await page.mouse.move(to[0] + 10, to[1], { steps: 4 }); await page.mouse.up(); await wait(120);
  ok("a card that grows pushes the next one away", /^A0,0 B\d,4/.test(await m.where()) && await app("ed.card('A').w") >= 11, await m.where());

  /* the button on the card */
  await put(small); await wait(700); const rm = (one) => el(`[data-a="rm|${one}"]`), seen = (one) => rm(one).evaluate((b) => getComputedStyle(b).opacity > 0.9 && getComputedStyle(b).pointerEvents === "auto");
  await page.mouse.move(5, 5); ok("no button before a card is touched", !(await seen("B")));
  await page.mouse.click(...(await m.square(4, 1))); await page.mouse.move(5, 5); await wait(150); ok("a touched card shows its delete button", await seen("B") && !(await seen("A"))); await shot("delete");
  const b = await rm("B").boundingBox(), c = await el('.it[data-id="B"]').boundingBox(); ok("it is in the corner of the card", b.x > c.x + c.width / 2 && b.y < c.y + c.height / 2 && b.x + b.width <= c.x + c.width + 1 && b.y >= c.y - 1);
  await rm("B").click(); await wait(120); await is("it deletes that card", "A0,0 C6,0 D9,0 Z0,8"); await act("undo"); await is("undo brings it back", "A0,0 B3,0 C6,0 D9,0 Z0,8");
  await page.mouse.move(...(await m.square(10, 1))); await wait(150); ok("the mouse over a card shows it too", await seen("D")); await rm("D").click(); await wait(120); await is("without a tap before", "A0,0 B3,0 C6,0 Z0,8");

  /* from the library on a card */
  await put(wide); const lib = el('[data-drag="clock"]').first(); await lib.scrollIntoViewIfNeeded(); const l = await lib.boundingBox(), t = await m.square(2, 1);
  await page.mouse.move(l.x + 20, l.y + 20); await page.mouse.down(); await page.mouse.move(t[0], t[1], { steps: 8 }); await wait(200); await shot("library"); await page.mouse.up(); await wait(200);
  ok("a card from the library makes its room", await app("ed.tab.cards.some((c) => c.kind === 'clock' && c.y < 4) && ed.card('A').y >= 2"), await m.where());

  /* widgets of the dashboard */
  await act("mode|code"); await el("#y-text").waitFor(); await wait(400); await el("#y-text").fill(YAML); await wait(1800); ok("the text with widgets is taken", !(await el("#y-said, .err").allTextContents()).join("").trim(), (await el("#y-said, .err").allTextContents()).join("|"));
  await act("mode|edit"); await wait(1200); await shot("widgets");
  const place = () => app("ed.spot(ed.tab.cards[0])"), first = await place(), k = await app("ed.grid.width / 758"); ok("a widget hangs at its exact place", Math.abs(first.x - 20 * k) < 0.01 && Math.abs(first.w - 718 * k) < 0.01, JSON.stringify(first));
  ok("the menu is a picture", await el("#page .tb img").evaluate((i) => i.naturalWidth > 300)); ok("the pages are told apart", /Second/.test(await el("#tabs").textContent()));
  await page.mouse.click(...(await m.square(5, 1))); await wait(200); const side = await el("#side").textContent(); ok("its fields are at the side", ["Says", "Loud", "How", "Lamp", "Opens"].every((w) => side.includes(w)), side.slice(0, 200));
  await el('[data-with="says"]').fill("Changed"); await el('[data-with="how"]').selectOption("hard"); await act("wset|loud|1"); await act("wdev|lamp"); await wait(300); await shot("field"); await act("device|light.bed_light"); await wait(200);
  if (await el('[data-a="devices"]:visible').count()) await act("devices"); await wait(300);
  ok("they are kept", JSON.stringify(await app("ed.tab.cards[0].options.with")) === JSON.stringify({ says: "Changed", how: "hard", loud: true, lamp: "light.bed_light" }), JSON.stringify(await app("ed.tab.cards[0].options.with")));
  ok("a page that a widget opens belongs to its page", await app("[...ed.doc.tabs].length") === 2 && await app("!!ed.tab.cards[0].options.exact"));
  await drag("", [5, 6], [5, 1]); ok("widgets change places as other cards", await app("ed.tab.cards.map((c) => c.options.with.says + c.y).sort().join()") === "Changed4,Two0", JSON.stringify(await app("ed.tab.cards")));
  ok("then the squares count", await app("ed.tab.cards.every((c) => !c.options.exact)")); await wait(700); await shot("widgets-moved");
  await act("undo"); ok("undo brings the exact places back", await app("ed.tab.cards.every((c) => c.options.exact)"));
  await app("(ed.sel = null, ed.draw(), 0)"); ok("the library has the widgets of the dashboard", await el('[data-a="lib|w:words"]').count() === 1);
  await act("lib|w:words"); await wait(900); ok("one more from the library", await app("ed.tab.cards.length === 3 && ed.tab.cards[2].options.widget === 'words' && ed.tab.cards[2].w === 6"), JSON.stringify(await app("ed.tab.cards[2]")));
  await act("save"); await wait(900); ok("saved", await app("!ed.dirty()")); await act("mode|code"); await el("#y-text").waitFor(); await wait(500); const text = await el("#y-text").inputValue(); ok("and in the text", (text.match(/- widget: words/g) || []).length === 3 && /menu: \|/.test(text) && /says: Changed/.test(text), text.slice(0, 1500));
  await el("#y-text").fill(text.replace("{{ frame(", "{{ framed(")); await wait(1800); const said = await el("#yaml").textContent(); ok("a mistake in a widget is told with its line", /line 1 of the widget “Words”/i.test(said), said.slice(-300)); await shot("mistake");
  await app("(ed.hist = [], 0)");

  /* on a phone */
  const context = await browser.newContext({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2, storageState: await page.context().storageState() }), phone = await context.newPage(); context.setDefaultTimeout(8000); phone.on("pageerror", (e) => errors.push("phone " + e.message));
  const p = await start(phone); await p.app("(app.edit(arg), 0)", id); await p.wait(600); await p.put(small); await p.wait(800);
  const cdp = await context.newCDPSession(phone), touch = (type, at) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: at ? [{ x: at[0], y: at[1] }] : [] });
  await el("body").count(); const seenThere = (one) => p.el(`[data-a="rm|${one}"]`).evaluate((b) => getComputedStyle(b).opacity > 0.9);
  await p.el("#page").scrollIntoViewIfNeeded(); let at = await p.square(10, 1); await phone.touchscreen.tap(...at); await p.wait(400); await p.shot("phone");
  at = await p.el('[data-a="rm|D"]').boundingBox(); await p.app("(ed.sel = null, ed.draw(), 0)"); await p.wait(400); await phone.touchscreen.tap(at.x + at.width / 2, at.y + at.height / 2); await p.wait(400); await p.is("a tap where the button is going to appear only selects", "A0,0 B3,0 C6,0 D9,0 Z0,8");
  ok("on a phone a tap shows the delete button", await seenThere("D") && !(await seenThere("A")));
  await p.app("ed.card('D') && ed.box.querySelector('#page').scrollIntoView({ block: 'center' })"); await p.wait(200); at = await p.square(10, 1); const goal = await p.square(1, 1);
  await touch("touchStart", at); for (let i = 1; i <= 10; i++) { await touch("touchMove", [at[0] + ((goal[0] - at[0]) * i) / 10, at[1] + ((goal[1] - at[1]) * i) / 10]); await p.wait(16); } await p.shot("phone-drag"); await touch("touchEnd"); await p.wait(300);
  await p.is("the selected card is dragged with a finger", "D0,0 A3,0 B6,0 C9,0 Z0,8");
  await p.el('[data-a="rm|D"]').tap(); await p.wait(200); await p.is("and deleted with one", "A3,0 B6,0 C9,0 Z0,8");
  ok("no errors", !errors.length, JSON.stringify(errors));
  await app(`app.call("remove", { panel: arg })`, id); await browser.close(); end();
})().catch((e) => { console.log("FAILED", e.message.slice(0, 900)); process.exit(1); });
