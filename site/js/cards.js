/* Picture cards: a story's photograph standing in for its star in the corridor and above its marker
   on the globe. A story with `images` shows its first picture (the one marked `lead`, else a picture of the thing itself before a
   stand-in, and among those the place at the time, then a person picture, an object, an artwork, the place today) as a camera-facing card with a thin frame in the kind's
   colour; a well-attested story with more pictures fans one or two smaller ones beside it. The
   textures are loaded lazily, when a view asks for a story that has come near, and downscaled
   through a canvas to CARD_PX on the long side, so a phone is never asked for the full image
   folder at once. A picture that cannot be drawn (a page opened from disk cannot put its own images
   into WebGL) is reported once on the console and the story keeps its star. Several stories may carry the
   same photograph (one source); deal() keeps neighbours from showing it twice.
   NHI.cards(THREE) returns { pictures(s), deal(stories, close), request(pics, onEach), card(kc), setCard(card, h, op, light), give(card, entry) }. */
(function () {
  const NHI = window.NHI = window.NHI || {};
  const CARD_PX = 384;
  const KIND_RANK = { "place-then": 0, person: 1, object: 2, artwork: 3, "place-now": 4 };
  const FAN = [3, 2, 1];                  // pictures shown per tier (well-attested, told-by-several, told-once)

  NHI.cards = function (THREE) {
    const textures = new Map();           // file -> { tex, aspect } | "loading" | "failed"
    const waiting = new Map();            // file -> [callbacks]
    let frameTex = null;

    function ranked(s) {
      if (!Array.isArray(s.images)) return [];
      return s.images.slice().sort((a, b) => (b.lead === true) - (a.lead === true) || (a.stand_in === true) - (b.stand_in === true) || (KIND_RANK[a.kind] ?? 9) - (KIND_RANK[b.kind] ?? 9));
    }
    function pictures(s) { return ranked(s).slice(0, FAN[s._tier]); }

    /* The pictures of every story, so that no two close ones show the same photograph: the stronger story keeps it
       (one marked `lead` before all), the other shows its next picture. A story left with none of its own is an
       echo: it keeps its pictures, for the view to show only when it is open. Map of story id to { pics, echo }. */
    function deal(stories, close) {
      const out = new Map(), shown = new Map();   // shown: photograph's source -> the stories that show it
      const led = s => ranked(s)[0].lead === true;
      stories.filter(s => ranked(s).length).sort((a, b) => led(b) - led(a) || a._tier - b._tier || b._score - a._score).forEach(s => {
        const all = ranked(s), own = all.filter(p => !(shown.get(p.source) || []).some(o => close(o, s))), echo = !own.length;
        const pics = (echo ? all : own).slice(0, FAN[s._tier]);
        out.set(s.id, { pics, echo });
        if (!echo) pics.forEach(p => { if (!shown.has(p.source)) shown.set(p.source, []); shown.get(p.source).push(s); });
      });
      return out;
    }

    function load(file, cb) {
      const have = textures.get(file);
      if (have && have !== "loading") { if (have !== "failed") cb(have); return; }
      if (have === "loading") { waiting.get(file).push(cb); return; }
      textures.set(file, "loading"); waiting.set(file, [cb]);
      const img = new Image();
      const done = (res) => {
        textures.set(file, res);
        const cbs = waiting.get(file) || []; waiting.delete(file);
        if (res !== "failed") cbs.forEach(f => f(res));
      };
      img.onload = () => {
        try {
          const k = CARD_PX / Math.max(img.naturalWidth, img.naturalHeight);
          const w = Math.max(1, Math.round(img.naturalWidth * Math.min(1, k))), h = Math.max(1, Math.round(img.naturalHeight * Math.min(1, k)));
          const c = document.createElement("canvas"); c.width = w; c.height = h;
          const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, w, h);   // a see-through picture would show its frame
          g.drawImage(img, 0, 0, w, h);
          const tex = new THREE.CanvasTexture(c);
          tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
          done({ tex, aspect: w / h });
        } catch (e) {
          console.warn("cards: " + file + " cannot be drawn (" + e.message + "); the story keeps its star");
          done("failed");
        }
      };
      img.onerror = () => { console.warn("cards: " + file + " did not load; the story keeps its star"); done("failed"); };
      img.src = file;
    }

    /* Ask for pictures once; onEach(i, { tex, aspect, image }) gets each as it arrives, with its own
       place in picture order, so a slow picture never takes a neighbour's card. */
    function request(pics, onEach) {
      pics.forEach((image, i) => load(image.file, res => onEach(i, { tex: res.tex, aspect: res.aspect, image })));
    }

    function frameTexture() {
      if (frameTex) return frameTex;
      const c = document.createElement("canvas"); c.width = c.height = 32;
      const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, 32, 32);
      frameTex = new THREE.CanvasTexture(c); frameTex.colorSpace = THREE.SRGBColorSpace;
      return frameTex;
    }

    /* A card: the picture sprite and, behind it, a frame sprite in the kind's colour. Both start
       invisible; setCard sizes and shows them. */
    function card(kc) {
      const pic = new THREE.Sprite(new THREE.SpriteMaterial({ map: null, transparent: true, depthWrite: false }));
      const frame = new THREE.Sprite(new THREE.SpriteMaterial({ map: frameTexture(), color: kc.clone(), transparent: true, depthWrite: false }));
      pic.visible = frame.visible = false;
      pic.renderOrder = 6; frame.renderOrder = 5; pic.material.fog = frame.material.fog = false;
      return { pic, frame, kc: kc.clone(), aspect: 1, image: null };
    }

    /* light under 1 darkens a card that steps back: it stays solid, so nothing shows through it. While a card fades,
       its frame goes first, or the kind's colour would tint the picture. */
    function setCard(c, h, op, light) {
      const w = h * c.aspect, pad = h * 0.018;
      c.pic.scale.set(w, h, 1); c.frame.scale.set(w + 2 * pad, h + 2 * pad, 1);
      c.pic.material.opacity = op; c.frame.material.opacity = op * op * op * 0.85;
      c.pic.material.color.setScalar(light ?? 1); c.frame.material.color.copy(c.kc).multiplyScalar(light ?? 1);
      c.pic.visible = c.frame.visible = op > 0.01;
    }

    function give(c, entry) { c.pic.material.map = entry.tex; c.pic.material.needsUpdate = true; c.aspect = entry.aspect; c.image = entry.image; }

    return { pictures, deal, request, card, setCard, give };
  };
})();
