// walk.mjs: walks the page the way a visitor does, in real headless Chrome, and leaves a picture of every stop and a
// table of how smoothly it ran. The page is WebGL, so a plain page capture cannot show it.
//
//   CHROME_LAUNCHER_DIR=<folder of chrome.mjs> node tests/walk.mjs <out folder> [stop,stop,...]
//
// Serves site/ itself on a free loopback port and stops it at the end. Writes <out>/<stop>.png and <out>/walk.json.
// A stop is an entry of STOPS below: a hash to open the page with, a viewport, and steps (click, key, hold, type, wheel,
// wait). With no list, every stop is walked. Exit 1 when the page logged an error or showed its failure screen.
import { createServer } from "node:http";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { join, normalize, extname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const SITE = fileURLToPath(new URL("../site/", import.meta.url));
const dir = process.env.CHROME_LAUNCHER_DIR;
if (!dir) throw new Error("walk.mjs: set CHROME_LAUNCHER_DIR to the folder that holds chrome.mjs");
const out = process.argv[2];
if (!out) throw new Error("walk.mjs: name the output folder");
const { launchChrome } = await import(pathToFileURL(resolve(dir, "chrome.mjs")).href);

const DESK = { width: 1440, height: 900 }, PHONE = { width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 };
const STOPS = {
  first:     { hash: "", steps: [] },
  entrance:  { hash: "nohint", steps: [] },
  flight:    { hash: "nohint", steps: [["hold", "KeyW", 4000]], measure: true },
  roswell:   { hash: "nohint&year=1947", steps: [["wait", 1500]], measure: true },
  modern:    { hash: "nohint&year=2017", steps: [["wait", 1500]], measure: true },
  overview:  { hash: "nohint&overview", steps: [["wait", 1000]], measure: true },
  hover:     { hash: "nohint&year=1964", steps: [["wait", 1500], ["hover", 720, 450]] },
  search:    { hash: "nohint", steps: [["click", "#search"], ["type", "roswell"], ["wait", 500]] },
  story:     { hash: "nohint", steps: [["click", "#search"], ["type", "roswell"], ["wait", 300], ["key", "Enter"], ["wait", 4000]] },
  rail:      { hash: "nohint&year=1947", steps: [["key", "Tab"], ["wait", 1500], ["key", "BracketRight"], ["wait", 1500]] },
  globe:     { hash: "nohint&mode=globe", steps: [["wait", 2000]], measure: true },
  globeflat: { hash: "nohint&mode=globe", steps: [["wait", 1000], ["key", "KeyG"], ["wait", 2500]] },
  about:     { hash: "about", steps: [] },
  phone:     { hash: "nohint", view: PHONE, steps: [["wait", 500]] },
  phonestory: { hash: "nohint", view: PHONE, steps: [["click", "#search"], ["type", "roswell"], ["wait", 300], ["key", "Enter"], ["wait", 4000]] },
};

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png" };
const server = createServer(async (q, r) => {
  const p = normalize(decodeURIComponent(new URL(q.url, "http://x").pathname)).replace(/^(\.\.[\/\\])+/, "");
  const f = join(SITE, p === "/" ? "index.html" : p);
  if (!f.startsWith(SITE)) { r.writeHead(403).end(); return; }
  try { const b = await readFile(f); r.writeHead(200, { "content-type": TYPES[extname(f)] || "application/octet-stream" }).end(b); }
  catch { r.writeHead(404).end(); }
});
await new Promise(ok => server.listen(0, "127.0.0.1", ok));
const base = "http://127.0.0.1:" + server.address().port + "/";

const wait = ms => new Promise(ok => setTimeout(ok, ms));
const names = process.argv[3] ? process.argv[3].split(",") : Object.keys(STOPS);
for (const n of names) if (!STOPS[n]) throw new Error("walk.mjs: no stop " + n + "; known: " + Object.keys(STOPS).join(", "));
await mkdir(out, { recursive: true });
const report = {};
let bad = 0;
const browser = await launchChrome({ prefix: "nhi-walk-", args: ["--hide-scrollbars", "--enable-gpu", "--use-angle=metal", "--ignore-gpu-blocklist"] });
try {
  for (const name of names) {
    const S = STOPS[name], page = await browser.newPage(), errors = [];
    page.on("pageerror", e => errors.push(String(e.message || e)));
    await page.setViewport({ deviceScaleFactor: 1, ...(S.view || DESK) });
    // counts the draw calls of a frame, at the WebGL call itself
    await page.evaluateOnNewDocument(() => {
      window.__draws = 0;
      for (const k of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"]) {
        const f = WebGL2RenderingContext.prototype[k];
        WebGL2RenderingContext.prototype[k] = function (...a) { window.__draws++; return f.apply(this, a); };
      }
    });
    const t0 = Date.now();
    await page.goto(base + (S.hash ? "#" + S.hash : ""), { waitUntil: "load" });
    await page.waitForFunction(() => document.getElementById("loading").hidden, { timeout: 60000 });
    const row = report[name] = { loadMs: Date.now() - t0 };
    await wait(2500);
    const run = async () => {
      for (const [op, a, b] of S.steps) {
        if (op === "wait") await wait(a);
        else if (op === "click") await page.click(a);
        else if (op === "key") await page.keyboard.press(a);
        else if (op === "hold") { await page.keyboard.down(a); await wait(b); await page.screenshot({ path: join(out, name + ".png") }); await page.keyboard.up(a); }
        else if (op === "type") await page.keyboard.type(a, { delay: 30 });
        else if (op === "hover") await page.mouse.move(a, b);
        else if (op === "wheel") await page.mouse.wheel({ deltaY: a });
        else throw new Error("walk.mjs: unknown step " + op);
      }
    };
    await run();
    if (S.measure) Object.assign(row, await page.evaluate(() => new Promise(done => {
      const gaps = []; let last = performance.now(), d0 = window.__draws, n = 0;
      (function f(t) { gaps.push(t - last); last = t; if (++n < 90) requestAnimationFrame(f); else {
        gaps.shift(); gaps.sort((a, b) => a - b);
        const at = q => +gaps[Math.floor(q * (gaps.length - 1))].toFixed(1);
        done({ frameMs: at(0.5), frameMs95: at(0.95), drawsPerFrame: Math.round((window.__draws - d0) / n) }); } })(last);
    })));
    if (!S.steps.some(s => s[0] === "hold")) await page.screenshot({ path: join(out, name + ".png") });
    const f = await page.evaluate(() => getComputedStyle(document.getElementById("fatal")).display !== "none" ? document.getElementById("fatal-msg").textContent : null);
    if (f) errors.push(f);
    if (errors.length) { row.errors = errors; bad = 1; }
    row.gpu = await page.evaluate(() => { const g = document.createElement("canvas").getContext("webgl2"); const x = g && g.getExtension("WEBGL_debug_renderer_info"); return x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : null; });
    await page.close();
    console.log(name, JSON.stringify(row));
  }
} finally { await browser.close(); server.close(); }
await writeFile(join(out, "walk.json"), JSON.stringify(report, null, 2) + "\n");
process.exitCode = bad;
