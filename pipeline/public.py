"""The public copy of the page: one static folder that any plain web server can serve, for a public site.

    .venv/bin/python -m pipeline.public --out <folder> [--root DIR]
    .venv/bin/python -m pipeline.public --hosts

Run after `build`. The private artifact is built as before by the desktop-app kit from site/app.json; this stage
reads the same page and data and edits neither. Built data that is not what data/ holds now (`stale`: a story taken out, reworded or given other
pictures since) stops the run, so nothing withdrawn goes public. What it writes:

- index.html: site/index.html with a title (the app's name in site/app.json), the Open Graph title and description,
  no kit/ scripts, an import map that names the served three.js, and two passages of the About overlay that differ
  here: how to leave a note (this copy saves none) and, at the foot, that the pictures are scaled down, with the links
  to the sister page and to legal/. Each edit finds its place by a tag, an id or a heading and stops the run when the
  page no longer has it exactly once.
- the scripts and the style site/app.json lists, data.json and plain.json (compact). No data.js, plain.js, assets.json
  or kit/. app.js has the CDN taken out of its one message that names it.
- images/<owner>/<n>.webp: every free-licensed picture, at most PICTURE_PX on the long side, never enlarged, its
  colour profile kept (a grey one is dropped: a WebP is always colour). A fair-use picture leaves the data with its caption and credit, and its
  file is not copied; a story that had no other shows as any story without one. The credit, licence and source of
  every other stay in data.json, where the panel shows them.
- three/: three.js and the addons the page imports, from the npm package at THREE_NPM, each file checked against
  THREE_SHA256, with the package's licence. A file the folder already holds with the right hash is not fetched again.
- legal/index.html: site/public/legal.html.

Pictures are made by `cwebp`, which writes the same bytes for the same input within one version: the version is held in
CWEBP_VERSION and another is refused, since it would change every picture of a folder kept in git.

The folder is new, empty, or an earlier build (its index.html says so); in an earlier build a file this run does not
write is removed. At the end the whole folder is read back from disk (`problems`) and any finding exits non-zero: a
picture that is not free-licensed, a picture nothing names, a file that is not the build's, a missing one, a name
starting with `_` or `.`, a Markdown file, front matter, a path on one machine, an address of another site that the
page would load by itself, an address starting with `/`, a robots tag, a browser-storage key legal/ does not name.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

from . import images
from .common import MACHINE_PATH, REPO, Root, load_json

PAGE = REPO / "site"  # the page's own files are the repo's, whatever the data root
LEGAL = "public/legal.html"  # under PAGE

# The long side of a public picture. A story's single picture is drawn in the panel at most about 390 px wide and 280 px high, so
# 720 px fills it at two device pixels a point for all but the widest shapes; lettering in a scan is visibly softer at 560
# and no better at 800, which weighs a sixth more. The cards scale down to less.
PICTURE_PX = 720
PICTURE_QUALITY = 78
CWEBP_VERSION = "1.6.0"

THREE_NPM = "https://cdn.jsdelivr.net/npm/three@0.170.0/"  # what the page's import map names
THREE_HOST = "cdn.jsdelivr.net"
THREE_DIR = "three/"
THREE_ADDONS = "examples/jsm/"
THREE_LICENCE = "LICENSE"
THREE_SHA256 = {  # path in the package: the sha256 of its bytes
    "build/three.module.js": "ce1fa418de16a19495a9f72495580e3015d7745c296d3ce0485897f902ddedfb",
    THREE_ADDONS + "controls/OrbitControls.js": "80efaadea4f8a636a65fb0bd08bfef62f3d93a0bb94e2e7500f23176c5c07f4e",
    THREE_ADDONS + "renderers/CSS2DRenderer.js": "7de0bb70e3c1d6da58416353ed7140a7a7743ece99d73b56eb62bc2dd79bfed5",
    THREE_LICENCE: "4c40a1ef62450b857c3b2aaf294936304cd552d965fbcd9d32d4c5bcf4ba4454",
}

GENERATOR = '<meta name="generator" content="NHI timeline, pipeline.public">'  # marks a folder as this stage's
NOTES_TO = "send it through the contact form (its link is in About)"  # js/notes.js: what to do with a copied note
NOTES_TEXT = ('<p>Open a story and write in Notes at the bottom of its panel: a source, a correction, another telling, or just what '
              'you think of it. For the page as a whole, use the box below. This page saves no notes: the button copies your note, '
              'and the <a href="../contact.html">contact form</a> takes it from there. A person reads it before anything changes.</p>')
ABOUT_FOOT = ('    <section>\n'
              '      <p>The pictures are scaled down from their originals. Each one\'s credit, licence and source stand beside it in its story.</p>\n'
              '      <p><a href="../told-twice/">Told Twice</a> &nbsp; <a href="legal/">Impressum and privacy</a></p>\n'
              '    </section>\n')

# words in a licence that say it is none, or that it forbids a use a public page makes (a copy, scaled)
NOT_FREE = re.compile(r"fair[ -]use|all rights reserved|no free licen[cs]e|non-?commercial|no-?deriv|\bNC\b|\bND\b", re.I)
OUTSIDE = re.compile(r"^\s*(?:[a-z][a-z0-9+.-]*:|//)", re.I)
STORAGE_KEY = re.compile(r"\bnhi-[a-z-]+[a-z]\b")
TEXT_SUFFIXES = (".html", ".js", ".css", ".json", ".txt")


def swap(text: str, pattern: str, new: str, what: str, count: int | None = 1) -> str:
    """`text` with every match of `pattern` replaced by `new` as written; refused unless there are `count` of them
    (None: one or more)."""
    out, n = re.subn(pattern, lambda m: new, text, flags=re.S)
    if (n == 0) if count is None else (n != count):
        raise SystemExit(f"public: the page has {n} of {what}, expected {'at least one' if count is None else count}: "
                         "the page changed, so change this stage with it")
    return out


# ---------- the page ----------

def page_sources() -> dict[str, Path]:
    """{served path: file} of the scripts and the style site/app.json lists; the data files and the asset map aside."""
    listed = load_json(PAGE / "app.json")["files"]
    return {to: PAGE / src for to, src in sorted(listed.items()) if not to.endswith(".json")}


def public_page(text: str) -> str:
    """site/index.html as the public copy has it."""
    title = html.escape(load_json(PAGE / "app.json")["name"])
    found = re.findall(r'<meta name="description" content="([^"]+)">', text)
    if len(found) != 1:
        raise SystemExit(f"public: the page has {len(found)} description tags, expected 1")
    text = swap(text, r"</head>", f'<title>{title}</title>\n<meta property="og:title" content="{title}">\n'
                f'<meta property="og:description" content="{found[0]}">\n<meta property="og:type" content="website">\n{GENERATOR}\n</head>', "</head>")
    text = swap(text, r'<script src="kit/[^"]*"></script>\n', "", "the kit's script tags", None)
    imports = importmap(text)
    if off := [v for v in imports.values() if not v.startswith(THREE_NPM)]:
        raise SystemExit(f"public: the page's import map names {off}, not {THREE_NPM}: set THREE_NPM and THREE_SHA256 to what the page uses")
    moved = {k: "./" + THREE_DIR + v.removeprefix(THREE_NPM) for k, v in imports.items()}
    text = swap(text, r'(?<=<script type="importmap">).*?(?=</script>)', "\n" + json.dumps({"imports": moved}, indent=2) + "\n", "the import map")
    text = swap(text, r"<body ", f'<body data-notes-to="{html.escape(NOTES_TO)}" ', "<body ")
    text = swap(text, r"(?<=<h3>How to leave a note</h3>)\s*<p>.*?</p>", "\n      " + NOTES_TEXT, 'the paragraph under "How to leave a note"')
    return swap(text, r'(?<=<div id="about-notes" class="notes"></div>\n    </section>\n)', ABOUT_FOOT, "the end of the About overlay's notes section")


def importmap(text: str) -> dict[str, str]:
    m = re.findall(r'<script type="importmap">(.*?)</script>', text, re.S)
    if len(m) != 1:
        raise SystemExit(f"public: the page has {len(m)} import maps, expected 1")
    return json.loads(m[0])["imports"]


def public_script(name: str, text: str) -> str:
    if name == "app.js":
        text = swap(text, rf" from {re.escape(THREE_HOST)}(?= within)", "", "the message that three.js did not load")
        text = swap(text, r"The page needs that CDN to draw\.", "The page needs it to draw.", "the message that three.js did not load")
    return text


def addon_problem(scripts: dict[str, str]) -> str | None:
    """The addons the scripts import are exactly those THREE_SHA256 holds."""
    asked = {THREE_ADDONS + x for t in scripts.values() for x in re.findall(r'''["']three/addons/([^"']+)["']''', t)}
    held = {k for k in THREE_SHA256 if k.startswith(THREE_ADDONS)}
    return None if asked == held else f"the page imports the addons {sorted(asked)}, THREE_SHA256 holds {sorted(held)}: make them equal"


# ---------- the data and the pictures ----------

def picture_blocks(data: dict):
    """(where, block) of every picture in the data: the stories' and the people's headshots."""
    for s in data["stories"]:
        for x in s["images"]:
            yield f"story {s['id']}", x
    for pid, p in data["people"].items():
        if p["image"]:
            yield f"person {pid}", p["image"]


def stale(root: Root, data: dict, plain: dict) -> list[str]:
    """What the built data says otherwise than the repo's files: the stories held, their words and their pictures, the
    headshots. A story taken out or reworded since the last build must not go public in its old form."""
    stories, people = root.load_dir(root.stories), root.load_dir(root.people)
    now, faces = images.blocks(root, stories, root.story_aliases(stories), people)
    words = lambda s: ([s.get(k) or None for k in ("title", "claims", "years", "place", "place_text", "kind")],
                       [(t["teller"], t.get("quote"), t.get("difference")) for t in s["tellings"]],
                       [(e.get("by"), e.get("text")) for e in s.get("discussion", [])])
    built = {s["id"]: s for s in data["stories"]}
    out = [f"story {sid} (in one alone)" for sid in sorted(set(built) ^ set(stories))]
    for sid in sorted(set(built) & set(stories)):
        if words(built[sid]) != words(stories[sid]) or plain.get(sid) != (stories[sid].get("plain") or None):
            out.append(f"story {sid} (its words)")
        elif built[sid]["images"] != now.get(sid, []):
            out.append(f"story {sid} (its pictures)")
    return out + [f"person {pid} (the headshot)" for pid, p in data["people"].items() if p["image"] != faces.get(pid)]


def public_data(root: Root, data: dict) -> tuple[dict, dict[str, Path], int]:
    """(the data with the free-licensed pictures alone, each naming its public copy; {public path: source file}; the
    number left out)."""
    copies: dict[str, Path] = {}
    dropped = 0

    def public(x: dict | None) -> dict | None:
        nonlocal dropped
        if x is None:
            return None
        if x["licence_kind"] == "fair-use":
            dropped += 1
            return None
        to = str(Path(x["file"]).with_suffix(".webp"))
        copies[to] = root.site / x["file"]
        return {**x, "file": to}

    out_stories = [{**s, "images": [y for x in s["images"] if (y := public(x))]} for s in data["stories"]]
    out_people = {pid: {**p, "image": public(p["image"])} for pid, p in data["people"].items()}
    return {**data, "stories": out_stories, "people": out_people}, copies, dropped


@functools.cache
def cwebp() -> str:
    tool = shutil.which("cwebp")
    if not tool:
        raise SystemExit(f"public: cwebp is not on the path; it makes the pictures (libwebp {CWEBP_VERSION})")
    version = subprocess.run([tool, "-version"], capture_output=True, text=True, check=True).stdout.split("\n")[0].strip()
    if version != CWEBP_VERSION:
        raise SystemExit(f"public: cwebp is version {version}, the pictures were made with {CWEBP_VERSION}: another version may change "
                         "the bytes of every picture; set CWEBP_VERSION to accept that")
    return tool


def picture(source: Path) -> bytes:
    """The public copy of a picture, as WebP bytes."""
    data = source.read_bytes()
    size = images.dimensions(data)
    if size is None:
        raise SystemExit(f"public: {source.name} in {source.parent.name} is no JPEG or PNG")
    w, h = size
    scale = [] if max(w, h) <= PICTURE_PX else ["-resize", str(PICTURE_PX), "0"] if w >= h else ["-resize", "0", str(PICTURE_PX)]

    def encode(metadata: str) -> bytes:
        run = subprocess.run([cwebp(), "-quiet", "-q", str(PICTURE_QUALITY), "-m", "6", "-metadata", metadata, *scale, str(source), "-o", "-"],
                             capture_output=True)
        if run.returncode != 0 or run.stdout[8:12] != b"WEBP":
            raise SystemExit(f"public: cwebp failed on {source.parent.name}/{source.name}: {run.stderr.decode(errors='replace').strip()}")
        return run.stdout

    out = encode("icc")
    # the profile chunk follows the 30 bytes of header; bytes 16 to 20 of a profile name its colour space
    if out[30:34] == b"ICCP" and out[38 + 16:38 + 20] == b"GRAY":
        out = encode("none")
    return out


# ---------- reading the folder back ----------

class Addresses(HTMLParser):
    """What a page names: `loads` (what a browser fetches by itself), `links` (what a press opens), `robots`, `title`."""

    def __init__(self, text: str):
        super().__init__()
        self.loads: list[str] = []
        self.links: list[str] = []
        self.robots = False
        self.title = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.title = self.title or tag == "title"
        self.robots = self.robots or (tag == "meta" and (a.get("name") or "").lower() == "robots")
        for key in ("src", "srcset", "poster", "data") + (("href",) if tag not in ("a", "area") else ()):
            if a.get(key):
                self.loads.append(a[key])
        if tag in ("a", "area", "form"):
            self.links += [a[k] for k in ("href", "action") if a.get(k)]


def served(data: dict) -> set[str]:
    """Every file a build with this data holds."""
    three = {THREE_DIR + (k + ".txt" if k == THREE_LICENCE else k) for k in THREE_SHA256}
    return {"index.html", "legal/index.html", "data.json", "plain.json"} | set(page_sources()) | three | {x["file"] for _, x in picture_blocks(data)}


def problems(out: Path) -> list[str]:
    """Everything that keeps the folder from being served to the public, read from disk; none when it is fit."""
    data = load_json(out / "data.json")
    bad: list[str] = []
    for where, x in picture_blocks(data):
        if x["licence_kind"] != "free" or not (x["licence"] or "").strip() or NOT_FREE.search(x["licence"]):
            bad.append(f"{where}: {x['file']} has no free licence ({x['licence_kind']}: {x['licence']})")
        if not (x["credit"] or "").strip() or not (x["source"] or "").strip():
            bad.append(f"{where}: {x['file']} has no credit or no source")
    have = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    want = served(data)
    bad += [f"{name}: not a file of the build" + (", or a picture nothing names" if name.startswith("images/") else "") for name in sorted(have - want)]
    bad += [f"{name}: missing" for name in sorted(want - have)]
    keys: set[str] = set()
    for name in sorted(have):
        if any(part.startswith(("_", ".")) for part in name.split("/")) or name.endswith(".md"):
            bad.append(f"{name}: a name the public site does not serve")
        if not name.endswith(TEXT_SUFFIXES):
            continue
        text = (out / name).read_text(encoding="utf-8")
        if text.startswith("---"):
            bad.append(f"{name}: starts with front matter")
        if m := MACHINE_PATH.search(text):
            bad.append(f"{name}: holds {m.group(0)!r}, a path on one machine")
        if name.startswith(THREE_DIR):
            continue
        if name.endswith(".js"):
            keys |= set(STORAGE_KEY.findall(text))
        if name.endswith((".js", ".css", ".html")):
            loads = re.findall(r'''(?:\b(?:import|importScripts|fetch)\s*\(\s*["']|\b(?:from|import)\s*["']|@import\s*["']|\burl\(\s*["']?)([^"')\s]+)''', text) if not name.endswith(".html") else []
            if name.endswith(".html"):
                page = Addresses(text)
                loads = page.loads
                bad += [f"{name}: links to {x!r}; an address of this site is written relative" for x in page.links
                        if x.startswith("/") or "wildanimalmusic.com" in x]
                if page.robots:
                    bad.append(f"{name}: has a robots tag")
                if not page.title:
                    bad.append(f"{name}: has no title")
            bad += [f"{name}: loads {x!r}, which is not a relative address" for x in loads
                    if x.startswith("/") or (OUTSIDE.match(x) and not x.startswith("data:"))]
            if THREE_HOST in text:
                bad.append(f"{name}: names {THREE_HOST}")
    if "index.html" in have:
        bad += [f"index.html: the import map names {v!r}, not a file of this folder" for v in importmap((out / "index.html").read_text(encoding="utf-8")).values()
                if not v.startswith("./") or not (out / v).exists()]
    if "legal/index.html" in have:
        told = set(STORAGE_KEY.findall((out / "legal/index.html").read_text(encoding="utf-8")))
        if told != keys:
            bad.append(f"legal/index.html names the browser-storage keys {sorted(told)}, the scripts use {sorted(keys)}")
    return bad


# ---------- the run ----------

def run(root: Root, out: Path, fetch=images.download) -> dict:
    """Write the public copy to `out` and read it back; any problem exits non-zero. Returns the counts."""
    index = out / "index.html"
    earlier = index.is_file() and GENERATOR in index.read_text(encoding="utf-8")
    if out.exists() and not earlier and any(out.iterdir()):
        raise SystemExit(f"public: {out} is neither empty nor an earlier public build: name another folder")
    built, plain = load_json(root.site / "data.json"), load_json(root.site / "plain.json")
    if old := stale(root, built, plain):
        raise SystemExit(f"public: the built data is not what data/ holds for {', '.join(old[:5])}"
                         + (f" and {len(old) - 5} more" if len(old) > 5 else "") + ": run pipeline.build first")
    data, copies, dropped = public_data(root, built)
    scripts = {to: public_script(to, src.read_text(encoding="utf-8")) for to, src in page_sources().items()}
    if p := addon_problem(scripts):
        raise SystemExit(f"public: {p}")
    compact = lambda obj: json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    texts = {"index.html": public_page((PAGE / "index.html").read_text(encoding="utf-8")), **scripts,
             "legal/index.html": (PAGE / LEGAL).read_text(encoding="utf-8"), "data.json": compact(data), "plain.json": compact(plain)}
    sizes: dict[str, int] = {}

    def put(name: str, body: bytes) -> None:
        f = out / name
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.is_file() or f.read_bytes() != body:
            f.write_bytes(body)
        sizes[name] = len(body)

    for name, text in texts.items():
        put(name, text.encode("utf-8"))
    for path, sha in THREE_SHA256.items():
        name = THREE_DIR + (path + ".txt" if path == THREE_LICENCE else path)
        held = (out / name).read_bytes() if (out / name).is_file() else b""
        body = held if hashlib.sha256(held).hexdigest() == sha else fetch(THREE_NPM + path)
        if (got := hashlib.sha256(body).hexdigest()) != sha:
            raise SystemExit(f"public: {THREE_NPM + path} has the sha256 {got}, expected {sha}: not written")
        put(name, body)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for name, body in zip(copies, pool.map(picture, copies.values())):
            put(name, body)
    for f in sorted(out.rglob("*"), reverse=True):  # what an earlier build left, then the folders it empties
        if f.is_file() and f.relative_to(out).as_posix() not in sizes:
            f.unlink()
        elif f.is_dir() and not any(f.iterdir()):
            f.rmdir()
    if bad := problems(out):
        raise SystemExit("\n".join(f"public: {b}" for b in bad) + f"\npublic: {len(bad)} problem(s): {out} is not fit to publish")
    part = lambda name: name.split("/")[0] + "/" if "/" in name else name if name.endswith(".json") else "page"
    weights: dict[str, int] = {}
    for name, n in sizes.items():
        key = "page" if part(name) in ("js/", "legal/") else part(name)
        weights[key] = weights.get(key, 0) + n
    print(f"public: {len(data['stories'])} stories, {len(copies)} pictures, {dropped} fair-use left out -> {out}")
    print("public: " + ", ".join(f"{k} {n / 1e6:.2f} MB" for k, n in sorted(weights.items())) + f"; {sum(sizes.values()) / 1e6:.1f} MB in {len(sizes)} files")
    return {"pictures": len(copies), "dropped": dropped, "files": len(sizes)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=REPO)
    ap.add_argument("--out", type=Path, help="the folder to write: new, empty or an earlier public build")
    ap.add_argument("--hosts", action="store_true", help="print the hosts a run fetches from, as JSON, and write nothing")
    a = ap.parse_args(argv)
    if a.hosts:
        print(json.dumps(images.fetch_hosts([THREE_NPM])))
        return 0
    if not a.out:
        ap.error("--out names the folder to write")
    run(Root(a.root), a.out.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
