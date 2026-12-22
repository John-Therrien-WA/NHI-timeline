/* The globe: the Earth (coastlines and borders from js/earth.js) with every story standing at the place it names.
   Height above the ground is time, with one shell per era, thicker where more stories fall, so the stories of a
   place rise from it as a column, the oldest lowest; places too close to stand apart are nudged, with a tick back
   to the true spot. The stories set off the Earth stand around a small Moon, and those that name no place circle
   the globe as a ring, in order of time. Every story is a star of one batch (NHI.stars); stems, and the links of
   the story pointed at, are one line set each. Flatten collapses the altitude and paints time as colour. A story
   with pictures carries its first one as a card above its star where there is room on the screen for it.
   NHI.globe(C, addons) builds the view. */
(function () {
  "use strict";
  const NHI = window.NHI = window.NHI || {};

  NHI.globe = function (C, addons) {
    const THREE = C.THREE, M = C.M, D = M.D, el = C.el;
    const { OrbitControls, CSS2DRenderer, CSS2DObject } = addons;
    const R = 10;                 // globe radius
    const H = 6.4;                // total altitude of all shells above the surface
    const LIFT = 0.22;            // gap between the surface and the lowest story
    const FLOOR_SHELL = 4;        // the floor added to each era's story count for its shell thickness
    const PACK = 0.0046;          // a column's radius in rad is PACK * sqrt(its stories)
    const WIDE = "united-states"; // the stories that name only the country: a loose column over its middle, nudging nobody
    const OFF_EARTH = "Off Earth";
    const ERAS = D.eras, Y0 = ERAS[0].from, Y1 = ERAS[ERAS.length - 1].to;
    const WARN = new THREE.Color(0xff4d4d), LINK = new THREE.Color(0xb9caff);
    const RING_IN = R + H + 2.3, RING_W = 2.6, RING_TILT = 0.3;   // the ring of the stories that name no place
    const MOON_DIR = [60, 62], MOON_D = R + H + 2.2, MOON_R = 0.85;   // latitude and longitude it hangs over, distance, radius
    const isNum = x => typeof x === "number" && isFinite(x);
    const ease = C.ease;
    function fail(msg) { throw new Error("globe: " + msg); }

    // ---- small vector kit on plain arrays (unit sphere work); y is north, longitude 0 faces +z, east is +x ----
    const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const norm3 = a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
    const cross3 = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const angle3 = (a, b) => Math.acos(Math.max(-1, Math.min(1, dot3(a, b))));
    function llDir(lat, lon) { const la = lat * Math.PI / 180, lo = lon * Math.PI / 180; return [Math.cos(la) * Math.sin(lo), Math.sin(la), Math.cos(la) * Math.cos(lo)]; }
    function frameAt(c) {
      let east = cross3([0, 1, 0], c);
      if (Math.hypot(...east) < 1e-6) east = [1, 0, 0];
      east = norm3(east);
      return { east, north: norm3(cross3(c, east)) };
    }
    function offsetDir(c, rho, beta) {
      const f = frameAt(c);
      const t = [0, 1, 2].map(k => f.north[k] * Math.cos(beta) + f.east[k] * Math.sin(beta));
      return norm3([0, 1, 2].map(k => c[k] * Math.cos(rho) + t[k] * Math.sin(rho)));
    }
    function slide(c, o, amt) {
      let t = [c[0] - o[0] * dot3(c, o), c[1] - o[1] * dot3(c, o), c[2] - o[2] * dot3(c, o)];
      if (Math.hypot(...t) < 1e-9) t = frameAt(c).east;
      t = norm3(t);
      return norm3([0, 1, 2].map(k => c[k] * Math.cos(amt) + t[k] * Math.sin(amt)));
    }

    // ================= the places, where they are =================
    const EARTH = NHI.EARTH || fail("js/earth.js is not loaded");
    // where a region's name lies: open ground or water near its places, off the crowded columns
    const NAME_AT = { "North America": [70, -84], "South America": [-12, -62], "Atlantic": [38, -42], "Pacific": [8, -140], "Europe": [50, 24],
      "Africa": [6, 20], "Middle East": [24, 46], "Asia": [48, 92], "Antarctica": [-80, 40] };
    const storyCountByPlace = new Map();
    D.stories.forEach(s => { if (s.place) storyCountByPlace.set(s.place, (storyCountByPlace.get(s.place) || 0) + 1); });
    const placeDir = new Map();
    const pts = D.places.filter(p => p.region !== OFF_EARTH).map(p => {
      if (!isNum(p.lat) || !isNum(p.lon)) fail("place " + p.id + " has no coordinates");
      const n = storyCountByPlace.get(p.id) || 0, at = llDir(p.lat, p.lon);
      return { key: p.id, region: p.region, n, at, d: at, r: PACK * Math.sqrt(n) };
    });
    {   // neighbours whose columns would stand in one another step apart, no further than they must
      const own = pts.filter(p => p.n > 0 && p.key !== WIDE);
      for (let it = 0; it < 160; it++) for (let i = 0; i < own.length; i++) for (let j = i + 1; j < own.length; j++) {
        const A = own[i], B = own[j], need = 0.008 + 0.62 * (A.r + B.r), d = angle3(A.d, B.d);
        if (d >= need) continue;
        const sh = (B.n + 1) / (A.n + B.n + 2);   // the small one moves more
        A.d = slide(A.d, B.d, (need - d) * sh * 0.6); B.d = slide(B.d, A.d, (need - d) * (1 - sh) * 0.6);
      }
    }
    pts.forEach(p => placeDir.set(p.key, p));
    const REGIONS = [...new Set(D.places.map(p => p.region))].filter(name => M.regionCounts.has(name)).map(name => {
      const mine = pts.filter(p => p.region === name), n = D.stories.filter(s => M.regionOf(s) === name).length;
      if (name === OFF_EARTH) return { name, n, c: llDir(...MOON_DIR), theta: 0.1 };
      if (!NAME_AT[name]) fail("region " + name + " has no spot for its name (NAME_AT)");
      const m = [0, 0, 0]; mine.forEach(p => p.d.forEach((v, k) => { m[k] += v; }));
      const c = norm3(m);
      return { name, n, c, theta: Math.max(...mine.map(p => angle3(c, p.d) + p.r)) };
    });

    // shells: an undated layer on the surface, then one shell per era, thickness by story count
    const LAYERS = [{ id: "_undated", name: "Undated", from: null, to: null }].concat(ERAS.map(e => ({ id: e.id, name: e.name, from: e.from, to: e.to })));
    LAYERS.forEach(L => { L.n = D.stories.filter(s => (L.id === "_undated" ? !s.years : s.years && s.era === L.id)).length; });
    {
      const W = LAYERS.reduce((a, L) => a + L.n + FLOOR_SHELL, 0);
      let a = 0;
      LAYERS.forEach(L => { L.a = a; L.t = H * (L.n + FLOOR_SHELL) / W; a += L.t; L.b = a; });
    }
    function altOfYear(yr) {
      if (yr < Y0) return LAYERS[1].a;
      for (let i = 1; i < LAYERS.length; i++) {
        const L = LAYERS[i];
        if (yr < L.from) return L.a;
        if (yr <= L.to) return L.a + L.t * (0.06 + 0.88 * (yr - L.from) / Math.max(1, L.to + 1 - L.from));
      }
      return LAYERS[LAYERS.length - 1].b;
    }
    const ALT_DATED0 = LAYERS[1].a, ALT_TOP = LAYERS[LAYERS.length - 1].b;
    const timeFrac = yr => (altOfYear(yr) - ALT_DATED0) / (ALT_TOP - ALT_DATED0);
    const RAMP = ["#6f6cff", "#3fb6e0", "#5fe0a8", "#e8dc6a", "#ff8a4c"].map(c => new THREE.Color(c));
    const UNDATED_COL = new THREE.Color("#a5adb9");
    function rampColor(f, out) { f = Math.max(0, Math.min(1, f)) * (RAMP.length - 1); const i = Math.min(RAMP.length - 2, Math.floor(f)); return out.copy(RAMP[i]).lerp(RAMP[i + 1], f - i); }

    // each story's direction and altitude
    const groupsByKey = new Map();
    const adrift = D.stories.filter(s => M.regionOf(s) === M.UNPLACED).sort((a, b) => (a.years ? a.years.from : 9999) - (b.years ? b.years.from : 9999) || M.hash(a.id) - M.hash(b.id));
    D.stories.forEach(s => {
      if (M.regionOf(s) === M.UNPLACED) return;
      const key = s.place;
      if (M.regionOf(s) !== OFF_EARTH && !placeDir.has(key)) fail("story " + s.id + " has no slot on the globe (" + key + ")");
      if (!groupsByKey.has(key)) groupsByKey.set(key, []);
      groupsByKey.get(key).push(s);
    });
    const moonStories = [];
    groupsByKey.forEach((list, key) => {
      if (!placeDir.has(key)) { moonStories.push(...list); return; }
      list.sort((a, b) => a._tier - b._tier || b._score - a._score || (a.id < b.id ? -1 : 1));
      const c = placeDir.get(key).d;
      list.forEach((s, i) => { s._dir = i === 0 ? c : offsetDir(c, PACK * Math.sqrt(i + 0.3), i * 2.39996323); });
    });
    const tilt = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0.35).normalize(), RING_TILT);
    adrift.forEach((s, i) => {   // once around the ring is the whole of time, the undated last
      const a = i / adrift.length * 2 * Math.PI, v = new THREE.Vector3(Math.sin(a), 0.035 * (M.hash(s.id + "h") - 0.5), Math.cos(a)).normalize().applyQuaternion(tilt);
      s._dir = [v.x, v.y, v.z]; s._ring = RING_IN + RING_W * (s._tier === 0 ? 0.12 * M.hash(s.id + "r") : s._tier === 1 ? 0.1 + 0.15 * M.hash(s.id + "r") : 0.25 + 0.75 * M.hash(s.id + "r"));
    });
    D.stories.forEach(s => {
      if (s.years) { s._alt = altOfYear(s.years.from); s._alt2 = altOfYear(s.years.to); s._tf = timeFrac(s.years.from); }
      else { const L = LAYERS[0]; s._alt = L.a + L.t * (0.12 + 0.76 * M.hash(s.id)); s._alt2 = s._alt; s._tf = null; }
    });

    moonStories.forEach((s, i) => {   // a shell around the Moon, the older the nearer
      const y = 1 - 2 * (i + 0.5) / moonStories.length, a = i * 2.39996323, q = Math.sqrt(1 - y * y), d = MOON_R + 0.3 + 1.1 * (s._tf == null ? 0 : s._tf);
      s._moon = [Math.cos(a) * q * d, y * d, Math.sin(a) * q * d];
      s._dir = norm3(llDir(...MOON_DIR).map((v, k) => v * MOON_D + s._moon[k]));
    });

    // ================= three.js scene =================
    const canvas = C.canvas;
    const labelRenderer = new CSS2DRenderer({ element: document.getElementById("glabels") });
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x05070f);
    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 800);
    const controls = new OrbitControls(camera, canvas);
    controls.enableDamping = true; controls.dampingFactor = 0.08; controls.enablePan = false;
    controls.minDistance = R + 2.5; controls.maxDistance = 140; controls.rotateSpeed = 0.6;
    controls.enabled = false;
    function label(text, cls, pos, html, parent) {
      const div = el("div", { class: "l3 " + cls });
      if (html) div.innerHTML = html; else div.textContent = text;
      const o = new CSS2DObject(div);
      o.position.copy(pos);
      (parent || scene).add(o);
      return o;
    }
    const V = a => new THREE.Vector3(a[0], a[1], a[2]);

    { // faint star dust for depth while orbiting
      const pts = [];
      for (let i = 0; i < 900; i++) {
        const d = llDir(Math.asin(2 * M.hash("sa" + i) - 1) * 180 / Math.PI, 360 * M.hash("so" + i) - 180), r = 220 + 160 * M.hash("sr" + i);
        pts.push(d[0] * r, d[1] * r, d[2] * r);
      }
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
      scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: 0x4a5a72, size: 1.1, sizeAttenuation: false, transparent: true, opacity: 0.6 })));
    }

    // the ground: the land painted once onto a sheet (longitude across, latitude down), looked up by direction, so its
    // east and west are llDir's own; the same sheet blurred lights the shallows. The coasts and borders are lines, sharp at any distance
    const LAND_LINE = new THREE.Color(0x8fc0e6);
    function eachPoint(flat, f) { let x = 0, y = 0; for (let i = 0; i < flat.length; i += 2) { x += flat[i]; y += flat[i + 1]; f(x / 100, y / 100, i === 0); } }
    {
      const sheet = document.createElement("canvas"); sheet.width = 4096; sheet.height = 2048;
      const g = sheet.getContext("2d"); g.fillStyle = "#000"; g.fillRect(0, 0, 4096, 2048); g.fillStyle = "#fff"; g.beginPath();
      EARTH.land.forEach(ring => { eachPoint(ring, (lon, lat, first) => g[first ? "moveTo" : "lineTo"]((lon + 180) / 360 * 4096, (90 - lat) / 180 * 2048)); g.closePath(); });
      g.fill("evenodd");
      const land = new THREE.CanvasTexture(sheet); land.wrapS = THREE.RepeatWrapping; land.anisotropy = 8;
      scene.add(new THREE.Mesh(new THREE.SphereGeometry(R, 160, 120), new THREE.ShaderMaterial({
        uniforms: { uLand: { value: land }, uLight: { value: new THREE.Vector3(0.4, 0.7, 0.6).normalize() } },
        vertexShader: `
          varying vec3 vDir; varying vec3 vN; varying vec3 vV;
          void main() {
            vDir = normalize(position);
            vec4 mv = modelViewMatrix * vec4(position, 1.0);
            vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz);
            gl_Position = projectionMatrix * mv;
          }`,
        fragmentShader: `
          uniform sampler2D uLand; uniform vec3 uLight;
          varying vec3 vDir; varying vec3 vN; varying vec3 vV;
          void main() {
            vec3 d = normalize(vDir);
            float u = atan(d.x, d.z) / 6.2831853 + 0.5, w = fract(u + 0.5) - 0.5;   // two ways round, so the date line leaves no seam
            vec2 uv = vec2(fwidth(u) <= fwidth(w) + 0.0001 ? u : w, asin(clamp(d.y, -1.0, 1.0)) / 3.14159265 + 0.5);
            float land = texture2D(uLand, uv).r, near = texture2D(uLand, uv, 5.0).r;
            vec3 col = mix(vec3(0.022, 0.046, 0.092) + vec3(0.020, 0.052, 0.080) * near, vec3(0.105, 0.145, 0.175), land);
            float lam = 0.6 + 0.5 * max(dot(vN, normalize(uLight)), 0.0);
            float fres = pow(1.0 - max(dot(vN, vV), 0.0), 3.0);
            gl_FragColor = vec4(col * lam + vec3(0.10, 0.20, 0.34) * fres * 0.7, 1.0);
          }`
      })));
      const at = [], tint = [], MAX_STEP = 1.5;   // degrees: a longer step would cut under the ground
      const draw = (lines, alpha) => lines.forEach(l => {
        let px = 0, py = 0;
        eachPoint(l, (x, y, first) => {
          const edge = Math.abs(x) > 179.95 && Math.abs(px) > 179.95 || y < -89 || py < -89;   // where the sheet ends, not a coast
          if (!first && !edge) {
            const n = Math.ceil(Math.max(Math.abs(x - px), Math.abs(y - py)) / MAX_STEP);
            for (let i = 0; i < n; i++) for (const k of [i / n, (i + 1) / n]) {
              const v = llDir(py + (y - py) * k, px + (x - px) * k);
              at.push(v[0] * (R + 0.02), v[1] * (R + 0.02), v[2] * (R + 0.02)); tint.push(LAND_LINE.r, LAND_LINE.g, LAND_LINE.b, alpha);
            }
          }
          px = x; py = y;
        });
      });
      draw(EARTH.land, 0.62); draw(EARTH.borders, 0.24); draw(EARTH.states, 0.17);
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(at, 3)); geo.setAttribute("color", new THREE.Float32BufferAttribute(tint, 4));
      scene.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false })));
    }
    const moonAt = new THREE.Vector3(), moonBall = new THREE.Mesh(new THREE.SphereGeometry(MOON_R, 48, 32), new THREE.ShaderMaterial({
      vertexShader: `varying vec3 vN; void main() { vN = normalize(normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `varying vec3 vN; void main() { gl_FragColor = vec4(vec3(0.42, 0.43, 0.45) * (0.35 + 0.65 * max(dot(normalize(vN), normalize(vec3(-0.6, 0.5, 0.6))), 0.0)), 1.0); }`
    }));
    scene.add(moonBall);

    // era shells and their camera-facing rings with the era name
    const SHELL_COL = new THREE.Color("#5d86b8"), UNDATED_SHELL = new THREE.Color("#a89150"), WIN_COL = new THREE.Color("#7fd3ff");
    const shells = LAYERS.map((L, i) => {
      const mat = new THREE.ShaderMaterial({
        uniforms: { uCol: { value: (i === 0 ? UNDATED_SHELL : SHELL_COL).clone() }, uOp: { value: 1 } },
        vertexShader: `varying vec3 vN; varying vec3 vV;
          void main() { vec4 mv = modelViewMatrix * vec4(position, 1.0); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
        fragmentShader: `uniform vec3 uCol; uniform float uOp; varying vec3 vN; varying vec3 vV;
          void main() { float f = 1.0 - abs(dot(normalize(vN), normalize(vV))); float a = (0.004 + 0.26 * pow(f, 7.0)) * uOp; gl_FragColor = vec4(uCol, a); }`,
        transparent: true, depthWrite: false, side: THREE.FrontSide, blending: THREE.AdditiveBlending
      });
      const m = new THREE.Mesh(new THREE.SphereGeometry(R + LIFT + L.b, 96, 64), mat);
      m.renderOrder = 2; scene.add(m);
      return { L, m, op: 1, target: 1 };
    });
    const ringGroup = new THREE.Group(); scene.add(ringGroup);
    const circlePts = [];
    for (let i = 0; i <= 128; i++) { const a = i / 128 * Math.PI * 2; circlePts.push(new THREE.Vector3(Math.cos(a), Math.sin(a), 0)); }
    const circleGeo = new THREE.BufferGeometry().setFromPoints(circlePts);
    const eraRings = LAYERS.map((L, i) => {
      const line = new THREE.Line(circleGeo, new THREE.LineBasicMaterial({ color: i === 0 ? 0x8a7a52 : 0x3d5a80, transparent: true, opacity: 0.55, depthWrite: false }));
      ringGroup.add(line);
      const lbl = label("", "era" + (i === 0 ? " undated" : ""), new THREE.Vector3(), "<b></b> <span></span>", ringGroup);
      lbl.element.querySelector("b").textContent = L.name;
      lbl.element.querySelector("span").textContent = L.from == null ? "no years given" : L.from + " to " + L.to;
      return { L, line, lbl };
    });

    // region names and place markers
    const regionLabels = REGIONS.map(r => {
      const off = r.name === OFF_EARTH, at = off ? r.c : llDir(...NAME_AT[r.name]);
      const o = label("", "region", V(at).multiplyScalar(R + 0.05), "<span></span><small></small>");
      o.element.querySelector("span").textContent = r.name;
      o.element.querySelector("small").textContent = r.n.toLocaleString("en") + (r.n === 1 ? " story" : " stories");
      o.element.style.fontSize = Math.min(17, 9 + 2.4 * Math.log10(r.n + 1)).toFixed(1) + "px";
      o.element.addEventListener("click", () => flyToRegion(r));
      Object.assign(o.userData, { dir: V(at), off });
      return o;
    });
    const placeLabels = [];
    {
      const markers = [], ticks = [];
      pts.forEach(p => {
        const spot = V(p.at).multiplyScalar(R + 0.03); markers.push(spot);
        if (angle3(p.at, p.d) > 0.004) ticks.push(spot, V(p.d).multiplyScalar(R + 0.03));
        if (!p.n) return;
        const name = M.placeById[p.key].name, o = label(name, "place", V(p.d).multiplyScalar(R + 0.04));
        o.center.set(0.5, -0.4);
        Object.assign(o.userData, { dir: V(p.d), n: p.n, w: name.length * 5.5 + 8 });
        o.visible = false; placeLabels.push(o);
      });
      scene.add(new THREE.Points(new THREE.BufferGeometry().setFromPoints(markers), new THREE.PointsMaterial({ color: 0xd8ecff, size: 0.09, transparent: true, opacity: 0.85, depthWrite: false })));
      scene.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(ticks), new THREE.LineBasicMaterial({ color: 0xd8ecff, transparent: true, opacity: 0.5, depthWrite: false })));
    }

    // the stories: one batch of stars, one line set for the stems of the better told, one for the links in view
    function sizeOf(s) { return s._tier === 0 ? 0.36 + 0.3 * s._str : s._tier === 1 ? 0.27 + 0.2 * s._str : 0.1 + 0.1 * s._str; }
    const cards = NHI.cards(THREE), MAX_CARDS = 26;
    function cardHeight(s) { return (s._tier === 0 ? 1.7 : s._tier === 1 ? 1.25 : 0.9) * (0.75 + 0.25 * s._str); }
    const stars = NHI.stars(THREE, D.stories.length); stars.near(1); scene.add(stars.points); stars.points.renderOrder = 4;
    const storyObjs = D.stories.map((s, i) => {
      const kc = new THREE.Color(M.KIND_COLORS[s.kind]);
      const tc = s._tf == null ? UNDATED_COL.clone() : rampColor(s._tf, new THREE.Color());
      const pic = cards.pictures(s)[0] || null, card = pic ? cards.card(kc) : null;
      if (card) { scene.add(card.pic); scene.add(card.frame); }
      const o = { s, i, kc, tc, col: new THREE.Color(), f: 1, target: 1, big: 1, bigT: 1, pos: new THREE.Vector3(), dir: V(s._dir), free: !!(s._ring || s._moon), stem: -1, pic, card, asked: false, cardH: 0, show: 0, showT: 0 };
      s._gobj = o;
      return o;
    });
    const pictured = storyObjs.filter(o => o.card).sort((a, b) => a.s._tier - b.s._tier || b.s._score - a.s._score);
    const stemmed = storyObjs.filter(o => o.s._tier < 2 && !o.free);
    stemmed.forEach((o, i) => { o.stem = i; });
    function lineSet(n) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 6), 3).setUsage(THREE.DynamicDrawUsage));
      g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 8), 4).setUsage(THREE.DynamicDrawUsage));
      const l = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false }));
      l.frustumCulled = false; scene.add(l);
      return l;
    }
    // a stem from the surface to the star, and on to the last year of a story that spans several
    const stems = lineSet(stemmed.length * 2);
    const LINK_STEPS = 32, LINK_MAX = 160, linkLines = lineSet(LINK_STEPS * LINK_MAX); linkLines.renderOrder = 3;
    linkLines.geometry.setDrawRange(0, 0);
    const selRing = new THREE.Mesh(new THREE.RingGeometry(1, 1.06, 64), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95, depthTest: false, depthWrite: false, side: THREE.DoubleSide }));
    selRing.visible = false; selRing.renderOrder = 10; scene.add(selRing);
    const ringLabel = label("", "region ring", new THREE.Vector3(), "<span>No place named</span><small></small>");
    ringLabel.element.querySelector("small").textContent = adrift.length.toLocaleString("en") + " stories, in order of time";
    ringLabel.element.style.fontSize = "13px";
    function cardTop(o) { return tmpC.copy(o.pos).addScaledVector(o.dir, o.cardH * 0.55 + 0.12); }
    const tmpC = new THREE.Vector3();
    let looksDirty = true;
    function styleStories() { storyObjs.forEach(o => { o.cardH = o.card ? cardHeight(o.s) : 0; }); looksDirty = true; }

    // ================= state =================
    const state = { ts: 1, tsTarget: 1, win: [Y0, Y1], showUndated: true };
    let active = false, selected = null, focus = null;
    function radiusOf(s, ts) { return s._ring ? s._ring - (1 - ts) * (H - 0.6) : R + LIFT * (0.55 + 0.45 * ts) + s._alt * ts; }
    function placeAll() {
      const ts = state.ts, sp = stems.geometry.attributes.position;
      moonAt.copy(V(llDir(...MOON_DIR))).multiplyScalar(MOON_D - (1 - ts) * (H - 0.6)); moonBall.position.copy(moonAt);
      regionLabels.forEach(l => { if (l.userData.off) l.position.copy(moonAt).setY(moonAt.y + MOON_R + 2.1); });
      storyObjs.forEach(o => {
        const s = o.s;
        if (s._moon) o.pos.set(...s._moon).add(moonAt); else o.pos.copy(o.dir).multiplyScalar(radiusOf(s, ts));
        stars.set(o.i, o.pos.x, o.pos.y, o.pos.z);
        if (o.card) { o.card.pic.position.copy(cardTop(o)); o.card.frame.position.copy(o.card.pic.position).addScaledVector(o.dir, -0.01); }
        if (o.stem >= 0) {
          const k = o.stem * 4, d = o.dir, r0 = R + 0.01, r2 = R + LIFT + s._alt2 * ts;
          sp.setXYZ(k, d.x * r0, d.y * r0, d.z * r0); sp.setXYZ(k + 1, o.pos.x, o.pos.y, o.pos.z);
          sp.setXYZ(k + 2, o.pos.x, o.pos.y, o.pos.z); sp.setXYZ(k + 3, d.x * r2, d.y * r2, d.z * r2);
        }
        o.col.copy(o.kc).lerp(o.tc, 1 - ts);
      });
      sp.needsUpdate = true; looksDirty = true;
      drawLinks();
      shells.forEach(S => { S.m.scale.setScalar(Math.max(0.0001, ((R + LIFT + S.L.b) * ts + R * (1 - ts)) / (R + LIFT + S.L.b))); });
    }
    // the links of the story pointed at, or of the open one, as arcs over the globe
    const la = new THREE.Vector3(), lb = new THREE.Vector3();
    function drawLinks() {
      const f0 = focus || selected, g = linkLines.geometry, lp = g.attributes.position, lc = g.attributes.color;
      let k = 0;
      if (f0) M.linksOf(f0).slice(0, LINK_MAX).forEach(r => {
        const A = M.storyById[f0]._gobj, B = M.storyById[r.other]._gobj;
        if (!M.isVisible(B.s)) return;
        const ra = A.pos.length(), rb = B.pos.length(), ang = Math.max(1e-3, A.dir.angleTo(B.dir)), col = r.relation === "contradicts" ? WARN : LINK;
        const ceil = R + LIFT + (ALT_TOP + 0.8) * state.ts + 1.4 * (1 - state.ts);
        const bump = Math.min(0.45 + ang * R * 0.12, Math.max(0.35, ceil - Math.max(ra, rb)));
        const at = (u, out) => out.copy(A.dir).multiplyScalar(Math.sin((1 - u) * ang)).addScaledVector(B.dir, Math.sin(u * ang)).normalize().multiplyScalar(ra + (rb - ra) * u + bump * Math.sin(Math.PI * u));
        for (let i = 0; i < LINK_STEPS; i++) {
          at(i / LINK_STEPS, la); at((i + 1) / LINK_STEPS, lb);
          lp.setXYZ(k, la.x, la.y, la.z); lp.setXYZ(k + 1, lb.x, lb.y, lb.z);
          lc.setXYZW(k, col.r, col.g, col.b, 0.75); lc.setXYZW(k + 1, col.r, col.g, col.b, 0.75);
          k += 2;
        }
      });
      g.setDrawRange(0, k); lp.needsUpdate = lc.needsUpdate = true;
    }
    function inWindow(s) { if (!s.years) return state.showUndated; return s.years.to >= state.win[0] && s.years.from <= state.win[1]; }
    function layerInWindow(L) { if (L.from == null) return state.showUndated; return L.to >= state.win[0] && L.from <= state.win[1]; }
    const fullWindow = () => state.win[0] === Y0 && state.win[1] === Y1;
    function computeTargets() {
      const f0 = focus || selected;
      const linked = new Set(f0 ? M.linksOf(f0).map(r => r.other) : []);
      storyObjs.forEach(o => {
        const s = o.s, near = s.id === f0 || linked.has(s.id);
        let f = inWindow(s) ? 1 : 0.05;
        if (!M.isVisible(s)) f = 0;
        if (selected && !near && s.id !== selected) f *= 0.35;   // pointing only lifts; the rest steps back while a story is open
        o.target = f; o.bigT = s.id === f0 ? 1.6 : near ? 1.35 : 1;
      });
      drawLinks();
      const full = fullWindow();
      shells.forEach((S, i) => {
        const inW = layerInWindow(S.L);
        let t = 1;
        if (!full || !state.showUndated) t = inW ? 1.6 : (S.L.from != null && S.L.from > state.win[1] ? 0.04 : 0.35);
        S.target = t;
        S.m.material.uniforms.uCol.value.copy(i === 0 ? UNDATED_SHELL : SHELL_COL);
        if (inW && !full) S.m.material.uniforms.uCol.value.lerp(WIN_COL, 0.6);
        eraRings[i].lbl.element.classList.toggle("out", !inW);
        eraRings[i].line.material.color.set(inW && !full ? 0x7fd3ff : (i === 0 ? 0x8a7a52 : 0x3d5a80));
        eraRings[i].line.userData.base = inW ? (full ? 0.5 : 0.9) : (S.L.from != null && S.L.from > state.win[1] ? 0.06 : 0.25);
      });
    }
    function applyFades(dt) {
      const k = 1 - Math.exp(-dt * 9), ts = state.ts;
      let moving = looksDirty; looksDirty = false;
      storyObjs.forEach(o => {
        if (o.f === o.target && o.big === o.bigT) return;
        o.f = Math.abs(o.target - o.f) < 0.004 ? o.target : o.f + (o.target - o.f) * k;
        o.big = Math.abs(o.bigT - o.big) < 0.004 ? o.bigT : o.big + (o.bigT - o.big) * k; moving = true;
      });
      if (moving) {
        const sc = stems.geometry.attributes.color;
        storyObjs.forEach(o => {
          const s = o.s, t = s._str;
          stars.look(o.i, o.col, sizeOf(s) * o.big, o.f * (s._tier === 0 ? 1 : s._tier === 1 ? 0.9 : 0.45 + 0.3 * t), (s._tier === 0 ? 0.3 + 0.25 * t : s._tier === 1 ? 0.22 : 0.1) * o.big);
          if (o.stem >= 0) {
            const q = o.stem * 4, c = o.col, a = o.f * ts * (s._tier === 0 ? 0.22 + 0.2 * t : 0.12), b = a * 1.7;
            sc.setXYZW(q, c.r, c.g, c.b, a * 0.3); sc.setXYZW(q + 1, c.r, c.g, c.b, a); sc.setXYZW(q + 2, c.r, c.g, c.b, b); sc.setXYZW(q + 3, c.r, c.g, c.b, b * 0.5);
          }
        });
        sc.needsUpdate = true;
      }
      stars.flush();
      chooseCards();
      pictured.forEach(o => {
        const want = o.showT * o.f; if (o.show === want && want === 0) return;
        o.show = Math.abs(want - o.show) < 0.01 ? want : o.show + (want - o.show) * k;
        cards.setCard(o.card, o.cardH, o.card.image ? o.show : 0);
      });
      shells.forEach(S => { S.op += (S.target - S.op) * k; S.m.material.uniforms.uOp.value = S.op * ts; S.m.visible = ts > 0.02; });
    }
    // which pictures the screen has room for: the strongest first, none over another, a few times a second
    let cardTick = 0, cardRects = [];
    function chooseCards() {
      if (cardTick++ % 10) return;
      const w = canvas.clientWidth, h = canvas.clientHeight, fovK = (h / 2) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)), taken = [];
      regionLabels.forEach(o => { if (o.visible && o.element.style.opacity > 0.5) taken.push(rectOf(o, o.element.offsetWidth || 80, o.element.offsetHeight || 28, 0.5, 0.5)); });
      if (state.ts > 0.6) eraRings.forEach(E => taken.push(rectOf(E.lbl, E.lbl.element.offsetWidth || 160, 18, E.lbl.center.x, 0.5)));
      const names = taken.length, shown = new Set();   // shown: the photographs on screen, each once
      const place = o => {
        o.showT = 0;
        if (taken.length - names >= MAX_CARDS || o.target < 0.4 || shown.has(o.pic.source) || (o.dir.dot(camDir) < 0.15 && !o.free) || occluded(o.pos)) return;
        const p = cardTop(o), px = o.cardH * fovK / camera.position.distanceTo(p), wide = px * (o.card.image ? o.card.aspect : 1.4);
        if (px < 24) return;
        p.project(camera); if (p.z > 1 || Math.abs(p.x) > 1 || Math.abs(p.y) > 1) return;
        const x = (p.x + 1) / 2 * w, y = (1 - p.y) / 2 * h, r = { x0: x - wide / 2 - 5, x1: x + wide / 2 + 5, y0: y - px / 2 - 5, y1: y + px / 2 + 5 };
        if (taken.some(t => r.x0 < t.x1 && r.x1 > t.x0 && r.y0 < t.y1 && r.y1 > t.y0)) return;
        taken.push(r); shown.add(o.pic.source); o.showT = 1;
        if (!o.asked) { o.asked = true; cards.request([o.pic], (i, entry) => cards.give(o.card, entry)); }
      };
      const first = selected && M.storyById[selected]._gobj;
      if (first && first.card) place(first);
      pictured.forEach(o => { if (o !== first) place(o); });
      cardRects = taken.slice(names);
    }

    // ================= camera =================
    let fly = null;
    function flyCam(pos, target, ms) { fly = { p0: camera.position.clone(), t0: controls.target.clone(), p1: pos.clone(), t1: target.clone(), start: performance.now(), ms: ms || 900 }; }
    const HOME = V(llDir(25, -64)), HOME_NARROW = V(llDir(25, -82));   // over the Atlantic: the American columns lean out to the left, Europe and Egypt stand on the right
    function homeCam() {
      const fit = (RING_IN + RING_W * 0.6) / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2) * 0.92) * Math.max(1, 1.1 / camera.aspect);
      return { pos: (camera.aspect < 0.8 ? HOME_NARROW : HOME).clone().multiplyScalar(fit), target: new THREE.Vector3() };
    }
    function flyToRegion(r) {
      const d = V(r.c), wide = Math.max(1, 1.1 / camera.aspect);
      if (r.name === OFF_EARTH) { flyCam(d.multiplyScalar(MOON_D + 11 * wide), new THREE.Vector3(), 1100); return; }
      // the view turns about the region itself, from the south, so its columns are seen from the side
      const at = d.clone().multiplyScalar(R + H * 0.3), from = d.addScaledVector(V(frameAt(r.c).north), -0.75).normalize();
      flyCam(from.multiplyScalar((15 + Math.min(0.8, r.theta) * 16) * wide).add(at), at, 1100);
    }
    function flyTo(sid, instant) {
      railRelease(); rail.tween = null;
      const o = M.storyById[sid]._gobj;
      const dist = Math.max(o.pos.length() + 8, Math.min(camera.position.length(), o.pos.length() + 16));
      const p = o.pos.clone().normalize().multiplyScalar(dist);
      if (o.s._ring) p.y += dist * 0.28;
      if (instant) { fly = null; controls.target.set(0, 0, 0); camera.position.copy(p); return; }
      flyCam(p, new THREE.Vector3(), 950);
    }
    // keep the selected story out from under the panel on a wide screen
    let viewShift = 0, viewShiftTarget = 0;
    function applyViewOffset() {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (Math.abs(viewShift) < 0.5) camera.clearViewOffset(); else camera.setViewOffset(w, h, viewShift, 0, w, h);
      camera.updateProjectionMatrix();
    }

    // ================= picking =================
    const tmpV = new THREE.Vector3();
    function occluded(p) {
      const c = camera.position, v = tmpV.copy(p).sub(c);
      const a = v.dot(v), b = 2 * c.dot(v), cc = c.dot(c) - R * R * 0.998;
      const disc = b * b - 4 * a * cc;
      if (disc < 0) return false;
      const t = (-b - Math.sqrt(disc)) / (2 * a);
      return t > 0 && t < 1;
    }
    function pick(clientX, clientY) {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      const fovK = (h / 2) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      let best = null, bestScore = Infinity;
      storyObjs.forEach(o => {
        if (o.target < 0.2 || occluded(o.pos)) return;
        const p = o.pos.clone().project(camera);
        if (p.z > 1 || p.z < -1) return;
        const sx = (p.x + 1) / 2 * w, sy = (1 - p.y) / 2 * h;
        const dist = camera.position.distanceTo(o.pos);
        let reach = Math.max(o.s._tier < 2 ? 11 : 7, sizeOf(o.s) * 0.5 * fovK / dist + 3);
        let d = Math.hypot(sx - clientX, sy - clientY);
        if (o.card && o.show > 0.4) {   // the card above the marker is part of the target
          const q = cardTop(o).project(camera), qx = (q.x + 1) / 2 * w, qy = (1 - q.y) / 2 * h;
          const half = o.cardH * 0.5 * fovK / dist;
          const dx = Math.max(0, Math.abs(qx - clientX) - half * o.card.aspect), dy = Math.max(0, Math.abs(qy - clientY) - half);
          const dc = Math.hypot(dx, dy);
          if (dc < d) { d = dc; reach = Math.max(reach, 8); }
        }
        if (d <= reach) { const sc = d / reach + dist * 0.004 + (o.s._tier < 2 ? 0 : 0.35); if (sc < bestScore) { bestScore = sc; best = o.s.id; } }
      });
      return best;
    }
    let down = null, fingers = 0;
    canvas.addEventListener("pointerdown", e => { if (!active) return; fingers++; down = fingers === 1 ? { x: e.clientX, y: e.clientY } : null; fly = null; keyOrbit.az = keyOrbit.po = 0; cancelTween(); });
    canvas.addEventListener("pointercancel", () => { fingers = Math.max(0, fingers - 1); down = null; });
    canvas.addEventListener("wheel", () => { if (active) cancelTween(); }, { passive: true });
    canvas.addEventListener("pointermove", e => {
      if (!active) return;
      if (e.buttons) { C.hover(null); return; }
      const sid = pick(e.clientX, e.clientY);
      canvas.style.cursor = sid ? "pointer" : "grab";
      C.hover(sid, e.clientX, e.clientY);
    });
    canvas.addEventListener("pointerleave", () => { if (active) C.hover(null); });
    canvas.addEventListener("pointerup", e => {
      fingers = Math.max(0, fingers - 1);
      if (!active || !down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) return;
      const sid = pick(e.clientX, e.clientY);
      if (sid) C.select(sid, { fly: true }); else C.select(null);
    });

    // ================= time window, flatten, reset =================
    const winA = document.getElementById("win-a"), winB = document.getElementById("win-b");
    function syncWindow() {
      let lo = +winA.value, hi = +winB.value;
      if (lo > hi) { const m = lo; lo = hi; hi = m; winA.value = lo; winB.value = hi; }
      state.win = [lo, hi];
      const dual = document.getElementById("win"), at = y => ((y - Y0) / (Y1 - Y0) * 100).toFixed(2) + "%";
      dual.style.setProperty("--a", at(lo)); dual.style.setProperty("--b", at(hi));
      document.getElementById("yr-a").textContent = lo; document.getElementById("yr-b").textContent = hi;
      document.querySelectorAll("#eras button").forEach(btn => btn.classList.toggle("on", +btn.dataset.from === lo && +btn.dataset.to === hi));
      computeTargets();
    }
    function setWindow(lo, hi) { winA.value = lo; winB.value = hi; syncWindow(); }
    {
      [winA, winB].forEach(x => { x.min = Y0; x.max = Y1; x.step = 1; x.addEventListener("input", syncWindow); });
      winA.value = Y0; winB.value = Y1;
      const eraBox = document.getElementById("eras");
      const eraBtn = (id, name, from, to) => {
        const btn = el("button", { class: "btn small", title: from + " to " + to, "data-ctl": "era-" + id }, name);
        btn.dataset.from = from; btn.dataset.to = to;
        btn.addEventListener("click", () => setWindow(from, to));
        eraBox.appendChild(btn);
      };
      eraBtn("all", "All", Y0, Y1);
      ERAS.forEach(e => eraBtn(e.id, e.name, e.from, e.to));
      document.getElementById("undated").addEventListener("change", e => { state.showUndated = e.target.checked; computeTargets(); });
    }
    // Q and E step era by era; from the full window, E starts at the oldest era and Q at the newest
    function stepWindow(dir) {
      const [lo, hi] = state.win;
      const idx = ERAS.findIndex(e => e.from === lo && e.to === hi);
      if (fullWindow()) { const e = dir > 0 ? ERAS[0] : ERAS[ERAS.length - 1]; setWindow(e.from, e.to); return; }
      if (idx >= 0) { const j = idx + dir; if (j < 0 || j >= ERAS.length) setWindow(Y0, Y1); else setWindow(ERAS[j].from, ERAS[j].to); return; }
      const w = hi - lo + 1, nlo = Math.max(Y0, Math.min(Y1 - w + 1, lo + Math.max(1, Math.round(w / 2)) * dir));
      setWindow(nlo, nlo + w - 1);
    }
    const flatBtn = document.getElementById("b-flat");
    const FLAT_ZOOM = (R + 3.2) / (R + LIFT + H + 0.6);
    function setFlat(on, instant) {
      const was = state.tsTarget === 0;
      state.tsTarget = on ? 0 : 1;
      if (was !== on && !instant) {
        const d = camera.position.length() * (on ? FLAT_ZOOM : 1 / FLAT_ZOOM);
        flyCam(camera.position.clone().setLength(Math.max(controls.minDistance + 0.5, Math.min(controls.maxDistance, d))), controls.target, 900);
      }
      flatBtn.classList.toggle("on", on);
      flatBtn.textContent = on ? "Altitude" : "Flatten";
      document.getElementById("ramp-wrap").hidden = !on;
    }
    flatBtn.addEventListener("click", () => setFlat(state.tsTarget !== 0));
    function resetAll() { C.select(null); setFlat(false, true); setWindow(Y0, Y1); const c = homeCam(); flyCam(c.pos, c.target, 1000); }
    document.getElementById("b-reset").addEventListener("click", resetAll);
    {
      const ramp = document.getElementById("ramp");
      ramp.style.background = "linear-gradient(90deg," + RAMP.map(c => "#" + c.getHexString()).join(",") + ")";
      const ax = document.getElementById("rampax");
      [String(Y0), String(ERAS[Math.floor(ERAS.length / 2)].from), String(Y1), "undated grey"].forEach(t => ax.appendChild(el("span", null, t)));
    }

    // ================= keys =================
    const keyOrbit = { az: 0, po: 0, zoom: 0 };
    const held = new Set();
    const ORBIT = { ArrowLeft: 1, ArrowRight: 1, ArrowUp: 1, ArrowDown: 1, KeyW: 1, KeyS: 1 };
    function keydown(e) {
      const c = e.code;
      if (ORBIT[c]) { C.leaveRail(); held.add(c); fly = null; e.preventDefault(); C.usedOnce(); return true; }
      if (c === "KeyQ") { stepWindow(-1); e.preventDefault(); return true; }
      if (c === "KeyE") { stepWindow(1); e.preventDefault(); return true; }
      if (c === "KeyR" || c === "Home") { resetAll(); return true; }
      if (c === "KeyG") { setFlat(state.tsTarget !== 0); return true; }
      return false;
    }
    function keyup(e) { held.delete(e.code); }
    const sph = new THREE.Spherical();
    function keyMotion(dt) {
      const az = (held.has("ArrowLeft") ? -1 : 0) + (held.has("ArrowRight") ? 1 : 0);
      const po = (held.has("ArrowUp") ? -1 : 0) + (held.has("ArrowDown") ? 1 : 0);
      const zm = (held.has("KeyW") ? -1 : 0) + (held.has("KeyS") ? 1 : 0);
      const k = 1 - Math.exp(-dt * 10);
      keyOrbit.az += (az - keyOrbit.az) * k; keyOrbit.po += (po - keyOrbit.po) * k; keyOrbit.zoom += (zm - keyOrbit.zoom) * k;
      // the coast: a cancelled tween's velocity, decaying, so free motion starts where the tween was going
      const c = rail.coast, dec = Math.exp(-dt / 0.35);
      c.th *= dec; c.ph *= dec; c.lr *= dec;
      const coasting = Math.abs(c.th) + Math.abs(c.ph) + Math.abs(c.lr) > 1e-3;
      if (!coasting) c.th = c.ph = c.lr = 0;
      if (Math.abs(keyOrbit.az) + Math.abs(keyOrbit.po) + Math.abs(keyOrbit.zoom) < 1e-3 && !coasting) return;
      sph.setFromVector3(camera.position.clone().sub(controls.target));
      sph.theta += keyOrbit.az * dt * 1.4 + c.th * dt;
      sph.phi = Math.max(0.12, Math.min(Math.PI - 0.12, sph.phi + keyOrbit.po * dt * 1.1 + c.ph * dt));
      sph.radius = Math.max(controls.minDistance, Math.min(controls.maxDistance, sph.radius * Math.exp(keyOrbit.zoom * dt * 1.3 + c.lr * dt)));
      camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(sph));
    }

    // ================= rails: the framing pose orbits the story itself =================
    const rail = { tween: null, vel: { th: 0, ph: 0, lr: 0 }, coast: { th: 0, ph: 0, lr: 0 }, prevSph: null };
    const tsph = new THREE.Spherical();
    function zeroControlInertia() {
      if (controls._sphericalDelta) controls._sphericalDelta.set(0, 0, 0);
      if (controls._panOffset) controls._panOffset.set(0, 0, 0);
      if (typeof controls._scale === "number") controls._scale = 1;
    }
    function railArrive(sid, instant) {
      fly = null; keyOrbit.az = keyOrbit.po = keyOrbit.zoom = 0;
      rail.coast.th = rail.coast.ph = rail.coast.lr = 0;
      zeroControlInertia();
      const o = M.storyById[sid]._gobj, t1 = o.pos.clone();
      const view = camera.position.clone().sub(t1).normalize();
      const endDir = o.dir.clone().addScaledVector(view, 0.5).normalize();
      const dist = state.ts < 0.5 ? 7.5 : 9.5;
      tsph.setFromVector3(endDir.multiplyScalar(dist));
      const s0 = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
      let th1 = tsph.theta;
      while (th1 - s0.theta > Math.PI) th1 -= 2 * Math.PI;
      while (th1 - s0.theta < -Math.PI) th1 += 2 * Math.PI;
      rail.tween = {
        t0: controls.target.clone(), t1,
        a: { r: Math.log(s0.radius), th: s0.theta, ph: s0.phi }, b: { r: Math.log(dist), th: th1, ph: Math.max(0.12, Math.min(Math.PI - 0.12, tsph.phi)) },
        v0: Object.assign({}, rail.vel), start: performance.now(), ms: instant ? 0 : 700
      };
      if (instant) applyTween(performance.now() + 1);
    }
    function applyTween(now) {
      const T = rail.tween;
      const u = T.ms ? Math.min(1, (now - T.start) / T.ms) : 1, e = ease(u);
      // the free-orbit inertia carries on and blends out over 0.3 s, fading to nothing as the tween lands
      const t = (now - T.start) / 1000, drift = (t < 0.3 ? t - t * t / 0.6 : 0.15) * (1 - e);
      controls.target.lerpVectors(T.t0, T.t1, e);
      tsph.radius = Math.exp(T.a.r + (T.b.r - T.a.r) * e + T.v0.lr * drift);
      tsph.theta = T.a.th + (T.b.th - T.a.th) * e + T.v0.th * drift;
      tsph.phi = Math.max(0.05, Math.min(Math.PI - 0.05, T.a.ph + (T.b.ph - T.a.ph) * e + T.v0.ph * drift));
      camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(tsph));
      camera.lookAt(controls.target);
      if (u >= 1) { rail.tween = null; zeroControlInertia(); }
    }
    function cancelTween() {
      if (!rail.tween) return;
      rail.tween = null;
      rail.coast.th = rail.vel.th; rail.coast.ph = rail.vel.ph; rail.coast.lr = rail.vel.lr;
      zeroControlInertia();
    }
    function railRelease() { cancelTween(); }
    function measureVelocity(dt) {
      const sp = new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
      const p = rail.prevSph;
      if (p && dt > 0) {
        let dth = sp.theta - p.theta;
        if (dth > Math.PI) dth -= 2 * Math.PI; else if (dth < -Math.PI) dth += 2 * Math.PI;
        rail.vel.th += (dth / dt - rail.vel.th) * 0.5;
        rail.vel.ph += ((sp.phi - p.phi) / dt - rail.vel.ph) * 0.5;
        rail.vel.lr += ((Math.log(Math.max(1e-3, sp.radius)) - Math.log(Math.max(1e-3, p.radius))) / dt - rail.vel.lr) * 0.5;
      }
      rail.prevSph = sp;
    }
    function nearestStory(betterOnly) {
      const w = canvas.clientWidth, h = canvas.clientHeight, cx = w / 2 - viewShift, cy = h / 2;
      let best = null, bs = Infinity;
      storyObjs.forEach(o => {
        if (o.target < 0.2 || (betterOnly && o.s._tier > 1) || occluded(o.pos)) return;
        const p = o.pos.clone().project(camera);
        if (p.z > 1 || p.z < -1 || Math.abs(p.x) > 1.05 || Math.abs(p.y) > 1.05) return;
        const sc = Math.hypot((p.x + 1) / 2 * w - cx, (1 - p.y) / 2 * h - cy) + 6 * camera.position.distanceTo(o.pos);
        if (sc < bs) { bs = sc; best = o.s.id; }
      });
      return best;
    }
    // the rail never moves the window on its own, but it widens it to take in a story it steps to
    function reveal(sid) {
      const s = M.storyById[sid];
      if (s.years && !(s.years.to >= state.win[0] && s.years.from <= state.win[1])) setWindow(Math.max(Y0, Math.min(state.win[0], s.years.from)), Math.min(Y1, Math.max(state.win[1], s.years.to)));
      if (!s.years && !state.showUndated) { state.showUndated = true; document.getElementById("undated").checked = true; computeTargets(); }
    }

    // ================= labels =================
    const pv = new THREE.Vector3();
    function rectOf(o, w, h, cx, cy) {
      o.getWorldPosition(pv).project(camera);
      const x = (pv.x + 1) / 2 * canvas.clientWidth, y = (1 - pv.y) / 2 * canvas.clientHeight, x0 = x - w * cx, y0 = y - h * cy;
      return { x0, x1: x0 + w, y0, y1: y0 + h };
    }
    const placeSorted = placeLabels.slice().sort((a, b) => b.userData.n - a.userData.n);
    let nameRects = [];
    const pad = document.getElementById("pad");
    function declutter() {
      const taken = cardRects.slice(), top = canvas.clientWidth < 760 ? 104 : 58;
      const w = canvas.clientWidth - viewShift * 2, foot = canvas.clientHeight - (C.onRail() ? 262 : 150);
      const over = (r, t) => r.x0 < t.x1 && r.x1 > t.x0 && r.y0 < t.y1 && r.y1 > t.y0;
      const b = C.touch ? pad.getBoundingClientRect() : null, padRect = b && { x0: b.left - 4, x1: b.right + 4, y0: b.top - 4, y1: b.bottom + 4 };
      if (padRect) taken.push(padRect);   // no name under the touch pad
      const hit = r => r.x0 < 10 || r.x1 > w - 10 || r.y0 < top || r.y1 > foot || taken.some(t => over(r, t));
      regionLabels.forEach(o => {
        if (!o.visible) return;
        const r = rectOf(o, o.element.offsetWidth || 80, o.element.offsetHeight || 28, 0.5, 0.5);
        if (r.y0 < top || r.y1 > foot || (padRect && over(r, padRect))) o.visible = false; else taken.push(r);
      });
      placeSorted.forEach(o => { if (!o.visible) return; const r = rectOf(o, o.userData.w, 14, 0.5, -0.4); if (hit(r)) o.visible = false; else taken.push(r); });
      if (state.ts > 0.6) eraRings.forEach(E => {
        const r = rectOf(E.lbl, E.lbl.element.offsetWidth || 160, 18, E.lbl.center.x, 0.5);
        if (padRect && over(r, padRect)) E.lbl.visible = false; else taken.push(r);
      });
      nameRects = taken;
    }
    function labelCandidates(w, h) {
      const out = [], fovK = (h / 2) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      storyObjs.forEach(o => {
        const s = o.s, sel = s.id === selected;
        if ((o.f < 0.5 && !sel) || s.id === C.hoverSid()) return;
        const dist = camera.position.distanceTo(o.pos);
        const reach = [40, 22, 10][s._tier];
        if (!sel && dist > reach) return;
        if (occluded(o.pos)) return;
        let x, y;
        if (o.card && o.show > 0.4 && o.card.image) {   // the label hangs under the card on screen, as in the corridor
          pv.copy(cardTop(o)).project(camera);
          if (pv.z > 1 || Math.abs(pv.x) > 0.95 || Math.abs(pv.y) > 0.92) return;
          x = (pv.x + 1) / 2 * w; y = (1 - pv.y) / 2 * h + o.cardH * 0.5 * fovK / camera.position.distanceTo(cardTop(o)) + 7;
        } else {
          pv.copy(o.pos).project(camera);
          if (pv.z > 1 || Math.abs(pv.x) > 0.95 || Math.abs(pv.y) > 0.92) return;
          x = (pv.x + 1) / 2 * w; y = (1 - pv.y) / 2 * h + sizeOf(s) * 0.5 * fovK / dist + 5;
        }
        if (y > h - (C.onRail() ? 296 : 175) || y < 60) return;
        if (!sel && nameRects.some(r => x - 58 < r.x1 && x + 58 > r.x0 && y < r.y1 && y + 30 > r.y0)) return;   // no caption over a picture or a name
        out.push({ id: s.id, x, y, rank: (sel ? 100 : 0) + (3 - s._tier) * 10 + s._str * 5 - dist * 0.02 });
      });
      return out;
    }

    // ================= frame =================
    const camDir = new THREE.Vector3(), tiltBack = tilt.clone().invert();
    let lastTs = -1;
    function frame(dt, now) {
      if (fly) {
        const x = Math.min(1, (now - fly.start) / fly.ms), e = ease(x);
        camera.position.lerpVectors(fly.p0, fly.p1, e);
        controls.target.lerpVectors(fly.t0, fly.t1, e);
        if (x >= 1) fly = null;
      }
      if (rail.tween) applyTween(now); else keyMotion(dt);
      state.ts += (state.tsTarget - state.ts) * (1 - Math.exp(-dt * 4));
      if (Math.abs(state.ts - state.tsTarget) < 0.001) state.ts = state.tsTarget;
      if (state.ts !== lastTs) { placeAll(); lastTs = state.ts; }
      const vs = viewShift + (viewShiftTarget - viewShift) * (1 - Math.exp(-dt * 6));
      if (Math.abs(vs - viewShift) > 0.05 || (viewShift !== 0 && Math.abs(vs) < 0.5)) { viewShift = Math.abs(vs - viewShiftTarget) < 0.5 ? viewShiftTarget : vs; applyViewOffset(); }
      controls.minDistance = controls.target.lengthSq() < 0.25 ? R + 2.5 : 3;
      if (!rail.tween) controls.update();
      if (camera.position.length() < R + 0.8) camera.position.setLength(R + 0.8);
      measureVelocity(dt);

      const dist = camera.position.length();
      camDir.copy(camera.position).normalize();
      ringGroup.lookAt(camera.position);
      const ts = state.ts, narrow = canvas.clientWidth < 760;
      eraRings.forEach((E, i) => {
        const r = ((R + LIFT + E.L.b) * ts + R * (1 - ts));
        E.line.scale.setScalar(r * Math.sqrt(Math.max(0, 1 - (r * r) / (dist * dist))));
        E.line.position.set(0, 0, r * r / dist);
        E.line.material.opacity = (E.line.userData.base != null ? E.line.userData.base : 0.5) * ts;
        E.line.visible = ts > 0.05;
        const rm = (R + LIFT + (E.L.a + E.L.b) / 2), rmm = rm * Math.sqrt(Math.max(0, 1 - (rm * rm) / (dist * dist)));
        const low = narrow && C.touch ? 40 : 4, high = narrow && C.touch ? 84 : 66;   // on a phone the names climb above the touch pad
        const ang = THREE.MathUtils.degToRad(low + i * ((high - low) / Math.max(1, LAYERS.length - 1)));
        E.lbl.position.set(Math.cos(ang) * rmm, Math.sin(ang) * rmm, rm * rm / dist);
        E.lbl.visible = ts > 0.6;
        E.lbl.center.set(narrow ? 1 : 0, 0.5);
      });
      // a continent's name gives way close by, where the places carry their own
      regionLabels.forEach(o => { const f = o.userData.off ? (occluded(o.position) ? 0 : 1) : camera.position.distanceTo(o.position) < 27 ? 0 : o.userData.dir.dot(camDir); o.visible = f > 0.35; o.element.style.opacity = Math.min(1, (f - 0.35) * 5).toFixed(2); });
      placeLabels.forEach(o => { o.visible = o.userData.dir.dot(camDir) > 0.4 && camera.position.distanceTo(o.position) < (o.userData.n >= 60 ? 90 : 24); });
      declutter();
      // the ring's name rides its near side
      pv.copy(camera.position).applyQuaternion(tiltBack); pv.y = 0; pv.normalize().applyQuaternion(tilt).multiplyScalar(RING_IN + RING_W + 1.9 - (1 - ts) * (H - 0.6));
      ringLabel.position.copy(pv); ringLabel.visible = !selected && !rail.tween;
      const so = selected && M.storyById[selected]._gobj; selRing.visible = !!so && !(so.show > 0.4);
      if (selRing.visible) { selRing.position.copy(so.pos); selRing.quaternion.copy(camera.quaternion); selRing.scale.setScalar(Math.max(sizeOf(so.s) * 1.2, camera.position.distanceTo(so.pos) * 0.012)); }
      applyFades(dt);
      C.renderer.render(scene, camera);
      labelRenderer.render(scene, camera);
      C.placeLabels(labelCandidates(canvas.clientWidth, canvas.clientHeight));
    }
    function resize(w, h) { camera.aspect = w / h; labelRenderer.setSize(w, h); applyViewOffset(); stars.resize(h, C.renderer.getPixelRatio(), camera.fov); }

    styleStories();
    { const c = homeCam(); camera.position.copy(c.pos); controls.target.copy(c.target); }
    syncWindow();
    placeAll();
    storyObjs.forEach(o => { o.f = o.target; });
    shells.forEach(S => { S.op = S.target; });

    function applyHash(h) {
      if (h.get("flat") === "1") { setFlat(true, true); state.ts = 0; camera.position.multiplyScalar(FLAT_ZOOM); placeAll(); }
      if (h.get("from") || h.get("to")) setWindow(+(h.get("from") || Y0), +(h.get("to") || Y1));
      if (h.get("era")) { const e = M.eraById[h.get("era")]; if (!e) throw new Error("#era=" + h.get("era") + " names no era in the data"); setWindow(e.era.from, e.era.to); }
      if (h.get("region")) {
        const r = REGIONS.find(x => x.name === h.get("region"));
        if (!r) throw new Error("#region=" + h.get("region") + " names no region on the globe");
        flyToRegion(r); camera.position.copy(fly.p1); controls.target.copy(fly.t1); fly = null;
      }
    }

    return {
      name: "globe",
      activate() {
        active = true; controls.enabled = true;
        document.getElementById("glabels").hidden = false;
        resize(canvas.clientWidth, canvas.clientHeight);
      },
      deactivate() { active = false; controls.enabled = false; held.clear(); document.getElementById("glabels").hidden = true; },
      blur() { held.clear(); },
      frame, resize, keydown, keyup, escape: () => false, flyTo, railArrive, railRelease, nearestStory, reveal, applyHash,
      syncCamera() { camera.updateMatrixWorld(); },
      setEmphasis(sid) { focus = sid; computeTargets(); },
      applyVisibility() { computeTargets(); },
      restyle() { styleStories(); },
      setSelected(sid) {
        selected = sid;
        viewShiftTarget = sid && canvas.clientWidth > 760 ? 210 : 0;
        computeTargets();
      },
      setPanelShiftInstant() { viewShift = viewShiftTarget; applyViewOffset(); },
    };
  };
})();
