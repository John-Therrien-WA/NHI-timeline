/* The About overlay: what the page is, how to read it, how to move, how to leave a note, and a box for notes on
   the page as a whole. Opened by the About button, closed by Close, Escape or a click outside the card.
   A reader's first visit gets the welcome card instead (NHI.welcome; remembered in localStorage as
   "nhi-about-seen"; without storage it shows on every visit), which leaves the scene moving behind it. While it is open the controller passes no key to the scene. */
(function () {
  "use strict";
  const NHI = window.NHI = window.NHI || {};
  const SEEN_KEY = "nhi-about-seen";
  function seen() { try { return localStorage.getItem(SEEN_KEY) === "1"; } catch (e) { return false; } }
  function markSeen() { try { localStorage.setItem(SEEN_KEY, "1"); } catch (e) { /* no storage: shown again next visit */ } }

  /* opts: { start: "open" | "closed", where() the reader's view, onOpen() } */
  function about(C, opts) {
    const layer = document.getElementById("about"), card = document.getElementById("about-card");
    // the facts that have a home elsewhere are read from it: the episode count from the data, the tiers from the model
    document.getElementById("about-episodes").textContent = String(Object.keys(C.D.episodes).length);
    const tiers = document.getElementById("about-tiers");
    C.M.TIERS.forEach(T => { const li = C.el("li"); li.appendChild(C.el("b", null, T.name)); li.appendChild(document.createTextNode(": " + T.rule + ".")); tiers.appendChild(li); });
    NHI.notes.mountPage(document.getElementById("about-notes"), C, opts.where);
    function isOpen() { return !layer.hidden; }
    // while the overlay is open the rest of the page is inert, so Tab and Shift+Tab stay inside the card
    let inerted = [];
    function open() {
      if (isOpen()) return;
      inerted = Array.from(document.body.children).filter(n => n !== layer && !n.inert);
      inerted.forEach(n => { n.inert = true; });
      layer.hidden = false; document.body.classList.add("about-open");
      card.scrollTop = 0; card.focus({ preventScroll: true });
      if (opts.onOpen) opts.onOpen();
    }
    function close() {
      if (!isOpen()) return;
      layer.hidden = true; document.body.classList.remove("about-open");
      inerted.forEach(n => { n.inert = false; }); inerted = [];
    }
    document.getElementById("about-close").addEventListener("click", close);
    document.getElementById("btn-about").addEventListener("click", open);
    layer.addEventListener("click", e => { if (e.target === layer) close(); });
    if (opts.start === "open") open();
    return { open, close, isOpen };
  }
  /* opts: { show, fly(), map(), about() }: show false keeps it closed whatever the visit */
  function welcome(C, opts) {
    const box = document.getElementById("welcome"), D = C.D, told = C.M.tierCounts[0] + C.M.tierCounts[1];
    document.getElementById("welcome-p").textContent = D.stories.length.toLocaleString("en") + " stories from " + Object.keys(D.episodes).length +
      " episodes of the podcast American Alchemy and the documents they name. " + told + " of them are told by two or more people.";
    function close() { if (box.hidden) return; box.hidden = true; document.body.classList.remove("welcoming"); markSeen(); }
    document.getElementById("welcome-fly").addEventListener("click", () => { close(); opts.fly(); });
    document.getElementById("welcome-map").addEventListener("click", () => { close(); opts.map(); });
    document.getElementById("welcome-about").addEventListener("click", () => { close(); opts.about(); });
    if (opts.show && !seen()) { box.hidden = false; document.body.classList.add("welcoming"); }
    return { close, isOpen: () => !box.hidden };
  }
  NHI.about = about; NHI.welcome = welcome;
})();
