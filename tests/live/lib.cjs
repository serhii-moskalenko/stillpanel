/* Opens the test Home Assistant in a browser, signed in. */
const fs = require("fs"), path = require("path");
const { chromium } = require(process.env.PLAYWRIGHT || "playwright");
const folder = process.argv[2], out = path.join(folder, "shots");
fs.mkdirSync(out, { recursive: true });
const token = JSON.parse(fs.readFileSync(path.join(folder, "token")));
let good = 0; const bad = [];
exports.ok = (what, is, more = "") => { if (is) good++; else { bad.push(what); console.log("BAD ", what, more); } };
exports.end = () => { console.log(`${good} ok, ${bad.length} bad`); process.exitCode = bad.length ? 1 : 0; };
exports.url = token.url; exports.container = `stillpanel-test-${new URL(token.url).port}`; exports.out = out;
exports.open = async (size = { width: 1440, height: 900 }, more = {}) => {
  const browser = await chromium.launch({ channel: "chrome" });
  const context = await browser.newContext({ viewport: size, ...more });
  await context.addInitScript((t) => { if (location.pathname !== "/stillpanel-reader") localStorage.setItem("hassTokens", JSON.stringify(t)); }, { hassUrl: token.url, clientId: token.client, access_token: token.access_token, refresh_token: token.refresh_token, expires_in: token.expires_in, token_type: "Bearer", expires: Date.now() + 1000 * token.expires_in });
  context.setDefaultTimeout(8000);
  const page = await context.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && /stillpanel/i.test(m.text() + m.location().url)) errors.push(m.text()); });
  return { browser, context, page, errors };
};
