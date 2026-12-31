/* A reader made of a few lines: it asks for its page like the app for PocketBook (PROTOCOL.md) and can be touched. */
const fs = require("fs"), zlib = require("zlib"), { execFileSync } = require("child_process");

/* The key stands only in the ZIP that belongs to the reader. */
exports.keyOf = (zip) => /^key = (\w+)$/m.exec(execFileSync("python3", ["-I", "-c", "import sys,io,zipfile;print(zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())).read('applications/stillpanel/stillpanel.cfg').decode())"], { input: zip }).toString())[1];

exports.connect = (url, panel, key, width = 758, height = 1024) => {
  let have = 0, pixels = Buffer.alloc(width * height, 255), areas = [], over = false, removed = false;
  const ask = async (more = {}) => {
    const r = await fetch(url + "/api/stillpanel/page", { method: "POST", body: JSON.stringify({ panel, key, format: "frame", have, width, height, model: "623", firmware: "W623.4.4.614", app: "0.2.0", battery: 87, charging: true, ...more }) });
    if (r.status === 410) return void (over = removed = true);
    if (!r.ok) throw new Error(`answer ${r.status}`);
    const all = Buffer.from(await r.arrayBuffer()), split = all.indexOf("\n\n"); let data = all.subarray(split + 2);
    for (const line of all.subarray(0, split).toString().split("\n")) {
      const [name, ...w] = line.split(" ");
      if (name === "seq") have = +w[0];
      if (name === "areas") areas = [];
      if (name === "area") areas.push([w[0], ...w.slice(1).map(Number)]);
      if (name !== "part") continue;
      const [x, y, pw, ph, size] = w.map(Number), part = zlib.inflateSync(data.subarray(0, size)); data = data.subarray(size);
      for (let row = 0; row < ph; row++) part.copy(pixels, (y + row) * width + x, row * pw, (row + 1) * pw);
    }
  };
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  (async () => { while (!over) await ask().catch(() => wait(1000)); })();
  return {
    wait,
    stop: () => (over = true),
    get removed() { return removed; },
    get width() { return width; },
    /* how many pixels are dark */
    dark: () => pixels.reduce((n, v) => n + (v < 128), 0),
    tap: async (x, y) => { const at = areas.findLast(([, ax, ay, w, h]) => x >= ax && x < ax + w && y >= ay && y < ay + h); if (at) await ask({ touch: at[0] }); return !!at; },
    turn: (w, h) => { [width, height] = [w, h]; pixels = Buffer.alloc(w * h, 255); have = 0; return ask({ now: true }); },
    save: (file) => {
      const chunk = (type, data) => { const body = Buffer.concat([Buffer.from(type), data]), out = Buffer.alloc(body.length + 8); out.writeUInt32BE(data.length); body.copy(out, 4); out.writeUInt32BE(zlib.crc32(body), body.length + 4); return out; };
      const head = Buffer.alloc(13); head.writeUInt32BE(width); head.writeUInt32BE(height, 4); head[8] = 8;
      const rows = Buffer.alloc((width + 1) * height); for (let y = 0; y < height; y++) pixels.copy(rows, y * (width + 1) + 1, y * width, (y + 1) * width);
      fs.writeFileSync(file, Buffer.concat([Buffer.from("89504e470d0a1a0a", "hex"), chunk("IHDR", head), chunk("IDAT", zlib.deflateSync(rows)), chunk("IEND", Buffer.alloc(0))]));
    },
  };
};
