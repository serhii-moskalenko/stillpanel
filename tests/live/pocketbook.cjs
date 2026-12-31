/* A phone in dark colours makes a page with a finger; the real ARM app of a PocketBook then shows it and switches a lamp.
   Needs the test Home Assistant (start.sh) and the images of reader/pocketbook/build.sh. */
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const { open, ok, end, url, out, container } = require("./lib.cjs");
const APP = "stillpanel-app ", NAME = `Phone ${Date.now() % 10000}`, root = path.resolve(__dirname, "../..");
(async () => {
  const { browser, page, errors } = await open({ width: 390, height: 844 }, { hasTouch: true, isMobile: true, deviceScaleFactor: 2, colorScheme: "dark" });
  const el = (s) => page.locator(APP + s), act = (a) => el(`[data-a="${a}"]:visible`).first().tap();
  const app = (run, arg) => page.evaluate(([r, a]) => { const find = (n) => { for (const x of n.querySelectorAll("*")) { if (x.localName === "stillpanel-app") return x; const y = x.shadowRoot && find(x.shadowRoot); if (y) return y; } }; window.__app ??= find(document); return new Function("app", "ed", "a", "return " + r)(window.__app, window.__app.editor, a); }, [run, arg]);
  const state = (id) => page.evaluate((i) => document.querySelector("home-assistant").hass.states[i]?.state, id);
  const spot = async (x, y) => { const b = await el("#page").boundingBox(), a = await app("({...ed.area(), M: ed.M})"); return [b.x + (a.x + (x + 0.5) * a.cw) * a.M, b.y + (a.y + (y + 0.5) * a.ch) * a.M]; };
  const wide = async (what) => ok(`${what}: nothing is wider than the phone`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1) && await app("[...app.shadowRoot.querySelectorAll('button,input,select')].filter(e => e.offsetParent && !e.closest('.scroll')).every(e => { const r = e.getBoundingClientRect(); return r.right <= innerWidth + 2 && r.left >= -2; })"));
  const shot = (name) => page.screenshot({ path: `${out}/phone-${name}.png` });

  await page.goto(url + "/stillpanel");
  await page.waitForSelector(APP + '[data-a="view|setup"]', { timeout: 20000 }); await page.waitForTimeout(500); await act("view|setup");
  await shot("1"); await act("add"); await el("#s-model").selectOption("623");
  await el("#s-name").fill(NAME); const host = execFileSync("docker", ["inspect", container, "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"]).toString().trim();
  await el("#s-host").fill("homeassistant.local"); await wide("the sheet"); await shot("2");
  await act("package"); for (let i = 0; i < 40 && !(await el("#sheet .err").textContent()); i++) await page.waitForTimeout(100);
  ok("a name instead of a number is explained", /number/.test(await el(".err").textContent()), await el(".err").textContent());
  await el("#s-host").fill(host);
  const [file] = await Promise.all([page.waitForEvent("download"), act("package")]);
  const zip = path.join(out, "pocketbook.zip"); await file.saveAs(zip);
  await page.waitForTimeout(600); await shot("3"); await wide("the steps");
  await act("close"); await el('[data-a^="edit|"]:visible').last().tap();
  await page.waitForSelector(APP + "#page .start"); await shot("4"); await wide("the editor");

  /* a card with a finger: a square, a widget, a lamp */
  await page.waitForFunction(() => true); for (let i = 0; i < 40 && !(await app("ed.samples && Object.keys(ed.samples.kinds).length")); i++) await page.waitForTimeout(100);
  await page.touchscreen.tap(...await spot(1, 1)); await page.waitForSelector(APP + "#sheet .wg.big"); await shot("5"); await wide("the choice");
  await act("choose|light"); await page.waitForSelector(APP + '[data-a="device|light.ceiling_lights"]:visible');
  await shot("6"); await wide("the lamps"); await act("device|light.ceiling_lights"); await page.waitForTimeout(700); await shot("7");
  const card = await app("({...ed.tab.cards[0]})"); ok("the lamp stands on the page", card.kind === "light" && card.entities[0] === "light.ceiling_lights", JSON.stringify(card));
  if (await el('#sheet [data-a="close"]:visible').count()) await act("close");
  await act("save"); for (let i = 0; i < 40 && (await app("ed.panel.rev")) < 1; i++) await page.waitForTimeout(100);
  ok("it is saved", (await app("ed.panel.rev")) >= 1); await shot("8");

  /* the app itself, on the libraries of the reader */
  const before = await state("light.ceiling_lights"), files = path.join(out, "reader"); fs.rmSync(files, { recursive: true, force: true }); fs.mkdirSync(files);
  execFileSync("unzip", ["-q", zip, "-d", files]);
  const trial = await app("app.call('try', {panel: ed.panel.id, layout: ed.doc, tab: 0})"), area = trial.areas.filter((a) => a[6]);
  const [first, last] = [area[0], area[area.length - 1]], hit = (a) => `tap ${a[1] + (a[3] >> 1)} ${a[2] + (a[4] >> 1)}`;
  fs.writeFileSync(path.join(files, "script"), ["pump 20 50", "save /r/one", hit(before === "on" ? first : last), "pump 20 50", "save /r/two"].join("\n") + "\n");
  const log = execFileSync("docker", ["run", "--rm", "--init", "-v", `${root}/reader/pocketbook/.sdk:/s:ro`, "-v", `${files}:/r`, "-e", "PANEL_SCRIPT=/r/script", "stillpanel-build", "sh", "-c",
    "mkdir -p /mnt/ext1 && cp -r /r/applications /mnt/ext1/ && cd / && qemu-arm -L /s/FRSCSDK/arm-none-linux-gnueabi/sysroot -E LD_LIBRARY_PATH=/s/build/arm /mnt/ext1/applications/stillpanel/stillpanel.bin; python3 -c \"from PIL import Image; [Image.open('/r/'+n).save('/r/'+n+'.png') for n in ('one','two')]\"; cat /mnt/ext1/applications/stillpanel/log.dat"], { timeout: 90000 }).toString();
  fs.writeFileSync(path.join(files, "log"), log);
  ok("the app draws nothing outside the screen", !log.includes("OUTSIDE"));
  ok("the app got its page and pressed the button", /FullUpdate \([1-9]/.test(log) && /PartialUpdateBW/.test(log), log.slice(-900));
  await page.waitForTimeout(500); ok("the lamp was switched", (await state("light.ceiling_lights")) !== before, `${before} → ${await state("light.ceiling_lights")}`);
  const after = await app("app.call('preview', {panel: ed.panel.id})");
  fs.writeFileSync(path.join(files, "server.png"), Buffer.from(after.image.split(",")[1], "base64"));
  const far = execFileSync("docker", ["run", "--rm", "-v", `${files}:/r:ro`, "stillpanel-build", "python3", "-c", "from PIL import Image,ImageChops;a,b=(Image.open('/r/'+n).convert('L') for n in ('two.png','server.png'));d=ImageChops.difference(a,b);print(a.size==b.size, sum(d.histogram()[40:]))"]).toString().trim();
  ok("the screen shows what the server drew", /^True (\d{1,3})$/.test(far), far);
  await page.waitForTimeout(3500);
  const device = await app("app.info.panels.find(p => p.name === a).device", NAME);
  ok("the reader told its model", /623/.test(device.model), JSON.stringify(device));
  ok("no errors", !errors.length, JSON.stringify(errors)); await browser.close(); end();
})().catch((e) => { console.log("FAILED", e.message.slice(0, 1200)); process.exit(1); });
