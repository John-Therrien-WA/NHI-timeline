/* The tunnel and its map. Time runs ahead of the viewer; the angle around the centre line is the kind or
   the region; the rings, centre out, are the tiers, and inside a ring the distance from the centre is the
   score on a log scale. A year's length comes from the stories told by two or more people; the stories told
   once are the star field around them. A story with pictures shows its first one as a card (a well-attested
   one fans up to three), loaded as the story comes near. WASD and QE fly, the arrows look.
   The map (mode "overview", O) is the same tunnel unrolled: time left to right on the same warp, one lane per
   kind or region, the lane names held at the left edge and the eras at the top; drag pans, scroll zooms.
   Links are drawn for one story only, the one pointed at or open.
   NHI.corridor(C) builds the view; C is the controller from app.js. */
(function () {
  "use strict";
  const NHI = window.NHI = window.NHI || {};

  NHI.corridor = function (C) {
    const THREE = C.THREE, M = C.M, D = M.D;
    const BANDS = [[2.3, 5.0], [5.0, 6.8], [7.2, 13.5]];   // radial band of each tier, centre out; the told-once field runs past the ring
    const WARN = new THREE.Color(0xff4d4d), LINK = new THREE.Color(0x9db4ff);
    const R = 11;              // ring radius
    const ENTRY = 10;          // entrance length before the first gate
    const STORY_LEN = 3.4;     // tunnel length a story told by two or more adds to its year
    const ONCE_LEN = 0.1;      // and a story told once
    const YEAR_LEN = 0.6;      // every year's own length, so empty decades compress but never vanish
    const GAP = 10;            // gap before the undated chamber
    const FOG = 0.0125, SIGHT = 170;   // the haze, and how far ahead anything is drawn
    const SPEED = 24, TURN = 1.5, PITCH_MAX = 1.35, GLIDE = 11;
    const MW = 210, MH = 92;   // the map's size in world units
    const MAP_IN = { top: 104, bottom: 150, left: 150, right: 24 };   // screen px the page's furniture covers around the map
    const MORPH_S = 1.25;      // seconds from tunnel to map
    const el = C.el, KIND_COLORS = M.KIND_COLORS, KIND_NAMES = M.KIND_NAMES;
    function angDelta(a, b) { let d = (b - a) % (2 * Math.PI); if (d > Math.PI) d -= 2 * Math.PI; if (d < -Math.PI) d += 2 * Math.PI; return d; }
    const damp = C.damp, ease = C.ease;

    // ---------- layout: density-warped time ----------
    const Y0 = D.eras[0].from, Y1 = D.eras[D.eras.length - 1].to;
    function eraOfYear(y) { for (let i = 0; i < D.eras.length; i++) if (y >= D.eras[i].from && y <= D.eras[i].to) return i; return -1; }
    const better = s => s._tier < 2;   // told by two or more independent people
    const undated = [], yearBins = new Map();
    M.byTime.forEach(s => {
      if (!s.years) { undated.push(s); return; }
      let y = Math.floor((s.years.from + s.years.to) / 2);
      let ei = s.era ? M.eraById[s.era].index : eraOfYear(y);
      if (ei < 0) ei = y < Y0 ? 0 : D.eras.length - 1;   // a year outside every era sits at the nearest end
      const e = D.eras[ei];
      y = Math.min(e.to, Math.max(e.from, y));
      s._year = y;
      if (!yearBins.has(y)) yearBins.set(y, []);
      yearBins.get(y).push(s);
    });
    const yearStart = [], yearLen = [];
    {
      let d = ENTRY;
      for (let y = Y0; y <= Y1; y++) {
        const list = yearBins.get(y) || [], told = list.filter(better).length;
        yearStart.push(d); yearLen.push(YEAR_LEN + STORY_LEN * told + ONCE_LEN * (list.length - told)); d += yearLen[yearLen.length - 1];
      }
    }
    const datedEnd = yearStart[Y1 - Y0] + yearLen[Y1 - Y0];
    const chamberStart = datedEnd + GAP;
    const chamberLen = 24 + undated.filter(better).length * STORY_LEN * 0.6 + undated.filter(s => !better(s)).length * ONCE_LEN * 0.7;
    const totalLen = chamberStart + chamberLen;
    const eraStartD = D.eras.map(e => yearStart[e.from - Y0]);
    function yearToD(yf) {
      const y = Math.floor(yf), i = Math.min(Y1 - Y0, Math.max(0, y - Y0));
      return yearStart[i] + Math.min(1, Math.max(0, yf - y)) * yearLen[i];
    }
    function dToYear(d) {
      let lo = 0, hi = yearStart.length - 1;
      while (lo < hi) { const m = (lo + hi + 1) >> 1; if (yearStart[m] <= d) lo = m; else hi = m - 1; }
      return Y0 + lo;
    }
    function dToReadout(d) {
      if (d < ENTRY) return { year: "Entrance", era: "the tunnel begins at " + Y0 };
      if (d >= datedEnd) return d >= chamberStart ? { year: "Undated", era: "the chamber of " + undated.length + " stories without years" } : { year: String(Y1), era: "end of the dated tunnel" };
      const y = dToYear(d), e = D.eras[eraOfYear(y)], n = (yearBins.get(y) || []).length;
      return { year: String(y), era: (e ? e.name + " (" + e.from + " to " + e.to + ")" : "") + (n ? ", " + n + (n === 1 ? " story" : " stories") + " told about this year" : "") };
    }
    // the better told share a stretch evenly in time order; the told-once are spread over the same stretch on their own
    function spread(list, from, len) {
      [list.filter(better), list.filter(s => !better(s))].forEach(part => part.forEach((s, i) => { s._d = from + (i + 0.5) / part.length * len; }));
    }
    yearBins.forEach((list, y) => spread(list, yearStart[y - Y0], yearLen[y - Y0]));
    spread(undated, chamberStart + 8, chamberLen - 16);

    // ---------- layout: cross-sections ----------
    function makeSectors(keys, weightOf, nameOf) {
      const total = keys.reduce((a, k) => a + weightOf(k), 0), scale = 2 * Math.PI / total;
      const w0 = weightOf(keys[0]) * scale;
      let cum = 0;
      return keys.map(k => {
        const w = weightOf(k) * scale;
        const sec = { key: k, name: nameOf(k), width: w, center: Math.PI / 2 - (cum + w / 2 - w0 / 2), start: Math.PI / 2 + w0 / 2 - cum };
        cum += w; return sec;
      });
    }
    const SECTORS = {
      kind: makeSectors(M.KINDS, () => 1, k => KIND_NAMES[k]),
      region: makeSectors(M.regionKeys, k => M.regionCounts.get(k) + 1.5, k => k),
    };
    const keyOf = { kind: s => s.kind, region: M.regionOf };
    const angleOf = { kind: new Map(), region: new Map() };
    ["kind", "region"].forEach(m => {
      SECTORS[m].forEach(sec => {
        const members = D.stories.filter(s => keyOf[m](s) === sec.key).sort((a, b) => M.hash(a.id + "a" + m) - M.hash(b.id + "a" + m));
        members.forEach((s, i) => angleOf[m].set(s.id, sec.center + ((i + 0.5) / members.length - 0.5) * sec.width * 0.8));
      });
    });
    // inside its tier's band, a story's distance from the centre line is its score on the log scale: nearer is stronger
    function radiusOf(s) {
      const b = BANDS[s._tier], inset = 0.35;
      return b[0] + inset + (1 - s._str) * (b[1] - b[0] - 2 * inset);
    }

    // ---------- three.js scene ----------
    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x05070d, FOG);
    const camera = new THREE.PerspectiveCamera(62, 1, 0.1, 1200);
    const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

    function canvasTex(w, h, draw) {
      const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
      const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4; return tex;
    }
    // the sky behind everything: a deep blue that falls off to black, with a grain that keeps the falloff from banding
    scene.background = canvasTex(1024, 640, (g, w, h) => {
      const gr = g.createRadialGradient(w / 2, h * 0.48, 0, w / 2, h * 0.48, w * 0.62);
      gr.addColorStop(0, "#0d1530"); gr.addColorStop(0.45, "#080d1e"); gr.addColorStop(1, "#04060c");
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
      const im = g.getImageData(0, 0, w, h), px = im.data;
      for (let i = 0; i < px.length; i += 4) { const k = (Math.random() - 0.5) * 5; px[i] += k; px[i + 1] += k; px[i + 2] += k; }
      g.putImageData(im, 0, 0);
    });
    const textTex = new Map();   // one texture per wording and look, shared by every sign that says it
    function textSprite(text, size, color, weight) {
      const key = text + "|" + color + "|" + weight;
      if (!textTex.has(key)) {
        const px = 64, pad = 26, font = (weight || 600) + " " + px + "px system-ui, -apple-system, Segoe UI, sans-serif";
        const meas = document.createElement("canvas").getContext("2d"); meas.font = font;
        const w = Math.ceil(meas.measureText(text).width) + pad * 2, h = px + pad;
        textTex.set(key, { w, h, tex: canvasTex(w, h, g => { g.font = font; g.shadowColor = "rgba(3,5,12,0.95)"; g.shadowBlur = 14; g.fillStyle = color; g.textBaseline = "middle"; g.fillText(text, pad, h / 2 + 2); }) });
      }
      const T = textTex.get(key);
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: T.tex, transparent: true, depthWrite: false, fog: false }));
      sp.scale.set(size * T.w / T.h, size, 1);
      return sp;
    }
    const haloTex = canvasTex(256, 256, (g, w, h) => {
      const gr = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
      gr.addColorStop(0, "rgba(255,255,255,0.85)"); gr.addColorStop(0.2, "rgba(255,255,255,0.32)"); gr.addColorStop(0.55, "rgba(255,255,255,0.07)"); gr.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
    });
    // where the tunnel vanishes, a glow: the reader always sees which way time runs
    const beacon = new THREE.Sprite(new THREE.SpriteMaterial({ map: haloTex, color: 0x5f7dff, transparent: true, opacity: 0.3, depthWrite: false, fog: false, blending: THREE.AdditiveBlending }));
    beacon.scale.setScalar(110); beacon.renderOrder = -1; scene.add(beacon);

    // ---------- signs: rings, gates and lettering, each shown only inside its stretch of the tunnel ----------
    // { o, d, base, near, far, mode }: near is the distance it has faded out at, far where it starts to appear
    const signs = [];
    function sign(o, d, base, near, far, m) { o.position.z = -d; o.visible = false; scene.add(o); signs.push({ o, d, base, near, far, mode: m || null, reach: 0 }); return o; }
    const torus = new Map();
    function ring(radius, dd, color, opacity, tube) {
      const key = radius + "|" + tube;
      if (!torus.has(key)) torus.set(key, new THREE.TorusGeometry(radius, tube, 6, 120));
      return sign(new THREE.Mesh(torus.get(key), new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, fog: false })), dd, opacity, 0.5, 150);
    }
    function text(txt, size, color, weight, x, y, dd, base, near, far, m) { const t = textSprite(txt, size, color, weight); t.position.set(x, y, 0); return sign(t, dd, base, near, far, m); }

    // the lines along the tunnel that part the kinds or the regions, one set per cross-section
    const lanes3 = {};
    ["kind", "region"].forEach(m => {
      const pts = [];
      SECTORS[m].forEach(sec => { const a = sec.start; pts.push(new THREE.Vector3(R * Math.cos(a), R * Math.sin(a), 0), new THREE.Vector3(R * Math.cos(a), R * Math.sin(a), -totalLen)); });
      const g = new THREE.BufferGeometry().setFromPoints(pts);
      lanes3[m] = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x4a5f9c, transparent: true, opacity: 0.4, depthWrite: false })); scene.add(lanes3[m]);
    });
    const gateDepths = [ENTRY].concat(eraStartD.slice(1), [chamberStart]);
    const decadeDepths = [];
    for (let y = Math.ceil((Y0 + 1) / 10) * 10; y <= Y1; y += 10) { const dd = yearStart[y - Y0]; if (gateDepths.every(g => Math.abs(g - dd) > 40)) decadeDepths.push(dd); }
    ["kind", "region"].forEach(m => SECTORS[m].forEach(sec => {
      const a = sec.center, col = m === "kind" ? KIND_COLORS[sec.key] : "#c9d3ee";
      // each name stands outside the ring, set from its near end; reach is how far out it runs, so one cut by the screen's edge is not shown
      const name = (size, dd, base, far) => {
        const t = text(sec.name, size, col, 600, (R + 0.75) * Math.cos(a), (R + 0.9) * Math.sin(a), dd, base, 9, far, m);
        t.center.set(0.5 - 0.5 * Math.cos(a), 0.5); signs[signs.length - 1].reach = Math.abs(t.position.x) + t.scale.x * (0.5 + 0.5 * Math.abs(Math.cos(a)));
      };
      gateDepths.forEach(dd => name(0.72, dd, 0.95, 95)); decadeDepths.forEach(dd => name(0.55, dd, 0.55, 60));
    }));
    function gate(dd, color, title, sub, ink, inkSub) {
      ring(R, dd, color, 0.8, 0.045); ring(R + 0.45, dd, color, 0.28, 0.02); ring(BANDS[1][1], dd, color, 0.16, 0.014);
      text(title, 1.5, ink, 700, 0, 7.9, dd, 1, 13, 120); text(sub, 0.72, inkSub, 500, 0, 6.7, dd, 0.9, 13, 90);
    }
    D.eras.forEach((e, i) => {
      const n = D.stories.filter(s => s._year != null && s._year >= e.from && s._year <= e.to).length;
      gate(i ? eraStartD[i] : ENTRY, 0x9fb8ff, e.name, e.from + " to " + e.to + ", " + n.toLocaleString("en") + (n === 1 ? " story" : " stories"), "#eef2ff", "#a9b8e2");
    });
    gate(chamberStart, 0xd9a37a, "Undated", undated.length.toLocaleString("en") + " stories told without a year", "#f7e4d4", "#cfb098");
    ring(R, totalLen, 0xd9a37a, 0.5, 0.05);
    {
      let last = -1e9;
      for (let y = Y0 + 1; y <= Y1; y++) {
        const dd = yearStart[y - Y0], decade = y % 10 === 0;
        if (D.eras.some(e => e.from === y)) { last = dd; continue; }
        if (dd - last < (decade ? 5 : 9)) continue;   // no two years printed over each other
        ring(R, dd, decade ? 0x5a72b5 : 0x35457a, decade ? 0.55 : 0.32, decade ? 0.028 : 0.018);
        text(String(y), decade ? 1.0 : 0.72, decade ? "#b8c6f0" : "#8393c2", 600, 0, -R + 1.1, dd, decade ? 0.9 : 0.7, 7, 80);
        last = dd;
      }
    }

    // ---------- the stories: one star each, and a card for each one with pictures ----------
    const nodes = new Map(), list = [], pictured = [];
    const cards = NHI.cards(THREE);
    const CARD_AHEAD = 95, CARD_FADE = 30, CARD_BEHIND = 3;
    const dealt = cards.deal(D.stories, (a, b) => Math.abs(a._d - b._d) < CARD_AHEAD), NONE = { pics: [], echo: false };
    const stars = NHI.stars(THREE, D.stories.length); scene.add(stars.points);
    const laneOf = { kind: new Map(), region: new Map() };   // a lane's top edge and height, as shares of the map's height
    ["kind", "region"].forEach(m => {
      // small lanes keep a readable height: half the map is shared evenly, half by the sector's width
      let top = 0; const N = SECTORS[m].length;
      SECTORS[m].forEach(sec => { const h = m === "kind" ? 1 / N : 0.5 / N + 0.5 * sec.width / (2 * Math.PI); laneOf[m].set(sec.key, { sec, top, h }); top += h; });
    });
    const mapX = d => (d / totalLen - 0.5) * MW;
    function mapY(m, s) { const L = laneOf[m].get(keyOf[m](s)); return MH * (0.5 - L.top - L.h * (0.12 + 0.76 * M.hash(s.id + "y"))); }
    D.stories.forEach((s, i) => {
      const kc = new THREE.Color(KIND_COLORS[s.kind]);
      const n = { s, i, pos: new THREE.Vector3(), tun: new THREE.Vector3(), chart: new THREE.Vector3(), kc, size: 1, alpha: 1, glow: 0, mapSize: 1, cur: 1, want: 1, r: 0, shown: true,
        stag: M.hash(s.id + "g"), aK: angleOf.kind.get(s.id), aR: angleOf.region.get(s.id), yK: mapY("kind", s), yR: mapY("region", s),
        ...(dealt.get(s.id) || NONE), cards: [], asked: false, cardH: 0, up: 0, zone: 0, h: 0, covered: false, veil: 0 };
      n.pics.forEach(() => { const c = cards.card(kc); scene.add(c.pic); scene.add(c.frame); n.cards.push(c); });
      nodes.set(s.id, n); list.push(n); if (n.cards.length) pictured.push(n);
    });
    function askCards(n) {
      n.asked = true;
      cards.request(n.pics, (i, entry) => cards.give(n.cards[i], entry));
    }
    // the first card sits on the story; further cards fan to the right, each past the last one's edge, lower and further back
    function placeCards(n) {
      let x = n.pos.x, prevHalf = 0;
      n.cards.forEach((c, i) => {
        const w = c.pic.scale.x, h = c.pic.scale.y;
        if (i) x += prevHalf + h * 0.12 + w / 2;
        prevHalf = w / 2;
        c.pic.position.set(x, n.pos.y - i * n.cards[0].pic.scale.y * 0.18, n.pos.z - i * 0.3);
        c.frame.position.copy(c.pic.position); c.frame.position.z -= 0.02;
      });
    }
    function styleNodes() {
      list.forEach(n => {
        const t = n.s._tier, str = n.s._str;
        n.size = t === 0 ? 0.55 + 0.6 * str : t === 1 ? 0.4 + 0.4 * str : 0.13 + 0.16 * str;
        n.alpha = t === 0 ? 1 : t === 1 ? 0.92 : 0.5 + 0.35 * str;
        n.glow = t === 0 ? 0.55 + 0.35 * str : t === 1 ? 0.4 : 0.22;
        n.mapSize = t === 0 ? 1.15 + 1.1 * str : t === 1 ? 0.95 : 0.36;
        n.cardH = n.cards.length ? (t === 0 ? 2.5 : t === 1 ? 1.9 : 1.4) * (0.75 + 0.25 * str) : 0;
      });
      looksDirty = true;
    }
    let looksDirty = true;

    // ---------- links: the lines of one story, bowed toward the centre line, arcs on the map ----------
    const SEG = 26, maxLinks = Math.max(1, ...D.stories.map(s => M.linksOf(s.id).length));
    const linkGeo = new THREE.BufferGeometry();
    linkGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(maxLinks * SEG * 6), 3));
    linkGeo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(maxLinks * SEG * 6), 3));
    const linkLines = new THREE.LineSegments(linkGeo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.75, depthWrite: false, fog: false }));
    linkLines.frustumCulled = false; linkLines.visible = false; linkLines.renderOrder = 1; scene.add(linkLines);
    const _a = new THREE.Vector3(), _m = new THREE.Vector3();
    function drawLinks() {
      const sid = focusSid || selectedSid, P = linkGeo.attributes.position.array, K = linkGeo.attributes.color.array;
      let v = 0;
      if (sid) {
        const A = nodes.get(sid), mb = morph();
        M.linksOf(sid).forEach(l => {
          const B = nodes.get(l.other); if (!B.shown) return;
          const c = l.relation === "contradicts" ? WARN : LINK, a = A.pos, b = B.pos;
          _m.copy(a).add(b).multiplyScalar(0.5);
          _m.x = _m.x * (0.3 + 0.7 * mb); _m.y = _m.y * (0.3 + 0.7 * mb) + mb * Math.min(16, Math.abs(a.x - b.x) * 0.22 + 2);
          const at = (t, out) => { const u = 1 - t; out.set(u * u * a.x + 2 * u * t * _m.x + t * t * b.x, u * u * a.y + 2 * u * t * _m.y + t * t * b.y, u * u * a.z + 2 * u * t * _m.z + t * t * b.z); return out; };
          for (let k = 0; k < SEG; k++) for (let e = 0; e < 2; e++) {
            const t = (k + e) / SEG, f = 1 - 0.6 * t; at(t, _a);
            P[v * 3] = _a.x; P[v * 3 + 1] = _a.y; P[v * 3 + 2] = _a.z; K[v * 3] = c.r * f; K[v * 3 + 1] = c.g * f; K[v * 3 + 2] = c.b * f; v++;
          }
        });
        linkGeo.attributes.position.needsUpdate = linkGeo.attributes.color.needsUpdate = true;
      }
      linkGeo.setDrawRange(0, v); linkLines.visible = v > 0;
    }

    let angleMode = "kind", angleBlend = 0, angleFrom = 0, angleTo = 0, angleT = 1;
    let selectedSid = null, focusSid = null;
    let mode = "corridor", modeBlend = 0;
    const morph = () => ease(modeBlend);
    const selRing = new THREE.Mesh(new THREE.RingGeometry(1.5, 1.55, 72), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthWrite: false, fog: false }));
    selRing.visible = false; selRing.renderOrder = 7; scene.add(selRing);
    // where a story stands in the tunnel and on the map, for the angle in force
    function layNodes() {
      const e = ease(Math.min(1, Math.max(0, angleBlend)));
      list.forEach(n => {
        const a = n.aK + angDelta(n.aK, n.aR) * e;
        n.tun.set(n.r * Math.cos(a), n.r * Math.sin(a), -n.s._d);
        n.chart.set(mapX(n.s._d), n.yK + (n.yR - n.yK) * e, n.s._tier === 0 ? 0.6 : n.s._tier === 1 ? 0.3 : 0);
      });
      moveNodes();
    }
    // each story leaves for its place on the map a little apart from its neighbours
    function moveNodes() {
      const mb = modeBlend;
      list.forEach(n => {
        if (mb <= 0) n.pos.copy(n.tun); else if (mb >= 1) n.pos.copy(n.chart);
        else n.pos.copy(n.tun).lerp(n.chart, ease(Math.min(1, Math.max(0, mb * 1.35 - n.stag * 0.35))));
        stars.set(n.i, n.pos.x, n.pos.y, n.pos.z);
      });
      drawLinks();
      if (selectedSid) selRing.position.copy(nodes.get(selectedSid).pos);
    }
    styleNodes();
    list.forEach(n => { n.r = radiusOf(n.s); });

    // ---------- legend part: the angle switch and the compass ----------
    const ns = "http://www.w3.org/2000/svg";
    function svgEl(tag, attrs) { const n = document.createElementNS(ns, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); return n; }
    function drawCompass() {
      const svg = document.getElementById("compass");
      svg.innerHTML = "";
      svg.appendChild(svgEl("circle", { r: 34, fill: "none", stroke: "rgba(150,170,220,0.3)" }));
      [BANDS[0][1], BANDS[1][1]].forEach(r => svg.appendChild(svgEl("circle", { r: (34 * r / R).toFixed(1), fill: "none", stroke: "rgba(150,170,220,0.18)", "stroke-dasharray": "2 2" })));
      svg.appendChild(svgEl("circle", { r: 2.5, fill: "#bfd0ff" }));
      SECTORS[angleMode].forEach(sec => {
        const a = sec.start, isKind = angleMode === "kind", n = isKind ? (M.kindCounts[sec.key] || 0) : M.regionCounts.get(sec.key);
        svg.appendChild(svgEl("line", { x1: (30 * Math.cos(a)).toFixed(1), y1: (-30 * Math.sin(a)).toFixed(1), x2: (38 * Math.cos(a)).toFixed(1), y2: (-38 * Math.sin(a)).toFixed(1), stroke: "rgba(150,170,220,0.45)" }));
        const dot = svgEl("circle", { cx: (34 * Math.cos(sec.center)).toFixed(1), cy: (-34 * Math.sin(sec.center)).toFixed(1),
          r: isKind ? 4.5 : (1.8 + 1.1 * Math.sqrt(n)).toFixed(1), fill: isKind ? KIND_COLORS[sec.key] : "#c9d3ee", opacity: isKind ? 1 : 0.8 });
        dot.appendChild(svgEl("title", {})).textContent = sec.name + ", " + n;
        svg.appendChild(dot);
      });
      document.querySelectorAll("#angle-seg button").forEach(b => b.classList.toggle("on", b.dataset.m === angleMode));
      document.getElementById("compass-note").textContent = angleMode === "kind" ? "The angle around you is the kind of story." : "The angle around you is the region; sectors sized by story count.";
    }
    function setAngleMode(m, instant) {
      if (m === angleMode && !instant) return;
      angleMode = m; angleFrom = angleBlend; angleTo = m === "region" ? 1 : 0; angleT = instant ? 1 : 0;
      if (instant) { angleBlend = angleTo; layNodes(); }
      drawCompass(); dressMap();
    }
    document.querySelectorAll("#angle-seg button").forEach(b => b.addEventListener("click", () => setAngleMode(b.dataset.m)));
    drawCompass();

    // ---------- flight ----------
    const START = { pos: new THREE.Vector3(0, 0, 19) };
    const fl = { pos: START.pos.clone(), yaw: 0, pitch: 0, vel: new THREE.Vector3(), yawV: 0, pitchV: 0 };
    let auto = null, glide = 0, pendingScroll = 0, tween = null;
    // the map's camera: the point of the chart under the middle of the screen, and the distance to it
    const mv = { x: 0, y: 0, dist: 100, fit: 100, goal: null, vx: 0, vy: 0 };
    let vw = 1, vh = 1, shift = 0, lift = 0;   // the canvas in px, and how far the story panel pushes the picture aside
    const TANF = Math.tan(camera.fov * Math.PI / 360);
    const perPx = dist => 2 * dist * TANF / vh;
    const phone = () => vw < 760;
    function inset() { return phone() ? { top: 150, bottom: 150, left: 12, right: 12 } : MAP_IN; }
    function fitView() {
      const I = inset(), w = Math.max(200, vw - I.left - I.right - (shiftGoal() * 2)), h = Math.max(150, vh - I.top - I.bottom);
      const dist = phone() ? MH * vh / h / (2 * TANF) : Math.max(MH * vh / h, MW * vh / w) / (2 * TANF), k = perPx(dist);
      return { dist, x: phone() ? -MW / 2 + (w / 2) * k : -(I.left - I.right) / 2 * k, y: (I.top - I.bottom) / 2 * k };
    }
    function clampMap(q) {
      q.dist = Math.min(mv.fit * 1.15, Math.max(9, q.dist));
      q.x = Math.min(MW / 2, Math.max(-MW / 2, q.x)); q.y = Math.min(MH / 2, Math.max(-MH / 2, q.y));
    }
    function mapGo(x, y, dist, instant) {
      const g = { x, y, dist }; clampMap(g);
      if (instant) { Object.assign(mv, g); mv.goal = null; } else mv.goal = g;
      mv.vx = mv.vy = 0;
    }
    function mapHome(instant) { const f = fitView(); mv.fit = f.dist; mapGo(f.x, f.y, f.dist, instant); }
    function mapTo(sid, instant) { const c = nodes.get(sid).chart; mapGo(c.x, c.y, Math.min(mv.dist, 32), instant); }
    // how far the picture rises: over the story sheet on a phone, over the rail's bar on a desk
    const liftGoal = () => phone() && document.body.classList.contains("panel-open") ? vh * 0.24 : C.onRail() && mode === "corridor" ? 60 : 0;
    const shiftGoal = () => document.body.classList.contains("panel-open") && !phone() ? 215 : 0;
    function fwd(yaw, pitch) { return new THREE.Vector3(-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)); }
    function clampFlight() {
      const r = Math.hypot(fl.pos.x, fl.pos.y), rmax = R - 0.7;
      if (r > rmax) {
        fl.pos.x *= rmax / r; fl.pos.y *= rmax / r;
        const nx = fl.pos.x / rmax, ny = fl.pos.y / rmax, vr = fl.vel.x * nx + fl.vel.y * ny;
        if (vr > 0) { fl.vel.x -= vr * nx; fl.vel.y -= vr * ny; }
      }
      const zmin = -(totalLen - 2), zmax = 22;
      if (fl.pos.z < zmin) { fl.pos.z = zmin; fl.vel.z = Math.max(0, fl.vel.z); }
      if (fl.pos.z > zmax) { fl.pos.z = zmax; fl.vel.z = Math.min(0, fl.vel.z); }
      fl.pitch = Math.min(PITCH_MAX, Math.max(-PITCH_MAX, fl.pitch));
    }
    function setMode(m) {
      if (m === mode) return;
      if (m === "overview") { glide = 0; stopAuto(); C.leaveRail(); fl.vel.set(0, 0, 0); mapHome(true); if (selectedSid) mapTo(selectedSid); }
      else if (selectedSid) { const P = storyPose(selectedSid); fl.pos.copy(P.pos); fl.yaw = P.yaw; fl.pitch = P.pitch; }
      else if (mv.dist < mv.fit * 0.7) { fl.pos.set(0, 0, -((mv.x / MW + 0.5) * totalLen - 10)); fl.yaw = fl.pitch = 0; }   // back into the tunnel at the time looked at
      mode = m; C.hover(null); C.onSub();
    }
    function startAuto(pos, yaw, pitch, label) { glide = 0; tween = null; C.leaveRail(); auto = { pos, yaw, pitch, label }; setMode("corridor"); }
    function stopAuto() { auto = null; tween = null; }
    function storyPose(sid) {
      const p = nodes.get(sid).tun, pos = new THREE.Vector3(p.x * 0.45, p.y * 0.45, p.z + 8);
      const dx = p.x - pos.x, dy = p.y - pos.y, dz = p.z - pos.z;
      // the yaw stays continuous so the turn takes the short way round
      return { pos, yaw: fl.yaw + angDelta(fl.yaw, Math.atan2(-dx, -dz)), pitch: Math.atan2(dy, Math.hypot(dx, dz)) };
    }
    function flyTo(sid, instant) {
      if (mode === "overview") { mapTo(sid, instant); return; }
      const P = storyPose(sid);
      if (instant) { stopAuto(); fl.pos.copy(P.pos); fl.yaw = P.yaw; fl.pitch = P.pitch; fl.vel.set(0, 0, 0); setMode("corridor"); return; }
      startAuto(P.pos, P.yaw, P.pitch, "flying to the story");
    }
    function flyToDepth(d) { if (mode === "overview") { mapGo(mapX(d), mv.goal ? mv.goal.y : mv.y, mv.dist); return; } startAuto(new THREE.Vector3(0, 0, -(d - 8)), fl.yaw + angDelta(fl.yaw, 0), 0, "flying"); }
    function resetStart() { if (mode === "overview") { mapHome(); return; } startAuto(START.pos.clone(), fl.yaw + angDelta(fl.yaw, 0), 0, "returning to the start"); }

    // rails: a cubic Hermite move whose start tangent is the free-flight velocity, so the handoff has no jolt
    function herm(p0, p1, m0, s) { const s2 = s * s, s3 = s2 * s; return (2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * m0 + (3 * s2 - 2 * s3) * p1; }
    function hermD(p0, p1, m0, s, dur) { const s2 = s * s; return ((6 * s2 - 6 * s) * p0 + (3 * s2 - 4 * s + 1) * m0 + (6 * s - 6 * s2) * p1) / dur; }
    function railArrive(sid, instant) {
      if (mode === "overview") { mapTo(sid, instant); return; }
      const pose = storyPose(sid);
      if (instant) { tween = null; auto = null; fl.pos.copy(pose.pos); fl.yaw = pose.yaw; fl.pitch = pose.pitch; fl.vel.set(0, 0, 0); fl.yawV = fl.pitchV = 0; setMode("corridor"); return; }
      const dist = fl.pos.distanceTo(pose.pos), dur = 0.7 + Math.min(0.5, dist / 500);
      // the velocity term peaks at a third of the move, so free-flight momentum fades out over about 0.3 s
      const m0 = fl.vel.clone().multiplyScalar(dur); const cap = 2 + dist * 0.6; if (m0.length() > cap) m0.setLength(cap);
      tween = { p0: fl.pos.clone(), p1: pose.pos, m0, y0: fl.yaw, y1: pose.yaw, my: fl.yawV * dur, q0: fl.pitch, q1: pose.pitch, mq: fl.pitchV * dur, t: 0, dur };
      auto = null; glide = 0; pendingScroll = 0; setMode("corridor");
    }
    function stepTween(dt) {
      const T = tween; T.t += dt; const s = Math.min(1, T.t / T.dur);
      fl.pos.set(herm(T.p0.x, T.p1.x, T.m0.x, s), herm(T.p0.y, T.p1.y, T.m0.y, s), herm(T.p0.z, T.p1.z, T.m0.z, s));
      fl.vel.set(hermD(T.p0.x, T.p1.x, T.m0.x, s, T.dur), hermD(T.p0.y, T.p1.y, T.m0.y, s, T.dur), hermD(T.p0.z, T.p1.z, T.m0.z, s, T.dur));
      fl.yaw = herm(T.y0, T.y1, T.my, s); fl.yawV = hermD(T.y0, T.y1, T.my, s, T.dur);
      fl.pitch = herm(T.q0, T.q1, T.mq, s); fl.pitchV = hermD(T.q0, T.q1, T.mq, s, T.dur);
      if (s >= 1) { tween = null; fl.vel.set(0, 0, 0); fl.yawV = fl.pitchV = 0; }
    }
    // releasing keeps the tween's instantaneous velocity in fl.vel, so free flight starts from it
    function railRelease() { tween = null; }
    function nearestStory(betterOnly) {
      let best = null, bs = Infinity;
      if (mode === "overview") {
        list.forEach(n => { if (!n.shown || !better(n.s)) return; const d = Math.hypot(n.pos.x - mv.x, n.pos.y - mv.y); if (d < bs) { bs = d; best = n.s.id; } });
        return best;
      }
      const dir = new THREE.Vector3(); camera.getWorldDirection(dir);
      const v = new THREE.Vector3();
      let near = null, nd = Infinity;
      list.forEach(n => {
        if (!n.shown || (betterOnly && !better(n.s))) return;
        v.copy(n.pos).sub(camera.position);
        const dist = v.length() * (better(n.s) ? 1 : 4); if (dist < nd) { nd = dist; near = n.s.id; }
        const along = v.dot(dir); if (along < 1) return;
        const score = (v.addScaledVector(dir, -along).length() + 0.12 * along) * (better(n.s) ? 1 : 4);
        if (score < bs) { bs = score; best = n.s.id; }
      });
      return best || near;
    }

    // ---------- input ----------
    const canvas = C.canvas;
    let active = false, dragging = null;
    // the story under a point of the screen: a card's own rectangle, else the nearest star within its reach
    const _p = new THREE.Vector3(), _d = new THREE.Vector3();
    function pick(cx, cy) {
      const k = vh / (2 * TANF), chart = modeBlend > 0.5;
      camera.getWorldDirection(_d);
      let best = null, bs = Infinity;
      list.forEach(n => {
        if (!n.shown) return;
        const depth = _p.copy(n.pos).sub(camera.position).dot(_d);
        if (depth < 0.8 || (!chart && depth > SIGHT * 0.6)) return;
        _p.copy(n.pos).project(camera);
        const dx = (_p.x + 1) / 2 * vw - cx, dy = (1 - _p.y) / 2 * vh - cy, px = k / depth;
        if (n.up > 0.4) {
          const c = n.cards[0].pic.scale;
          if (Math.abs(dx) < c.x * px / 2 + 3 && Math.abs(dy) < c.y * px / 2 + 3) { const sc = depth * 0.004 - 1; if (sc < bs) { bs = sc; best = n.s.id; } return; }
        }
        const reach = Math.max(better(n.s) ? 12 : 8, sizeNow(n) * px * 0.6 + 4), d = Math.hypot(dx, dy);
        if (d < reach) { const sc = d / reach + depth * 0.004 + (better(n.s) ? 0 : 0.35); if (sc < bs) { bs = sc; best = n.s.id; } }
      });
      return best;
    }
    // touch: one finger looks (and taps a story), two fingers dragged up or down move along time in the
    // corridor and pinch the map's distance; a second finger ends the one-finger drag and its tap
    const touches = new Map();   // pointerId to its last point
    let twoF = null;
    function twoFingers() { const [a, b] = [...touches.values()]; return { my: (a.y + b.y) / 2, dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)) }; }
    canvas.addEventListener("pointerdown", e => {
      if (!active) return;
      canvas.setPointerCapture(e.pointerId);
      if (e.pointerType === "touch") {
        touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (touches.size >= 2) { dragging = null; canvas.classList.remove("dragging"); C.hover(null); twoF = touches.size === 2 ? twoFingers() : null; return; }
      }
      dragging = { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, moved: false };
    });
    canvas.addEventListener("pointermove", e => {
      if (!active) return;
      if (touches.has(e.pointerId)) {
        touches.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (touches.size >= 2) {
          if (twoF && touches.size === 2) {
            const s = twoFingers(), dy = s.my - twoF.my;
            if (mode === "corridor") { auto = null; tween = null; C.leaveRail(); pendingScroll -= dy * 0.06; }
            else { mv.goal = null; mv.dist *= twoF.dist / s.dist; mv.y += dy * perPx(mv.dist); clampMap(mv); }
            twoF = s; C.usedOnce();
          }
          return;
        }
      }
      if (dragging) {
        const dx = e.clientX - dragging.x, dy = e.clientY - dragging.y;
        dragging.x = e.clientX; dragging.y = e.clientY;
        if (Math.hypot(e.clientX - dragging.sx, e.clientY - dragging.sy) > 5) { dragging.moved = true; canvas.classList.add("dragging"); }
        if (dragging.moved) {
          if (mode === "corridor") { auto = null; tween = null; fl.yaw -= dx * 0.0042; fl.pitch -= dy * 0.0042; }
          else { const k = perPx(mv.dist); mv.goal = null; mv.x -= dx * k; mv.y += dy * k; clampMap(mv); }
          clampFlight(); C.usedOnce();
        }
        return;
      }
      C.hover(pick(e.clientX, e.clientY), e.clientX, e.clientY);
    });
    function release(e, mayClick) {
      touches.delete(e.pointerId);
      if (touches.size < 2) twoF = null;
      if (!active) return;
      const wasClick = mayClick && dragging && !dragging.moved;
      dragging = null; canvas.classList.remove("dragging");
      if (wasClick) { const sid = pick(e.clientX, e.clientY); if (sid) C.select(sid, { fly: true }); }
    }
    canvas.addEventListener("pointerup", e => release(e, true));
    canvas.addEventListener("pointercancel", e => release(e, false));
    canvas.addEventListener("pointerleave", () => { if (active && !dragging) C.hover(null); });
    canvas.addEventListener("wheel", e => {
      if (!active) return;
      e.preventDefault();
      const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
      if (mode === "corridor") { auto = null; tween = null; C.leaveRail(); pendingScroll += dy * 0.06; C.usedOnce(); }
      else {   // zoom toward the pointer: the point of the chart under it stays under it
        const g = mv.goal || { x: mv.x, y: mv.y, dist: mv.dist }, d1 = Math.min(mv.fit * 1.15, Math.max(9, g.dist * Math.exp(dy * 0.0016))), k = perPx(g.dist) - perPx(d1);
        mapGo(g.x + (e.clientX - vw / 2 + shift) * k, g.y - (e.clientY - vh / 2) * k, d1); C.usedOnce();
      }
    }, { passive: false });

    const keys = new Set();
    const MOVE_CODES = ["KeyW", "KeyA", "KeyS", "KeyD", "KeyQ", "KeyE", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"];
    function keydown(e) {
      const c = e.code;
      if (c === "Home" || c === "KeyR") { e.preventDefault(); resetStart(); C.usedOnce(); return true; }
      if (c === "KeyO") { setMode(mode === "overview" ? "corridor" : "overview"); return true; }
      if (c === "KeyC") { setAngleMode(angleMode === "kind" ? "region" : "kind"); return true; }
      if (c === "Space") {
        e.preventDefault();
        if (mode === "overview" || e.repeat) return true;   // a held key is one press
        if (auto || tween) { stopAuto(); glide = 0; }
        else if (!C.onRail()) glide = e.shiftKey ? (glide < 0 ? 1 : -1) : glide ? 0 : 1;   // with Shift it turns the glide round, or starts one back in time
        if (glide) setMode("corridor");
        C.usedOnce(); return true;
      }
      if (c === "PageDown" || c === "PageUp") {
        e.preventDefault();
        const marks = eraStartD.concat([chamberStart]), cur = -fl.pos.z + 8;
        const d = c === "PageDown" ? (marks.find(m => m > cur + 1) ?? cur) : ([...marks].reverse().find(m => m < cur - 1) ?? 0);
        flyToDepth(d); return true;
      }
      if (c === "ShiftLeft" || c === "ShiftRight") { keys.add("Shift"); return true; }
      if (MOVE_CODES.includes(c)) {
        e.preventDefault(); keys.add(c); C.usedOnce();
        if (mode === "overview") { mv.goal = null; return true; }
        auto = null; tween = null;
        if (!c.startsWith("Arrow")) C.leaveRail();   // a flight key leaves the rail; the arrows only look around
        if (c === "KeyW" || c === "KeyS") glide = 0;
        return true;
      }
      return false;
    }
    function keyup(e) { keys.delete(e.code); if (e.key === "Shift") keys.delete("Shift"); }
    function escape() { if (mode === "overview") { setMode("corridor"); return true; } return false; }
    document.getElementById("btn-start").addEventListener("click", resetStart);

    // ---------- emphasis, filters, knob ----------
    // pointing at a story lifts it and what it is linked to; the rest steps back only while a story is open
    const FEW = 80;   // a voice shared by more stories than this (the host's) says nothing about any one of them
    function setEmphasis(focus) {
      focusSid = focus;
      const on = focus || selectedSid, share = on ? M.sharing(on) : null, few = share && share.size <= FEW ? share : null;
      const linked = new Set(on ? M.linksOf(on).map(r => r.other) : []);
      list.forEach(n => { const id = n.s.id; n.want = !on ? 1 : id === on ? 2 : linked.has(id) ? 1.7 : few && few.has(id) ? 1.35 : selectedSid ? 0.5 : 1; });
      drawLinks();
    }
    function applyVisibility() { list.forEach(n => { n.shown = M.isVisible(n.s); }); looksDirty = true; drawLinks(); drawMinimapStatic(); }
    function restyle() { styleNodes(); drawMinimapStatic(); }   // the radii follow s._str through the frame loop
    function setSelected(sid) {
      selectedSid = sid;
      setEmphasis(focusSid);
      if (sid) selRing.position.copy(nodes.get(sid).pos);
    }

    // ---------- minimap ----------
    const mm = document.getElementById("minimap"), mmTip = document.getElementById("mm-tip");
    const mmStatic = document.createElement("canvas");
    let mmW = 0, mmH = 0, mmDpr = 1;
    const MM_PAD = 4, MM_TOP = 20;   // the names' row, and under it the playhead's mark
    function mmX(d) { return MM_PAD + d / totalLen * (mmW - 2 * MM_PAD); }
    function mmD(x) { return Math.min(totalLen - 4, Math.max(0, (x - MM_PAD) / (mmW - 2 * MM_PAD) * totalLen)); }
    function drawMinimapStatic() {
      if (!mmW) return;
      mmStatic.width = mmW * mmDpr; mmStatic.height = mmH * mmDpr;
      const g = mmStatic.getContext("2d"); g.setTransform(mmDpr, 0, 0, mmDpr, 0, 0);
      g.clearRect(0, 0, mmW, mmH);
      const laneTop = MM_TOP, laneH = mmH - laneTop - 13;
      g.fillStyle = "rgba(255,255,255,0.03)"; g.fillRect(mmX(0), laneTop, mmX(totalLen) - mmX(0), laneH);
      D.eras.forEach((e, i) => {
        const x0 = mmX(eraStartD[i]), x1 = mmX(i + 1 < D.eras.length ? eraStartD[i + 1] : datedEnd);
        g.fillStyle = i % 2 ? "rgba(159,184,255,0.06)" : "rgba(159,184,255,0.12)"; g.fillRect(x0, laneTop, x1 - x0, laneH);
        g.fillStyle = "rgba(159,184,255,0.8)"; g.fillRect(x0, laneTop - 2, 1, laneH + 2);
        g.font = "600 10.5px system-ui, sans-serif"; g.fillStyle = "#b6c3e8"; g.textBaseline = "alphabetic";
        // a name too long for its stretch keeps only where the era starts ("Roswell to Blue Book": "Roswell"), or is left out
        const txt = [e.name, e.name.split(" to ")[0]].find(t => g.measureText(t).width <= x1 - x0 - 10);
        if (txt) g.fillText(txt, x0 + 4, laneTop - 10);
      });
      { const x0 = mmX(chamberStart), x1 = mmX(totalLen);
        g.fillStyle = "rgba(217,163,122,0.12)"; g.fillRect(x0, laneTop, x1 - x0, laneH);
        g.fillStyle = "rgba(217,163,122,0.9)"; g.fillRect(x0, laneTop - 2, 1, laneH + 2);
        g.font = "600 10.5px system-ui, sans-serif"; g.fillStyle = "#e5c6ad"; g.fillText("Undated", x0 + 4, laneTop - 10); }
      // the told-once as a silhouette rising from the foot, the better told as dots above it
      const cols = Math.max(40, Math.floor((mmW - 2 * MM_PAD) / 3)), bins = new Float32Array(cols);
      D.stories.forEach(s => { if (!better(s) && M.isVisible(s)) bins[Math.min(cols - 1, Math.floor(s._d / totalLen * cols))]++; });
      const top = Math.max(1, ...bins), sm = i => ((bins[i - 1] || 0) + 2 * bins[i] + (bins[i + 1] || 0)) / 4;
      g.beginPath(); g.moveTo(mmX(0), laneTop + laneH);
      for (let i = 0; i < cols; i++) g.lineTo(mmX((i + 0.5) / cols * totalLen), laneTop + laneH - Math.sqrt(sm(i) / top) * laneH * 0.62);
      g.lineTo(mmX(totalLen), laneTop + laneH); g.closePath();
      const sil = g.createLinearGradient(0, laneTop, 0, laneTop + laneH); sil.addColorStop(0, "rgba(140,165,240,0.42)"); sil.addColorStop(1, "rgba(140,165,240,0.10)");
      g.fillStyle = sil; g.fill();
      D.stories.forEach(s => {
        if (!better(s) || !M.isVisible(s)) return;
        g.fillStyle = KIND_COLORS[s.kind]; g.globalAlpha = s._tier ? 0.6 : 0.95;
        g.beginPath(); g.arc(mmX(s._d), laneTop + laneH * (0.12 + 0.5 * M.hash(s.id + "m")), s._tier ? 1.4 : 1.6 + 1.3 * s._str, 0, 2 * Math.PI); g.fill();
      });
      g.globalAlpha = 1;
      g.font = "10px system-ui, sans-serif"; g.fillStyle = "#6f7ca3"; g.textBaseline = "top";
      let lastX = -1e9;
      for (let y = Math.ceil(Y0 / 10) * 10; y <= Y1; y += 10) {
        const x = mmX(yearStart[y - Y0]);
        g.fillStyle = "rgba(150,170,220,0.35)"; g.fillRect(x, laneTop + laneH, 1, 3);
        if (x - lastX > 34) { g.fillStyle = "#8391bb"; g.fillText(String(y), Math.max(1, x - 11), laneTop + laneH + 2); lastX = x; }
      }
      mmLast = "";
    }
    let mmLast = "";
    function drawMinimap() {
      if (!mmW) return;
      const camD = -camera.position.z, look = new THREE.Vector3(); camera.getWorldDirection(look);
      const key = camD.toFixed(1) + "|" + look.z.toFixed(2) + "|" + mode + "|" + mv.x.toFixed(1) + "|" + mv.dist.toFixed(1) + "|" + vw;
      if (key === mmLast) return; mmLast = key;
      const g = mm.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, mm.width, mm.height); g.drawImage(mmStatic, 0, 0);
      g.setTransform(mmDpr, 0, 0, mmDpr, 0, 0);
      const laneTop = MM_TOP, laneH = mmH - laneTop - 13;
      if (mode === "overview") {   // the stretch of time the map shows
        const half = vw / 2 * perPx(mv.dist), a = mmX(Math.max(0, ((mv.x - half) / MW + 0.5) * totalLen)), b = mmX(Math.min(totalLen, ((mv.x + half) / MW + 0.5) * totalLen));
        g.fillStyle = "rgba(255,255,255,0.09)"; g.fillRect(a, laneTop, b - a, laneH);
        g.strokeStyle = "rgba(255,255,255,0.55)"; g.lineWidth = 1; g.strokeRect(a + 0.5, laneTop + 0.5, b - a - 1, laneH - 1); return;
      }
      const x = mmX(Math.max(0, Math.min(totalLen, camD)));
      const reach = 90 * Math.max(0.15, Math.abs(look.z)) / totalLen * (mmW - 2 * MM_PAD), dir = look.z <= 0 ? 1 : -1;
      const grad = g.createLinearGradient(x, 0, x + dir * reach, 0);
      grad.addColorStop(0, "rgba(255,255,255,0.28)"); grad.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = grad; g.fillRect(Math.min(x, x + dir * reach), laneTop, reach, laneH);
      g.fillStyle = "#ffffff"; g.fillRect(x - 1, laneTop - 3, 2, laneH + 4);
      g.beginPath(); g.moveTo(x - 5, laneTop - 7); g.lineTo(x + 5, laneTop - 7); g.lineTo(x, laneTop - 1); g.closePath(); g.fill();
    }
    function resizeMinimap() {
      const r = mm.getBoundingClientRect(); mmDpr = Math.min(2, window.devicePixelRatio || 1);
      if (!r.width) return;
      mmW = Math.max(50, Math.round(r.width)); mmH = Math.round(r.height);
      mm.width = mmW * mmDpr; mm.height = mmH * mmDpr;
      drawMinimapStatic(); drawMinimap();
    }
    let mmDrag = false;
    function mmJump(e) { const r = mm.getBoundingClientRect(); flyToDepth(mmD(e.clientX - r.left)); C.usedOnce(); }
    mm.addEventListener("pointerdown", e => { mmDrag = true; mm.setPointerCapture(e.pointerId); mmJump(e); });
    mm.addEventListener("pointermove", e => {
      const r = mm.getBoundingClientRect(), ro = dToReadout(mmD(e.clientX - r.left));
      mmTip.textContent = ro.year + (/^\d/.test(ro.year) ? ", " + ro.era.split(" (")[0] : "");
      mmTip.style.display = "block"; mmTip.style.left = e.clientX + "px"; mmTip.style.top = (r.top - 6) + "px";
      if (mmDrag) mmJump(e);
    });
    mm.addEventListener("pointerup", () => { mmDrag = false; });
    mm.addEventListener("pointerleave", () => { mmTip.style.display = "none"; });

    // ---------- captions: the better told from afar, the told-once only near ----------
    const tmpV = new THREE.Vector3(), camDir = new THREE.Vector3();
    function labelCandidates() {
      camera.getWorldDirection(camDir);
      const out = [], chart = modeBlend > 0.5, k = vh / (2 * TANF);
      if (modeBlend > 0.02 && modeBlend < 0.98) return out;
      // the cards on screen: a caption never crosses a picture that stands before its own story
      const rects = [];
      pictured.forEach(n => {
        if (n.up < 0.3 || !n.shown) return;
        const z = tmpV.copy(n.pos).sub(camera.position).dot(camDir); if (z < 0.5) return;
        tmpV.copy(n.pos).project(camera);
        const c = n.cards[0].pic.scale, w = c.x * k / z / 2, h = c.y * k / z / 2, x = (tmpV.x + 1) / 2 * vw, y = (1 - tmpV.y) / 2 * vh;
        rects.push({ id: n.s.id, z, x0: x - w, x1: x + w, y0: y - h, y1: y + h });
      });
      const railTop = C.onRail() ? vh - 262 : vh;   // the rail's own card stands over the middle of the bar
      const foot = vh - (phone() ? 130 : 146), side = chart ? inset().left + 70 : 0, open = vw - shiftGoal() * 2;
      const far = chart ? [60, 34, 17] : [62, 34, 9];
      list.forEach(n => {
        const t = n.s._tier, sel = n.s.id === selectedSid;
        if (!n.shown || n.s.id === C.hoverSid() || (sel && !chart)) return;
        const ahead = tmpV.copy(n.pos).sub(camera.position).dot(camDir);
        if (ahead < 2.5 || (ahead > far[t] && !sel)) return;
        tmpV.copy(n.pos).project(camera);
        if (Math.abs(tmpV.x) > 0.97 || Math.abs(tmpV.y) > 0.95) return;
        const drop = (n.up > 0.3 ? n.cards[0].pic.scale.y * 0.5 : sizeNow(n) * 0.5) * k / ahead;
        const x = (tmpV.x + 1) / 2 * vw, y = (1 - tmpV.y) / 2 * vh + drop + 5;
        if (y > foot - 34 || (y > railTop - 34 && Math.abs(x - open / 2) < 370) || y < (chart ? inset().top + 6 : 96) || x < side || x > open - 60) return;
        if (rects.some(r => r.id !== n.s.id && (r.z < ahead + 6 || chart) && r.x0 < x + 80 && r.x1 > x - 80 && r.y0 < y + 32 && r.y1 > y)) return;
        out.push({ id: n.s.id, x, y, a: Math.min(1, (far[t] - ahead) / (far[t] * 0.35)) * smooth(2.5, 5, ahead) || (sel ? 1 : 0),
          rank: (sel ? 100 : 0) + (3 - t) * 6 + n.s._str * 6 - ahead * (chart ? 0.02 : 0.22) });
      });
      return out;
    }

    // ---------- the map's own furniture: lines in the scene, names held at the edges of the screen ----------
    const chart = new THREE.Group(); chart.visible = false; scene.add(chart);
    const heads = document.getElementById("mapheads");
    let laneHeads = [], eraHeads = [];
    const chartLine = new THREE.LineBasicMaterial({ color: 0x5f78c4, transparent: true, opacity: 0, depthWrite: false, fog: false });
    const chartEra = new THREE.LineBasicMaterial({ color: 0x9fb8ff, transparent: true, opacity: 0, depthWrite: false, fog: false });
    function dressMap() {
      chart.children.slice().forEach(o => { chart.remove(o); o.geometry.dispose(); });
      heads.innerHTML = "";
      const L = [...laneOf[angleMode].values()], pts = [];
      [0].concat(L.map(l => l.top + l.h)).forEach(t => { const y = MH * (0.5 - t); pts.push(new THREE.Vector3(-MW / 2, y, -0.5), new THREE.Vector3(MW / 2, y, -0.5)); });
      chart.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), chartLine));
      const marks = eraStartD.map((d, i) => ({ d: i ? d : 0, end: i + 1 < eraStartD.length ? eraStartD[i + 1] : datedEnd, name: D.eras[i].name, sub: D.eras[i].from + " to " + D.eras[i].to }))
        .concat([{ d: chamberStart, end: totalLen, name: "Undated", sub: "no year given" }]);
      const ep = []; marks.forEach(m => ep.push(new THREE.Vector3(mapX(m.d), -MH / 2, -0.4), new THREE.Vector3(mapX(m.d), MH / 2 + 3, -0.4)));
      chart.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(ep), chartEra));
      laneHeads = L.map(l => { const e = el("div", { class: "lanehead" }, l.sec.name); e.style.color = angleMode === "kind" ? KIND_COLORS[l.sec.key] : "#d5def8"; heads.appendChild(e); return { e, y: MH * (0.5 - l.top - l.h / 2) }; });
      eraHeads = marks.map(m => { const e = el("div", { class: "erahead" }); e.appendChild(el("b", null, m.name)); e.appendChild(el("span", null, m.sub)); heads.appendChild(e); return { e, x0: mapX(m.d), x1: mapX(m.end) }; });
    }
    dressMap();
    function placeHeads(show) {
      heads.style.opacity = show.toFixed(2); heads.hidden = show < 0.02;
      if (heads.hidden) return;
      const k = 1 / perPx(mv.dist), I = inset(), sx = x => vw / 2 - shift + (x - mv.x) * k, sy = y => vh / 2 - lift - (y - mv.y) * k;
      const right = vw - shiftGoal() * 2;
      heads.classList.toggle("close", sx(-MW / 2) < I.left - 6 || sy(MH / 2) < I.top - 6);   // zoomed in: the sheet runs under the names, so they get a ground
      laneHeads.forEach(h => { const y = sy(h.y), on = y > I.top - 4 && y < vh - I.bottom + 14; h.e.style.display = on ? "" : "none"; if (on) h.e.style.transform = "translate(" + (phone() ? 8 : Math.max(16, sx(-MW / 2) - 128)).toFixed(1) + "px," + (phone() ? y - 16 : y - 9).toFixed(1) + "px)"; });
      eraHeads.forEach(h => {
        const a = Math.max(I.left - (phone() ? 4 : 0), sx(h.x0)), b = Math.min(right - 8, sx(h.x1)), on = b - a > 56;
        h.e.style.display = on ? "" : "none";
        if (on) { h.e.style.transform = "translate(" + (a + 7).toFixed(1) + "px," + Math.max(I.top - 2, sy(MH / 2) - 2).toFixed(1) + "px) translateY(-100%)"; h.e.style.maxWidth = (b - a - 9).toFixed(0) + "px"; }
      });
    }

    // ---------- frame ----------
    const vTarget = new THREE.Vector3(), fwdH = new THREE.Vector3(), rightH = new THREE.Vector3();
    const look = new THREE.Vector3(), lookMap = new THREE.Vector3(), posMap = new THREE.Vector3();
    const yearEl = document.getElementById("year"), eraEl = document.getElementById("era-name"), statusEl = document.getElementById("status");
    let lastReadout = "", lastStatus = "";
    // a star's size now: on the map it grows slower than the zoom, so a close look spreads the stars apart
    const mapGrow = () => Math.pow(mv.dist / mv.fit, 0.6);
    let grow = 1;
    // a picture mostly behind another gives its place back to its star: the nearer keeps it in the tunnel, the better told on the map
    let coverTick = 0;
    function coverCards(kpx, chart) {
      if (coverTick++ % 8) return;
      const taken = [], first = n => n.s.id === selectedSid ? 1 : 0, depth = n => camera.position.z - n.pos.z;
      pictured.filter(n => { if (n.zone > 0 && n.shown) return true; n.covered = false; return false; })
        .sort((a, b) => first(b) - first(a) || (chart ? a.s._tier - b.s._tier || b.s._score - a.s._score : depth(a) - depth(b))).forEach(n => {
          tmpV.copy(n.pos).project(camera);
          const h = n.h * kpx / Math.max(0.5, depth(n)), w = h * n.cards[0].aspect, x = tmpV.x * vw / 2, y = tmpV.y * vh / 2;
          const r = { x0: x - w / 2, x1: x + w / 2, y0: y - h / 2, y1: y + h / 2 };
          const under = taken.reduce((a, t) => a + Math.max(0, Math.min(r.x1, t.x1) - Math.max(r.x0, t.x0)) * Math.max(0, Math.min(r.y1, t.y1) - Math.max(r.y0, t.y0)), 0) / (w * h);
          n.covered = !first(n) && under > (chart ? 0.08 : 0.22) * (n.covered ? 0.5 : 1);
          if (!n.covered && n.zone > 0.4) taken.push(chart || n.s._tier > 1 ? r : { x0: Math.min(r.x0, x - 75), x1: Math.max(r.x1, x + 75), y0: r.y0 - 38, y1: r.y1 });   // with the room of its caption
        });
    }
    function sizeNow(n) { const mb = morph(), e = n.cur > 1 ? 1 + (n.cur - 1) * 0.4 : 1; return (n.size * (1 - mb) + n.mapSize * grow * mb) * e; }
    function frame(dt, now) {
      const k = c => keys.has(c) ? 1 : 0;
      if (mode === "corridor") {
        const yawIn = k("ArrowLeft") - k("ArrowRight"), pitchIn = k("ArrowUp") - k("ArrowDown");
        fl.yawV += (yawIn * TURN - fl.yawV) * damp(10, dt);
        fl.pitchV += (pitchIn * TURN * 0.8 - fl.pitchV) * damp(10, dt);
        fl.yaw += fl.yawV * dt; fl.pitch += fl.pitchV * dt;
        fwdH.set(-Math.sin(fl.yaw), 0, -Math.cos(fl.yaw)); rightH.set(Math.cos(fl.yaw), 0, -Math.sin(fl.yaw));
        vTarget.set(0, 0, 0).addScaledVector(fwdH, k("KeyW") - k("KeyS")).addScaledVector(rightH, k("KeyD") - k("KeyA"));
        vTarget.y += k("KeyQ") - k("KeyE");
        if (vTarget.lengthSq() > 1) vTarget.normalize();
        vTarget.multiplyScalar(SPEED * (keys.has("Shift") ? 2.5 : 1));
        if (glide && !auto) vTarget.z -= glide * GLIDE * (keys.has("Shift") ? 2.5 : 1);
        fl.vel.lerp(vTarget, damp(5, dt));
        fl.pos.addScaledVector(fl.vel, dt);
        const take = pendingScroll * damp(8, dt); pendingScroll -= take; fl.pos.z -= take;
        if (auto) {
          const a = damp(3.2, dt);
          fl.pos.lerp(auto.pos, a); fl.yaw += (auto.yaw - fl.yaw) * a; fl.pitch += (auto.pitch - fl.pitch) * a;
          if (fl.pos.distanceTo(auto.pos) < 0.04 && Math.abs(auto.yaw - fl.yaw) < 0.002 && Math.abs(auto.pitch - fl.pitch) < 0.002) auto = null;
        }
        if (tween) stepTween(dt);
        clampFlight();
        if (glide > 0 && fl.pos.z <= -(totalLen - 2.5) || glide < 0 && fl.pos.z >= START.pos.z) glide = 0;
      } else {
        const px = k("ArrowRight") + k("KeyD") - k("ArrowLeft") - k("KeyA"), py = k("ArrowUp") + k("KeyW") - k("ArrowDown") - k("KeyS"), zm = k("KeyE") - k("KeyQ");
        const v = mv.dist * 0.9; mv.vx += (px * v - mv.vx) * damp(9, dt); mv.vy += (py * v - mv.vy) * damp(9, dt);
        if (mv.goal) {
          const a = damp(7, dt); mv.x += (mv.goal.x - mv.x) * a; mv.y += (mv.goal.y - mv.y) * a; mv.dist += (mv.goal.dist - mv.dist) * a;
          if (Math.abs(mv.goal.dist - mv.dist) + Math.abs(mv.goal.x - mv.x) + Math.abs(mv.goal.y - mv.y) < 0.02) mv.goal = null;
        } else { mv.x += mv.vx * dt; mv.y += mv.vy * dt; mv.dist *= Math.exp(-zm * 1.2 * dt); clampMap(mv); }
      }
      const toward = mode === "overview" ? 1 : 0, morphing = modeBlend !== toward;
      if (morphing) modeBlend = toward ? Math.min(1, modeBlend + dt / MORPH_S) : Math.max(0, modeBlend - dt / MORPH_S);
      const mb = morph();
      const g1 = mapGrow(); if (Math.abs(g1 - grow) > 1e-4) { grow = g1; if (mb > 0) looksDirty = true; }

      const sg = shiftGoal(); if (shift !== sg) { shift += (sg - shift) * damp(8, dt); if (Math.abs(sg - shift) < 0.4) shift = sg; applyShift(); }
      const lg = liftGoal(); if (lift !== lg) { lift += (lg - lift) * damp(8, dt); if (Math.abs(lg - lift) < 0.4) lift = lg; applyShift(); }
      look.copy(fwd(fl.yaw, fl.pitch)); camera.position.copy(fl.pos);
      if (mb > 0) { posMap.set(mv.x, mv.y, mv.dist); lookMap.set(0, 0, -1); camera.position.lerp(posMap, mb); look.lerp(lookMap, mb).normalize(); }
      camera.lookAt(look.add(camera.position)); camera.updateMatrixWorld();
      scene.fog.density = FOG * (1 - mb); stars.fog(FOG * (1 - mb));

      if (angleT < 1) { angleT = Math.min(1, angleT + dt / 1.1); angleBlend = angleFrom + (angleTo - angleFrom) * angleT; layNodes(); }
      // the trust knob moves a story's radius inside its tier's band; the move is animated
      let moved = false;
      list.forEach(n => { const want = radiusOf(n.s), d = want - n.r; if (d === 0) return; if (Math.abs(d) > 1e-3) n.r += d * damp(6, dt); else n.r = want; moved = true; });
      if (moved) layNodes(); else if (morphing) moveNodes();
      if (morphing) looksDirty = true;

      const camZ = camera.position.z;
      // signs: only the stretch in sight is drawn, each fading in from afar and out as the reader reaches it
      const angE = ease(Math.min(1, Math.max(0, angleBlend)));
      signs.forEach(S => {
        const a = camZ + S.d;
        if (mb > 0.98 || a < S.near * 0.5 || a > S.far) { S.o.visible = false; return; }
        const f = smooth(S.near * 0.5, S.near * 1.3, a) * (1 - smooth(S.far * 0.55, S.far, a)) * (1 - mb) * (S.mode ? (S.mode === "kind" ? 1 - angE : angE) : 1)
          * (S.reach ? 1 - smooth(0.95, 1.05, S.reach / (a * TANF * camera.aspect)) : 1);
        S.o.visible = f > 0.01; S.o.material.opacity = S.base * f;
      });
      lanes3.kind.material.opacity = 0.4 * (1 - angE) * (1 - mb); lanes3.region.material.opacity = 0.4 * angE * (1 - mb);
      lanes3.kind.visible = angE < 0.99 && mb < 0.98; lanes3.region.visible = angE > 0.01 && mb < 0.98;
      beacon.position.set(0, 0, camZ - 150); beacon.material.opacity = 0.3 * (1 - mb); beacon.visible = mb < 0.98;
      chart.visible = mb > 0.02; chartLine.opacity = 0.3 * mb; chartEra.opacity = 0.42 * mb;

      // the looks: written only while something is changing
      const kc = damp(10, dt);
      let easing = false;
      list.forEach(n => { const d = n.want - n.cur; if (d === 0) return; if (Math.abs(d) < 0.004) n.cur = n.want; else n.cur += d * kc; easing = true; });
      const all = looksDirty || easing; looksDirty = false;
      if (all) list.forEach(dress);
      // the pictures: near the reader in the tunnel, and on the map once zoomed in far enough to be seen
      const kpx = vh / (2 * TANF), selAhead = selectedSid && mb < 0.5 ? camZ - nodes.get(selectedSid).pos.z : 0;
      coverCards(kpx, mb > 0.5);
      pictured.forEach(n => {
        const ahead = camZ - n.pos.z, e = n.cur;
        let zone, h = n.cardH;
        if (mb > 0.5) {
          h *= 0.85 * Math.sqrt(grow); const px = h * kpx / mv.dist;
          const seen = Math.abs(n.pos.x - mv.x) < vw * 0.6 * perPx(mv.dist) && Math.abs(n.pos.y - mv.y) < vh * 0.6 * perPx(mv.dist);
          zone = seen ? smooth(27, 30, px) * (modeBlend >= 1 ? 1 : 0) : 0;
        } else {
          h = Math.min(h, (n.s.id === selectedSid ? 0.36 : 0.24) * vh * Math.max(0.5, ahead) / kpx);   // a near card never fills the view
          zone = Math.min(1, Math.max(0, (CARD_AHEAD - ahead) / CARD_FADE)) * smooth(0.5, CARD_BEHIND, ahead) * (mb > 0 ? Math.max(0, 1 - mb * 3) : 1);
          if (selAhead > 0 && n.s.id !== selectedSid) zone *= smooth(selAhead - 1, selAhead + 3, ahead);   // nothing stands before the open story
        }
        if (n.echo && n.s.id !== selectedSid) zone = 0;   // a neighbour shows this photograph already
        if (!n.asked && (zone > 0 || (mb === 0 && ahead < CARD_AHEAD + 40 && ahead > 0))) askCards(n);
        n.zone = zone; n.h = h;
        const veil = n.covered ? 1 : 0; n.veil = Math.abs(veil - n.veil) < 0.01 ? veil : n.veil + (veil - n.veil) * damp(9, dt);
        zone *= 1 - n.veil;
        const op = n.shown ? zone : 0, light = e < 1 ? 0.3 + 0.7 * e : 1;
        const up = n.cards[0].image ? zone : 0;
        if (op <= 0 && n.up === 0) return;
        n.cards.forEach((c, i) => cards.setCard(c, h * (e > 1 ? 1 + (e - 1) * 0.12 : 1) * (i ? 0.62 : 1), c.image ? op * (i ? smooth(1.75, 2, e) : 1) : 0, light));
        placeCards(n);
        if (up !== n.up) { n.up = up; dress(n); }
      });
      stars.near(selAhead > 0 ? Math.max(1.5, selAhead * 0.6) : 1.5);   // no star swells in front of the open story
      stars.flush();
      selRing.visible = !!selectedSid && nodes.get(selectedSid).up < 0.5;
      if (selRing.visible) { const n = nodes.get(selectedSid), depth = Math.max(1, camera.position.distanceTo(n.pos)); selRing.scale.setScalar(Math.max(sizeNow(n) * 0.75, depth * 0.016)); selRing.quaternion.copy(camera.quaternion); selRing.material.opacity = 0.7 + 0.2 * Math.sin(now / 400); }

      const ro = mode === "overview" ? { year: "Map", era: C.touch ? "drag to move, pinch to zoom, tap a story" : "drag to move, scroll to zoom, click a story" } : dToReadout(-fl.pos.z + 8);
      const rk = ro.year + ro.era;
      if (rk !== lastReadout) { yearEl.textContent = ro.year; eraEl.textContent = ro.era; lastReadout = rk; }
      const stop = C.touch ? "Glide" : "Space";
      const st = auto ? "" : glide ? (glide > 0 ? "flying on, " : "flying back, ") + stop + " pauses" : "";
      if (st !== lastStatus) { statusEl.textContent = st; statusEl.style.display = st ? "inline-block" : "none"; lastStatus = st; }

      C.renderer.render(scene, camera);
      C.placeLabels(labelCandidates());
      placeHeads(smooth(0.75, 1, modeBlend));
      drawMinimap();
    }
    const _c = new THREE.Color();
    function dress(n) {
      const e = n.cur, mb = morph();
      _c.copy(n.kc); if (e > 1) _c.lerp(new THREE.Color(1, 1, 1), Math.min(0.35, (e - 1) * 0.35));
      const a = n.shown ? Math.min(1, n.alpha * (e < 1 ? e : 1) + (e > 1 ? (e - 1) * 0.5 : 0)) : 0;
      stars.look(n.i, _c, sizeNow(n), a * (1 - n.up * 0.999), n.glow * (1 - 0.35 * mb) * (e > 1 ? 1 + (e - 1) * 0.5 : 1));
    }
    function applyShift() { if (shift || lift) camera.setViewOffset(vw, vh, shift, lift, vw, vh); else camera.clearViewOffset(); camera.updateProjectionMatrix(); }
    layNodes();

    new ResizeObserver(() => resizeMinimap()).observe(document.getElementById("minimap"));   // the bar narrows when a story opens
    function resize(w, h) {
      vw = w; vh = h; camera.aspect = w / h; applyShift(); stars.resize(h, C.renderer.getPixelRatio(), camera.fov);
      const f = fitView(), was = Math.abs(mv.dist - mv.fit) < 0.5; mv.fit = f.dist; if (was) mapGo(f.x, f.y, f.dist, true);
      looksDirty = true; requestAnimationFrame(resizeMinimap);
    }

    // hash keys this view reads: d, year, yaw, pitch, angle, mode
    function applyHash(h) {
      if (h.has("angle")) { const a = h.get("angle"); if (a !== "kind" && a !== "region") throw new Error("the link asks for angle " + JSON.stringify(a) + "; expected kind or region."); setAngleMode(a, true); }
      if (h.has("d")) fl.pos.z = -(parseFloat(h.get("d")) - 8);
      if (h.has("year")) fl.pos.z = -(yearToD(parseFloat(h.get("year"))) - 8);
      if (h.has("yaw")) fl.yaw = parseFloat(h.get("yaw"));
      if (h.has("pitch")) fl.pitch = parseFloat(h.get("pitch"));
      clampFlight();
      if (h.get("mode") === "map") { setMode("overview"); modeBlend = 1; moveNodes(); looksDirty = true; }
    }
    function syncCamera() {   // used before a rail snap from a fresh hash, so nearestStory sees the pose
      camera.position.copy(fl.pos); camera.lookAt(fl.pos.clone().add(fwd(fl.yaw, fl.pitch))); camera.updateMatrixWorld();
    }

    return {
      name: "corridor", sub: () => mode === "overview" ? "map" : "tunnel", setSub: m => setMode(m === "map" ? "overview" : "corridor"), glide: () => { setMode("corridor"); if (!C.onRail()) glide = 1; },
      activate() { active = true; requestAnimationFrame(resizeMinimap); },
      deactivate() { active = false; heads.hidden = true; keys.clear(); dragging = null; touches.clear(); twoF = null; },
      blur() { keys.clear(); },
      frame, resize, keydown, keyup, escape, flyTo, railArrive, railRelease, nearestStory, setEmphasis,
      applyVisibility, restyle, setSelected, applyHash, syncCamera, reveal() {}, setPanelShiftInstant() { shift = shiftGoal(); lift = liftGoal(); applyShift(); },
    };
  };
})();
