/* Pictures of the editor and the readers with a filled page, for docs/images. Needs a fresh test Home Assistant; leaves no reader behind unless KEEP is set. */
const fs = require("fs"), { open, ok, end, url, out } = require("./lib.cjs"), { connect, keyOf } = require("./reader.cjs");
const APP = "stillpanel-app ";
(async () => {
  const { browser, page, errors } = await open({ width: 1440, height: 940 });
  const el = (s) => page.locator(APP + s), act = (a) => el(`[data-a="${a}"]`).first().click(), wait = (ms) => page.waitForTimeout(ms);
  const app = (run) => page.evaluate((r) => { const find = (n) => { for (const x of n.querySelectorAll("*")) { if (x.localName === "stillpanel-app") return x; const y = x.shadowRoot && find(x.shadowRoot); if (y) return y; } }; window.__app ??= find(document); return new Function("app", "ed", "return " + r)(window.__app, window.__app.editor); }, run);
  await page.goto(url + "/"); await page.waitForFunction(() => document.querySelector("home-assistant")?.hass?.callWS, null, { timeout: 60000 });
  await page.evaluate((zone) => document.querySelector("home-assistant").hass.callWS({ type: "config/core/update", time_zone: zone }), Intl.DateTimeFormat().resolvedOptions().timeZone);
  await page.goto(url + "/stillpanel"); await page.waitForSelector(APP + `[data-a="view|setup"]`, { timeout: 60000 }); await wait(600); await act("view|setup");
  await act("add"); await el("#s-model").selectOption("623"); await el("#s-host").fill("192.168.1.10"); await wait(300);
  await page.screenshot({ path: out + "/shot-add.png" });
  const [file] = await Promise.all([page.waitForEvent("download"), act("package")]); const id = await app("app.info.panels.at(-1).id"), reader = connect(url, id, keyOf(fs.readFileSync(await file.path())));
  await el(`#sheet [data-a="edit|${id}"]`).click(); await page.waitForSelector(APP + "#page .start");
  await act("templates"); await page.waitForSelector(APP + ".ex img"); await wait(500); await page.screenshot({ path: out + "/shot-templates.png" }); await act("template|0");
  await app(`(() => { const all = ed.doc.tabs.flatMap(t => t.cards), set = (k, i, e, o) => { const c = all.filter(c => c.kind === k)[i]; if (c) { c.entities = e; Object.assign(c.options, o || {}); } };
    set("light", 0, ["light.ceiling_lights"]); set("light", 1, ["light.kitchen_lights"]); set("weather", 0, ["weather.demo_weather_south"]); set("weather", 1, ["weather.demo_weather_south"]); set("status", 0, ["lock.front_door"]);
    set("agenda", 0, ["calendar.calendar_1"]); set("list", 0, ["todo.shopping"]); set("graph", 0, ["sensor.outside_temperature"]); set("sensor", 0, ["sensor.outside_temperature"]); set("sensor", 1, ["sensor.outside_humidity"]); set("action", 0, ["button.push"]); set("action", 1, ["button.push"]); ed.cur = 0; ed.draw(); })()`);
  await wait(900); await act("save"); await wait(5000);
  await app(`(ed.sel = ed.tab.cards.find(c => c.kind === "light").id, ed.draw())`); await wait(700); await page.screenshot({ path: out + "/shot-editor.png" });
  await reader.wait(1500); reader.save(out + "/shot-reader.png");
  await act("mode|try"); await wait(900); await page.screenshot({ path: out + "/shot-try.png" }); await act("mode|edit");
  await act("view|setup"); await wait(1200); await page.screenshot({ path: out + "/shot-readers.png" });
  ok("no errors", !errors.length, JSON.stringify(errors));
  if (!process.env.KEEP) await app(`app.call("remove", { panel: ed.panel.id })`); reader.stop(); await browser.close(); end();
})().catch((e) => { console.log("FAILED", e.message.slice(0, 900)); process.exit(1); });
