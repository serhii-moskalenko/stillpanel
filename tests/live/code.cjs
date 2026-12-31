/* A dashboard as YAML: the text beside its picture, mistakes with their lines, a card of code, the tree of pages, long names, files with code. */
const { ok, end, open, url, out } = require("./lib.cjs"), path = require("path"), fs = require("fs");
const YAML = `name: By hand
vars:
  lamp: light.bed_light
shared: |
  {% macro head(words) %}{{ text(24, 10, 600, 90, words, 48) }}{% endmacro %}
tabs:
  - id: home
    name: Home
    icon: home
    full: true
    code: |
      {{ head('First') }}
      {{ button(24, 120, 400, 100, go('deep', what='yes'), 'Deeper', 'star') }}
      {{ button(24, 240, 400, 100, call('light.toggle', lamp), 'Lamp', 'bulb' if false else 'bed', on=is_state(lamp, 'on')) }}
      {{ button(24, 360, 400, 100, open('sure'), 'Sure?') }}
    pages:
      - id: deep
        name: Deep
        vars: {what: ''}
        code: |
          {{ head('Second ' ~ what) }}
          {{ button(24, 120, 400, 100, back(), 'Back') }}
  - id: cards
    name: Cards
    icon: bed
    cards:
      - kind: light
        at: [0, 0, 12, 3]
        entities: [light.bed_light]
      - kind: code
        at: [0, 4, 6, 4]
        code: "{{ box(2, 2, w - 4, h - 4) }}{{ text(20, 0, w - 40, h, 'Own', 40) }}"
windows:
  - id: sure
    name: Sure
    code: |
      {{ box(80, 300, 598, 300, 30, 6, 'black') }}
      {{ button(120, 420, 300, 100, close(), 'No') }}
`;
(async () => {
  const { browser, page, errors } = await open();
  await page.goto(url + "/stillpanel"); await page.waitForFunction(() => document.querySelector("home-assistant")?.hass?.callWS, null, { timeout: 60000 });
  await page.waitForTimeout(1500);
  const app = (code, arg) => page.evaluate(([code, arg]) => {
    const find = (root) => { for (const el of root.querySelectorAll("*")) { if (el.localName === "stillpanel-app") return el; const inner = el.shadowRoot && find(el.shadowRoot); if (inner) return inner; } return null; };
    const app = find(document), ed = app?.editor; return new Function("app", "ed", "arg", "return " + code)(app, ed, arg);
  }, [code, arg]);
  const el = (s) => page.locator("stillpanel-app").locator(s), act = (a) => el(`[data-a="${a}"]:visible`).first().click();
  const wait = (ms) => page.waitForTimeout(ms), until = async (what, test) => { for (let i = 0; i < 80; i++) { if (await test()) return ok(what, true); await wait(100); } ok(what, false); };
  const shot = (n) => page.screenshot({ path: path.join(out, `code-${n}.png`) }), saved = () => app("!ed.dirty()"), toast = () => app("app.shadowRoot.querySelector('#toast').textContent");
  const reader = (name) => app(`app.call("package", { host: "192.168.1.10", name: arg, model: "623" }).then((a) => { app.replace(a.panel); return a.panel.id; })`, name);
  const a = await reader("Coder"), b = await reader("Other");
  await app("(app.edit(arg), 0)", a); await wait(300);

  /* the text and its picture */
  await act("mode|code"); await el("#y-text").waitFor(); ok("the present dashboard is there as YAML", /^stillpanel: 1\n/.test(await el("#y-text").inputValue()));
  ok("only looking changes nothing", await saved());
  const type = async (text) => { await el("#y-text").fill(text); };
  await type(YAML); ok("typed text is not saved", !(await saved()));
  await until("the text is taken over", () => app("!ed.code.changed && ed.doc.tabs.length === 4 && !ed.doc.tabs[2].under && ed.doc.tabs[2].hidden && ed.doc.tabs[3].window"));
  await until("with its picture", () => el("#y-pic img").count()); await wait(400); await shot("1-code");
  ok("the pages stand in a tree to jump to", (await el("#y-page option").allTextContents()).map((t) => t.trim()).join() === "Home,Deep,Sure (window),Cards");
  await el("#y-page").selectOption("deep"); await wait(400); ok("a page can be jumped to, and is in the picture", (await app("ed.tab.id")) === "deep" && /Deep/.test(await el("#y-of").textContent()) && await app("(() => { const t = app.shadowRoot.querySelector('#y-text'); return t.value.slice(t.selectionStart).startsWith('      - id: deep'); })()"));
  await app("(() => { const t = app.shadowRoot.querySelector('#y-text'), i = t.value.indexOf('box(80'); t.setSelectionRange(i, i); t.dispatchEvent(new Event('click')); })()"); await until("the picture follows the cursor, to a window too", async () => /Sure, a window/.test(await el("#y-of").textContent())); await wait(300); await shot("2-window");

  /* mistakes */
  const say = () => el("#y-say").textContent(), line = (part, text = YAML) => text.slice(0, text.indexOf(part)).split("\n").length;
  let bad = YAML.replace("{{ button(24, 120, 400, 100, back()", "{{ button(24, 120, 400, 100, bakc()");
  await type(bad); await until("a wrong name does not stop the text", () => app("!ed.code.changed")); await el("#y-page").selectOption("deep"); await until("it is told with the picture of the page", async () => /bakc/.test(await say()));
  ok("and its line in the whole text", (await el('[data-a^="yline|"]').textContent()) === `Go to line ${line("bakc", bad)}`, await say()); await shot("3-mistake");
  bad = YAML.replace("{{ head('Second ' ~ what) }}", "{{ head('Second ' ~ }}"); await type(bad); await until("a broken template is not taken over", async () => (await app("ed.code.changed && !!ed.code.error")));
  ok("and has its line", (await el('[data-a^="yline|"]').textContent()) === `Go to line ${line("head('Second", bad)}`, await say()); await act(`yline|${line("head('Second", bad)}`); ok("the line is selected", /Second/.test(await app("(() => { const t = app.shadowRoot.querySelector('#y-text'); return t.value.slice(t.selectionStart, t.selectionEnd); })()")));
  bad = YAML.replace("  - id: cards", "  - id: cards\n   name: x"); await type(bad); await until("broken YAML has its line", async () => /^Line \d+/.test(await say())); ok("with a way there", (await el('[data-a^="yline|"]').count()) === 1);
  await type(YAML.replace("kind: light", "kind: lihgt")); await until("an unknown card is told with the known ones", async () => /lihgt.*Known are/.test(await say()));
  await act("save"); await wait(300); ok("a mistake is not saved", /mistake/.test(await toast()) && !(await saved()));
  await act("mode|edit"); await wait(300); ok("nor thrown away without a question", (await app("ed.pick?.s")) === "ybad"); await shot("4-leave"); await act("close"); ok("the text is still there", /lihgt/.test(await el("#y-text").inputValue()));
  await page.reload(); await page.waitForTimeout(3500); await until("it is there after the page was closed", async () => (await el("#y-text").count()) && /lihgt/.test(await el("#y-text").inputValue()));
  await type(YAML); await until("corrected", () => app("!ed.code.changed && !ed.code.error")); await act("save"); await until("saved, with the name of the text", async () => (await saved()) && (await app("ed.panel.title")) === "By hand"); ok("the cursor stays in the same text", (await el("#y-text").inputValue()) === YAML);

  /* edit: the tree, the picture of a page of code, the card */
  await act("mode|edit"); await wait(700); await shot("5-edit");
  const rows = await el("#tabs .tr").evaluateAll((all) => all.map((r) => r.style.getPropertyValue("--deep").trim() + r.querySelector(".lab").textContent)); ok("pages stand under their tab", rows.join() === "0Home,1Deep,1Sure,0Cards", rows.join());
  await act("tab|0"); await until("a page of code is shown as on the reader", () => app("(() => { const i = app.shadowRoot.querySelector('#page .whole'); return i && !i.hidden && i.naturalWidth > 700; })()"));
  await app("(ed.start('text', null), ed.draw())"); ok("cards do not go on a page of code", /written as code/.test(await toast()) && (await app("ed.tab.cards.length")) === 0);
  await act("tab|2"); await wait(200); ok("a page tells what opens it", (await el("#side").getByText("Home", { exact: true }).count()) > 0); await shot("6-page-side");
  await act("tab|1"); await until("the picture of the card of code", () => app("(() => { const c = ed.tab.cards.find(c => c.kind === 'code'); return ed.pics[c.id]?.look === ed.look(c); })()"));
  await app("(ed.sel = ed.tab.cards.find(c => c.kind === 'code').id, ed.draw())"); await el("#f-code").fill("{{ text(0, 0, w, h, nope) }}"); await until("its mistake stands under its code", async () => /nope/.test(await el("#flaw").textContent())); await shot("7-card");
  await el("#f-code").fill("{{ text(0, 0, w, h, 'Mine', 40) }}"); await until("and goes when it is right", async () => (await el("#flaw").textContent()) === "");
  await app("(ed.start('code', null), ed.draw())"); ok("a new card of code begins with something to see", /now\(\)/.test(await app("ed.chosen.options.code"))); await act("undo");
  await act("tab|0"); await act("newpage|home"); await wait(200); ok("a page is added under its tab", await app("ed.tab.under === 'home' && ed.tab.hidden")); await act("undo");
  await act("newtab"); await wait(200); await act("tocode"); await el("#y-text").waitFor(); await until("an empty page can be written as code", () => app("ed.mode === 'code' && ed.tab.code?.includes('Touch me') && ed.code.text?.includes('Touch me')")); await act("mode|edit"); await until("back to the cards", () => app("ed.mode === 'edit'")); await act("undo"); await act("undo"); await wait(100);

  /* try it */
  await act("tab|0"); await act("mode|try"); await until("the trial begins", () => app("!!ed.trial"));
  const touch = async (x, y) => { const box = await el("#page").boundingBox(); await page.mouse.click(box.x + x / 758 * box.width, box.y + y / 1024 * box.height); await wait(700); };
  await touch(100, 160); ok("a touch opens the page of code", (await app("ed.trial.tab")) === 2); await touch(100, 160); ok("and back", (await app("ed.trial.tab")) === 0);
  const before = await app("ed.trial.image"); await touch(100, 290); ok("a lamp switches only here", (await app("ed.trial.image")) !== before && (await app("app._hass.states['light.bed_light'].state")) === "off" || (await app("app._hass.states['light.bed_light'].state")) === "on"); await touch(100, 400); ok("a window opens", (await app("ed.trial.window")) === "sure"); await shot("8-try"); await touch(200, 470); ok("and closes", (await app("ed.trial.window")) === ""); await act("mode|edit");
  while (await app("ed.dirty() && ed.hist.length")) { await act("undo"); await wait(50); }

  /* notes, names, Undo after a save, and work that must not be lost */
  await act("mode|code"); await el("#y-text").waitFor(); await type("# my note\n" + YAML); await until("a note alone can be saved", () => app("!ed.code.changed && ed.dirty()")); await act("save"); await until("it is", saved); await act("mode|edit"); await wait(200); await act("mode|code"); await until("and is still there", async () => /^# my note\n/.test(await el("#y-text").inputValue().catch(() => "")));
  await app("ed.boards({ do: 'name', board: ed.panel.board, name: 'New name' }).then(() => (ed.draw(), 0))"); await until("a new name comes into the text", async () => /name: "New name"/.test(await el("#y-text").inputValue())); await type((await el("#y-text").inputValue()).replace("'First'", "'Uno'")); await act("save"); await until("saved after renaming", saved); ok("and is not taken back", (await app("ed.panel.title")) === "New name");
  await type((await el("#y-text").inputValue()).replace('"New name"', "By hand")); await until("only the name changed", () => app("!ed.code.changed && ed.dirty()")); await act("save"); await until("the name of the text counts", async () => (await saved()) && (await app("ed.panel.title")) === "By hand");
  const good = await el("#y-text").inputValue(); await type(good.replace("'Uno'", "'Dos'")); await until("another change after the save", () => app("!ed.code.changed && ed.dirty()")); await act("mode|edit"); await until("in Edit", () => app("ed.mode === 'edit'")); await act("undo"); await wait(100); ok("Undo works after a save too", await saved());
  await act("mode|code"); await until("the text again", async () => /'Uno'/.test(await el("#y-text").inputValue().catch(() => ""))); await type(good.replace("'Uno'", "'Uno'(")); await until("a mistake", () => app("!!ed.code.error")); await type(good); await until("taken back", () => app("!ed.code.error && !ed.code.changed")); ok("leaves no draft", (await app("localStorage.getItem(ed.draftKey())")) === null);
  await app("Promise.all([ed.save(), ed.save()])"); await type(good.replace("'Uno'", "'Tres'")); await app("Promise.all([ed.save(), ed.save()]).then(() => 0)"); ok("two saves at once are one", (await saved()) && !/mistake/.test(await toast()), await toast()); await act("mode|edit"); await wait(200);

  /* files with code */
  await act("boards"); await wait(100); const [down] = await Promise.all([page.waitForEvent("download"), act("bsave")]), file = path.join(out, "coded.yaml"); await down.saveAs(file); const text = fs.readFileSync(file, "utf8");
  ok("a file with code is readable, with the names of its devices", /\n +code: \|\n/.test(text) && /names:\n  light\.bed_light: Bed Light/.test(text) && !/light\.toggle:/.test(text), text.slice(-400));
  fs.writeFileSync(file, text.replaceAll("light.bed_light", "light.far_lamp").replaceAll("Bed Light", "Unknown lamp"));
  await app("(app.edit(arg), 0)", b); await wait(300); await act("boards"); const [choose] = await Promise.all([page.waitForEvent("filechooser"), act("bopen")]); await choose.setFiles(file); await until("code in a file is told before it runs", async () => (await app("ed.pick?.s")) === "trust"); await shot("9-trust"); await act("trust"); await wait(300);
  ok("devices in the code are asked for", (await app("ed.pick?.s")) === "match" && (await app("ed.pick.lost.join()")) === "light.far_lamp", await app("ed.pick?.lost?.join()")); await act("match|light.far_lamp"); await wait(100); await act("swap|light.ceiling_lights"); await act("pour");
  await until("and put into the code", async () => (await app("ed.doc.code?.vars?.lamp")) === "light.ceiling_lights" && (await saved()));

  await app("(ed.opened({ name: 'Third', doc: { tabs: [{ id: 'q', name: 'Q', icon: 'home', cards: [] }], bar: 'bottom', labels: 'both', position: 'up' }, names: {}, rooms: {} }), 0)"); await until("a dashboard of code is not taken for an empty one", async () => (await app("ed.panel.boards.length")) === 2 && (await app("ed.panel.title")) === "Third"); await act("places|4"); await wait(200); await act("mode|code"); await el("#y-text").waitFor(); await type((await el("#y-text").inputValue()).replace("name: Q", "name: Quiet")); await until("empty places can be written as code", () => app("!ed.code.changed && ed.tab.name === 'Quiet' && ed.tab.cards.length === 8")); await act("save"); await until("and saved", saved); await app("(app.edit(arg, ed.panel.boards[0].id), 0)", b); await wait(300);

  /* the guide */
  await act("mode|code"); await el("#y-text").waitFor(); await act("yguide"); await wait(300); ok("the guide is there", (await el(".md table").count()) >= 3 && /remember/.test(await el(".md").textContent())); await shot("10-guide"); await act("close");
  await act("yai"); await wait(100); await shot("11-ai"); const prompt = await app("ed.code.prompt()"); ok("the text for an AI has guide, screen, devices and dashboard", /## Drawing/.test(prompt) && /758 by 1024 pixels/.test(prompt) && /light\.bed_light \| Bed Light \|/.test(prompt) && /id: deep/.test(prompt) && !/ICONS\n/.test(prompt)); await act("ycopy"); await wait(400); ok("and is copied", /Copied/.test(await toast()), await toast()); await act("close");

  /* a phone, and long names */
  await page.setViewportSize({ width: 390, height: 800 }); await wait(300); await shot("12-phone-code"); ok("the code fits a phone", await app("app.shadowRoot.querySelector('#yaml').scrollWidth <= app.shadowRoot.querySelector('#yaml').clientWidth + 1"));
  await act("mode|edit"); await wait(300); const long = "automation.playroom_wall_button_double_click_night_light_blueprint";
  await app("(ed.cur = 1 + ed.doc.tabs.findIndex((t) => t.id === 'sure') , ed.cur = ed.doc.tabs.findIndex((t) => t.id === 'cards'), ed.start('room', { x: 0, y: 9, w: 12, h: 4 }), ed.finish('room', ['light.bed_light'], { run_dim: arg, run_bright: arg }), ed.draw())", long); await wait(400);
  const fits = await app("[...app.shadowRoot.querySelectorAll('#side [data-a^=\"runs|run_\"]')].map((b) => { const r = b.getBoundingClientRect(), s = app.shadowRoot.querySelector('#side').getBoundingClientRect(), l = b.querySelector('.lab'), t = l.getBoundingClientRect(); return [r.right <= s.right - 8 && t.right <= r.right && t.left >= r.left, l.textContent, l.classList.contains('long')]; })");
  ok("a long name stays in its button, whole, and passes by", fits.length === 3 && fits.every((f) => f[0]) && fits[0][1] === long && fits[0][2], JSON.stringify(fits)); await el('[data-a="runs|run_dim"]').scrollIntoViewIfNeeded(); await shot("13-phone-names");
  await app("app.shadowRoot.querySelector('#tabs').scrollIntoView()"); await wait(100); await shot("14-phone-tree");
  for (const id of [a, b]) await app("app.call('remove', { panel: arg })", id);
  ok("no errors", !errors.length, errors.join(" | ")); await browser.close(); end();
})().catch((e) => { console.log("STOPPED", e.message.slice(0, 600)); process.exit(1); });
