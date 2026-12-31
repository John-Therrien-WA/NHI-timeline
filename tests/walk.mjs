// walk.mjs: walks the page the way a visitor does, in real headless Chrome, and leaves a picture of every stop and a
// table of how smoothly it ran. The page is WebGL, so a plain page capture cannot show it.
//
//   CHROME_LAUNCHER_DIR=<folder of chrome.mjs> node tests/walk.mjs <out folder> [stop,stop,...] [--site=<folder>]
//
// Serves site/ itself (or the folder --site names, such as a public build of pipeline.public) on a free loopback port and stops it at the end. Writes <out>/<stop>.png and <out>/walk.json.
// A stop is an entry of STOPS below: a hash to open the page with, a viewport, and steps (click, key, down, up, hold, type, wheel,
// wait, and expect: a line of JavaScript that must hold in the page). With no list, every stop is walked. Exit 1 when the page logged an error, showed its
// failure screen, or drew more than DRAWS_MAX calls a frame.
import { createServer } from "node:http";
import { existsSync } from "node:fs";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { join, normalize, extname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const args = process.argv.slice(2).filter(a => !a.startsWith("--")), flags = process.argv.slice(2).filter(a => a.startsWith("--"));
const other = flags.map(f => /^--site=(.+)$/.exec(f));
if (other.length > 1 || other.includes(null)) throw new Error("walk.mjs: the one option is --site=<folder>, got " + flags.join(" "));
const SITE = other.length ? join(resolve(other[0][1]), "/") : fileURLToPath(new URL("../site/", import.meta.url));
if (!existsSync(join(SITE, "index.html"))) throw new Error("walk.mjs: no index.html in " + SITE);
const dir = process.env.CHROME_LAUNCHER_DIR;
if (!dir) throw new Error("walk.mjs: set CHROME_LAUNCHER_DIR to the folder that holds chrome.mjs");
const out = args[0];
if (!out) throw new Error("walk.mjs: name the output folder");
const { launchChrome } = await import(pathToFileURL(resolve(dir, "chrome.mjs")).href);

const DESK = { width: 1440, height: 900 }, PHONE = { width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 };
const DRAWS_MAX = 100;
const FIND = q => [["click", "#search"], ["type", q], ["wait", 300], ["key", "Enter"]];
// no era or region name of the globe lies under the touch pad
const PAD_CLEAR = `(() => { const p = document.getElementById("pad").getBoundingClientRect(), n = [...document.querySelectorAll(".era, .region")].map(e => e.getBoundingClientRect()).filter(r => r.width);
  return p.width > 0 && n.length > 0 && n.every(r => r.right <= p.left || r.left >= p.right || r.bottom <= p.top || r.top >= p.bottom); })()`;
// the framing: the words under the page's name are to be read in full; an open story says it is told, and by whom, above its title, and About opens beside it
const FRAMED = `(() => { const f = document.getElementById("framing"), p = f.parentElement; return f.textContent === "Stories, not facts." && f.offsetWidth > 0 && f.offsetWidth <= p.clientWidth; })()`;
const TOLD = [["wait", 2500], ["expect", FRAMED], ["expect", "/^A story as told, not a fact\\. Told by .+\\.$/.test(document.querySelector('#panel h2').previousElementSibling.textContent)"],
  ["click", "#btn-about"], ["expect", "!document.getElementById('about').hidden"], ["click", "#about-close"]];
// a glide under way: which way the status line says it flies, and the year it has reached
const GLIDES = (way, year) => `document.getElementById("status").textContent.startsWith("flying ${way},") && parseInt(document.getElementById("year").textContent) ${year}`;
const STOPS = {
  welcome:   { hash: "", steps: [] },
  entrance:  { hash: "nohint", steps: [] },
  flight:    { hash: "nohint", steps: [["hold", "KeyW", 4000]], measure: "hold" },
  glide:     { hash: "nohint&year=1963", steps: [["down", "Shift"], ["key", "Space"], ["up", "Shift"], ["wait", 3000], ["expect", GLIDES("back", "< 1963")],
    ["down", "Shift"], ["key", "Space"], ["up", "Shift"], ["wait", 7000], ["expect", GLIDES("on", "> 1963")], ["key", "Space"], ["wait", 200], ["expect", "document.getElementById('status').textContent === ''"]] },   // Shift+Space glides back in time, then turns round; Space pauses
  roswell:   { hash: "nohint&year=1947", steps: [["wait", 1500]], measure: true },
  hastings:  { hash: "nohint&story=robert-hastings-interviews-on-ufos-at-nuclear-bases-1940", steps: [["wait", 2500], ["key", "Escape"], ["hold", "KeyS", 700]] },   // his neighbours once showed one photograph three times
  modern:    { hash: "nohint&year=2017", steps: [["wait", 1500]], measure: true },
  map:       { hash: "nohint&mode=map", steps: [["wait", 1000]], measure: true },
  unroll:    { hash: "nohint&year=1964", steps: [["key", "KeyO"], ["wait", 550]] },
  mapzoom:   { hash: "nohint&mode=map", steps: [["hover", 620, 380], ["wheel", -900], ["wait", 2500]], measure: true },
  mapstory:  { hash: "nohint&mode=map", steps: [...FIND("roswell"), ["wait", 3500]] },
  region:    { hash: "nohint&year=1964", steps: [["key", "KeyC"], ["wait", 1800]] },
  hover:     { hash: "nohint&year=1964", steps: [["wait", 1500], ["hover", 552, 640], ["wait", 400]] },
  search:    { hash: "nohint", steps: [["click", "#search"], ["type", "roswell"], ["wait", 500]] },
  story:     { hash: "nohint", steps: [...FIND("roswell"), ["wait", 4000]], measure: true },
  standin:   { hash: "nohint&story=tweet-the-murder-of-the-first-public-sentient-ais", steps: [["wait", 4000], ["expect", "/^stand-in, /.test(document.querySelector('.imgstrip .ik').textContent)"]] },   // a story led by a picture that stands in says so
  rail:      { hash: "nohint&year=1947", steps: [["click", "#step-next"], ["wait", 1500], ["click", "#step-next"], ["wait", 2000]] },
  filters:   { hash: "nohint&year=1964", steps: [["click", "#legend-toggle"], ["wait", 600]] },
  trust:     { hash: "nohint&year=1964&trust=0.6", steps: [["wait", 800]] },
  globe:     { hash: "nohint&mode=globe", steps: [["wait", 2000]], measure: true },
  globeflat: { hash: "nohint&mode=globe", steps: [["wait", 1000], ["key", "KeyG"], ["wait", 2500]] },
  globestory: { hash: "nohint&mode=globe", steps: [...FIND("roswell"), ["wait", 3000]], measure: true },
  globeusa:  { hash: "nohint&mode=globe&region=North%20America", steps: [["wait", 2000]], measure: true },
  globenear: { hash: "nohint&mode=globe&region=North%20America", steps: [["wheel", -900], ["wheel", -900], ["wait", 2500]] },   // the coastlines and place names, close
  globeafrica: { hash: "nohint&mode=globe&region=Africa", steps: [["wait", 2000]] },
  globemoon: { hash: "nohint&mode=globe&region=Off%20Earth", steps: [["wait", 2000]] },
  back:      { hash: "nohint&mode=map", steps: [["click", "[data-mode=globe]"], ["wait", 1200], ["click", "[data-mode=corridor]"], ["wait", 500], ["expect", "!/mode=/.test(location.hash)"],
    ["click", "[data-mode=globe]"], ["wait", 500], ["key", "KeyO"], ["wait", 500], ["expect", "/mode=map/.test(location.hash)"], ["wait", 1500]] },
  globenext: { hash: "nohint&mode=globe", steps: [["click", "#step-next"], ["wait", 1500], ["expect", "!/told once/.test(document.querySelector('.tierpill').textContent)"]] },
  reset:     { hash: "nohint&year=1964", steps: [["click", "#legend-toggle"], ["click", "#tiers li"], ["click", "#kinds li"], ["expect", "document.querySelectorAll('.off').length === 3"], ["click", "#filters-reset"],
    ["expect", "document.querySelectorAll('.off').length === 0"]] },
  about:     { hash: "about", steps: [] },
  told:      { hash: "story=robert-hastings-interviews-on-ufos-at-nuclear-bases-1940", steps: TOLD },   // a visitor who comes by a story's link
  narrowtold: { hash: "story=robert-hastings-interviews-on-ufos-at-nuclear-bases-1940", view: { width: 1024, height: 768 }, steps: TOLD },
  phonetold: { hash: "story=robert-hastings-interviews-on-ufos-at-nuclear-bases-1940", view: PHONE, steps: TOLD },
  narrow:    { hash: "nohint&mode=map", view: { width: 1024, height: 768 }, steps: [["expect", FRAMED], ["click", "[data-mode=globe]"], ["wait", 1200], ["expect", FRAMED], ["click", "[data-mode=corridor]"], ["wait", 500], ["expect", FRAMED]] },
  phone:     { hash: "nohint", view: PHONE, steps: [["wait", 500]] },
  phonemap:  { hash: "nohint&mode=map", view: PHONE, steps: [["wait", 1000]] },
  phoneglobe: { hash: "nohint&mode=globe", view: PHONE, steps: [["wait", 2000], ["expect", PAD_CLEAR]] },
  phoneregion: { hash: "nohint&mode=globe&region=North%20America", view: PHONE, steps: [["wait", 2500], ["expect", PAD_CLEAR]] },
  phonestory: { hash: "nohint", view: PHONE, steps: [...FIND("roswell"), ["wait", 4000]] },
};

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp" };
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
const names = args[1] ? args[1].split(",") : Object.keys(STOPS);
for (const n of names) if (!STOPS[n]) throw new Error("walk.mjs: no stop " + n + "; known: " + Object.keys(STOPS).join(", "));
await mkdir(out, { recursive: true });
const report = {};
let bad = 0;
const t0 = Date.now();
const browser = await launchChrome({ prefix: "nhi-walk-", args: ["--hide-scrollbars", "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows", "--enable-gpu", "--use-angle=metal", "--ignore-gpu-blocklist"] });
console.log("Chrome up in " + (Date.now() - t0) + " ms");
try {
  const visit = async name => {
    const S = STOPS[name], context = await browser.createBrowserContext(), page = await context.newPage(), errors = [];   // its own storage: no stop inherits another's choices
    page.on("pageerror", e => errors.push(String(e.message || e)));
    await page.setViewport({ deviceScaleFactor: 1, ...(S.view || DESK) });
    // counts the draw calls of a frame, at the WebGL call itself
    await page.evaluateOnNewDocument(() => {
      window.__draws = 0; window.__work = [];
      const raf = window.requestAnimationFrame.bind(window);
      window.requestAnimationFrame = f => raf(t => { const a = performance.now(); f(t); window.__work.push(performance.now() - a); if (window.__work.length > 4000) window.__work.splice(0, 2000); });
      for (const k of ["drawElements", "drawArrays", "drawElementsInstanced", "drawArraysInstanced"]) {
        const f = WebGL2RenderingContext.prototype[k];
        WebGL2RenderingContext.prototype[k] = function (...a) { window.__draws++; return f.apply(this, a); };
      }
    });
    const t0 = Date.now();
    await page.goto(base + (S.hash ? "#" + S.hash : ""), { waitUntil: "load" });
    await page.waitForFunction(() => document.getElementById("loading").hidden, { timeout: 60000 });
    const row = report[name] = { loadMs: Date.now() - t0 };
    await wait(1500);
    const run = async () => {
      for (const [op, a, b] of S.steps) {
        if (op === "wait") await wait(a);
        else if (op === "click") await page.click(a);
        else if (op === "key") await page.keyboard.press(a);
        else if (op === "down") await page.keyboard.down(a);
        else if (op === "up") await page.keyboard.up(a);
        else if (op === "hold") { await page.keyboard.down(a); await wait(b); if (S.measure === "hold") Object.assign(row, await measure()); await page.screenshot({ path: join(out, name + ".png") }); await page.keyboard.up(a); }
        else if (op === "type") await page.keyboard.type(a, { delay: 30 });
        else if (op === "hover") await page.mouse.move(a, b);
        else if (op === "wheel") await page.mouse.wheel({ deltaY: a });
        else if (op === "expect") { if (!await page.evaluate(a)) errors.push("expected " + a); }
        else throw new Error("walk.mjs: unknown step " + op);
      }
    };
    const measure = () => page.evaluate(() => new Promise(done => {
      const gaps = []; window.__work = []; let last = performance.now(), d0 = window.__draws, n = 0;
      (function f(t) { gaps.push(t - last); last = t; if (++n < 60) requestAnimationFrame(f); else {
        gaps.shift(); gaps.sort((a, b) => a - b);
        const at = q => +gaps[Math.floor(q * (gaps.length - 1))].toFixed(1);
        const w = window.__work.filter(x => x > 0.05).sort((a, b) => a - b);
        done({ workMs95: w.length ? +w[Math.floor(0.95 * (w.length - 1))].toFixed(1) : 0, frameMs: at(0.5), frameMs95: at(0.95), drawsPerFrame: Math.round((window.__draws - d0) / n) }); } })(last);
    }));
    await run();
    if (S.measure === true) Object.assign(row, await measure());
    if (row.drawsPerFrame > DRAWS_MAX) errors.push(row.drawsPerFrame + " draw calls a frame, over the " + DRAWS_MAX + " the page keeps to");
    if (!S.steps.some(s => s[0] === "hold")) await page.screenshot({ path: join(out, name + ".png") });
    const f = await page.evaluate(() => getComputedStyle(document.getElementById("fatal")).display !== "none" ? document.getElementById("fatal-msg").textContent : null);
    if (f) errors.push(f);
    if (errors.length) { row.errors = errors; bad = 1; }
    row.gpu = await page.evaluate(() => { const g = document.createElement("canvas").getContext("webgl2"); const x = g && g.getExtension("WEBGL_debug_renderer_info"); return x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : null; });
    await context.close();
    console.log(name, JSON.stringify(row));
  };
  // the timed stops one by one, so nothing else shares the machine; then the rest, three at a time
  for (const n of names.filter(n => STOPS[n].measure)) await visit(n);
  const rest = names.filter(n => !STOPS[n].measure);
  await Promise.all([0, 1, 2].map(async () => { while (rest.length) await visit(rest.shift()); }));
} finally { const t = Date.now(); await browser.close(); console.log("Chrome closed in " + (Date.now() - t) + " ms"); server.close(); server.closeAllConnections(); }
await writeFile(join(out, "walk.json"), JSON.stringify(report, null, 2) + "\n");
process.exit(bad);
