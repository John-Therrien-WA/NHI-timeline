"""Photographs for stories and tellers: the sidecars, their validation, and the ingest of a manifest.

    .venv/bin/python -m pipeline.images <manifest.json> --hosts [--root DIR] [--from SCRATCH_ROOT]
    .venv/bin/python -m pipeline.images <manifest.json> [--root DIR] [--keep-going] [--from SCRATCH_ROOT]

An image is a file `site/images/<owner>/<n>.jpg` (or `.png` when the source is a PNG with
transparency) and a sidecar `data/images/<owner>/<n>.json`, the owner a story id, an alias of one,
or a person id, `n` = 1, 2, ... A story's images are objects and places (`object`, `place-then`,
`place-now`) and artworks of the story's subject (`artwork`: a painting, engraving, relief, sculpture or
illumination), free-licensed or credited fair use, or a `person` picture: a free-licensed photograph
showing someone the story is about, named in `person` (their person id when they are in data/people,
else their name), allowed only when two or more independent tellers tell the story or the person shown
tells it themselves (read from data/scores.json), so a face never stands beside one other person's
claim about them. A person's own image is a `headshot`, free-licensed only, and the page shows it only
beside that person's own tellings, never as a story's picture. One picture of a story may carry
`"lead": true`: the one a person chose to stand first, whatever its kind. A story's picture that is not of
the very thing, place, document or subject of the story carries `"stand_in": true`: it stands in for it, is
free-licensed only, is never a `person` picture, and says so in its caption with the words "stands in for".
Free images are at most 1200 px on the long side, fair-use ones at most 480 px.

The manifest is a JSON list of `{ "owner", "kind", "image_url", "source", "licence", "licence_kind",
"credit", "caption", "date"?, "person"?, "lead"?, "stand_in"? }`. Every entry is checked before anything is downloaded: an owner that
resolves to no story, alias or person, a kind that does not fit the owner, a fair-use headshot or
person picture, a person picture the story's tellers do not allow, a stand-in that breaks a rule above, an
`image_url` or `source` that is not http(s), or a missing or unknown field stops the run. An entry
whose `image_url` already has a sidecar under the owner (or under the story's id or aliases) is
`kept`; the others are downloaded (urllib, with a descriptive User-Agent), resized and converted
in memory with macOS ImageIO (`encode`), and written under the resolved owner with the next free `n`, one
line printed per image, counted against the manifest (`12/207`). A 429 is waited out for as long as its Retry-After
asks (`throttle_wait`). A download that is neither a JPEG, a PNG nor a GIF is refused before ImageIO; a GIF (a
scanned page on Commons, often) is converted to a JPEG, so a stored file is always a JPEG or a PNG. A failed
download or conversion raises with the URL (and the HTTP status where there is one); with `--keep-going` the run
goes on to the next entry, lists the failures at the end and exits 1.

The stage may run behind a network allowlist that names the hosts it may reach: `--hosts` checks the manifest
as a run does and prints, as a JSON list, the hosts of the entries a run would download (`fetch_hosts`: each
URL's host and the hosts `REDIRECT_HOSTS` says it redirects to). A host the allowlist's proxy refuses (a
redirect's included) raises `HostRefused` naming it and stops the run, with `--keep-going` too.

With `--from SCRATCH_ROOT` (a root a builder already ran this manifest on, its own copy) an entry whose
`image_url` a sidecar under `SCRATCH_ROOT/data/images/` holds is copied instead of downloaded: the file
under `SCRATCH_ROOT/site/images/` byte for byte (already resized), the sidecar written from the entry with
the scratch sidecar's `fetched` kept, under the owner's next free `n` in the destination (which may have
gained pictures since). Every copy is checked before anything is written (the scratch file present, a JPEG
or a PNG with transparency within the entry's licence size, `fetched` a date); an entry with no match is
downloaded as without the flag.

`check.py` validates the sidecars and the files with `problems`; `build.py` reads them with
`load_sidecars` and `blocks`.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import http.client
import itertools
import json
import re
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .common import DATE, HTTP, PICTURE_DATE_RULE, REPO, Root, load_json, rel, save_json, text_field

STORY_IMAGE_KINDS = ("object", "place-then", "place-now", "person", "artwork")
PERSON_IMAGE_KINDS = ("headshot",)
LICENCE_KINDS = ("free", "fair-use")
SIDECAR_KEYS = ("file", "kind", "caption", "source", "image_url", "licence", "licence_kind", "credit", "date", "person", "lead", "stand_in", "fetched")
SIDECAR_OPTIONAL = ("date", "person", "lead", "stand_in")
MANIFEST_KEYS = ("owner", "kind", "image_url", "source", "licence", "licence_kind", "credit", "caption", "date", "person", "lead", "stand_in")
MANIFEST_OPTIONAL = ("date", "person", "lead", "stand_in")
BLOCK_KEYS = ("file", "kind", "caption", "credit", "licence", "licence_kind", "source", "date", "person")
BLOCK_FLAGS = ("lead", "stand_in")  # in a block only when true
STAND_IN_WORDS = "stands in for"  # what a stand-in's caption says, in any case
MAX_PX = {"free": 1200, "fair-use": 480}
USER_AGENT = "NHI-timeline/0.1 (research; contact via github John-Therrien-WA)"
DAY = re.compile(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")
N = re.compile(r"[1-9]\d*")


def images_dir(root: Root) -> Path:
    return root.data / "images"


def site_images_dir(root: Root) -> Path:
    return root.site / "images"


def load_sidecars(root: Root) -> dict[str, list[tuple[int, dict]]]:
    """data/images/<owner>/<n>.json as {owner: [(n, sidecar), ...]} sorted by n; {} without the directory.
    Fails on a file that is not `<n>.json` or not a JSON object; `problems` checks the fields."""
    d = images_dir(root)
    out: dict[str, list[tuple[int, dict]]] = {}
    if not d.exists():
        return out
    for f in sorted(d.iterdir()):
        if f.name.startswith("."):
            continue
        if not f.is_dir():
            raise SystemExit(f"{rel(f, root.path)}: data/images holds one directory per owner, not files")
        rows = []
        for g in sorted(f.iterdir()):
            if g.name.startswith("."):
                continue
            if g.suffix != ".json" or not N.fullmatch(g.stem):
                raise SystemExit(f"{rel(g, root.path)}: a sidecar is named <n>.json with n = 1, 2, ...")
            obj = load_json(g)
            if not isinstance(obj, dict):
                raise SystemExit(f"{rel(g, root.path)}: a sidecar must be a JSON object")
            rows.append((int(g.stem), obj))
        out[f.name] = sorted(rows, key=lambda r: r[0])
    return out


def resolve_owner(owner: str, stories: dict, story_alias: dict[str, str], people: dict) -> tuple[str, str] | None:
    """("story", story id) for a story id or an alias of one, ("person", id) for a person, None for neither.
    Fails when the id is both a story (or alias) and a person: an owner must be one thing."""
    sid = owner if owner in stories else story_alias.get(owner)
    if sid is not None and owner in people:
        raise SystemExit(f"image owner {owner!r} is both a story (or alias) and a person")
    if sid is not None:
        return ("story", sid)
    if owner in people:
        return ("person", owner)
    return None


def kinds_for(owner_type: str) -> tuple[str, ...]:
    return STORY_IMAGE_KINDS if owner_type == "story" else PERSON_IMAGE_KINDS


def image_format(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def png_has_alpha(data: bytes) -> bool:
    """True when a PNG has an alpha channel (colour type 4 or 6) or a tRNS chunk."""
    if image_format(data) != "png" or len(data) < 26:
        return False
    if data[25] in (4, 6):
        return True
    i = 8
    while i + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[i:i + 8])
        if ctype == b"tRNS":
            return True
        if ctype == b"IDAT":
            return False
        i += 12 + length
    return False


def jpeg_orientation(data: bytes) -> int | None:
    """The EXIF Orientation of a JPEG (1 upright; 2 to 8 mirrored or turned), 1 when it carries none, None when its
    EXIF block cannot be read (`convert` then has ImageIO read it)."""
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] not in (0xD9, 0xDA):
        (length,) = struct.unpack(">H", data[i + 2:i + 4])
        seg = data[i + 4:i + 2 + length]
        if data[i + 1] == 0xE1 and seg[:6] == b"Exif\x00\x00" and seg[6:8] in (b"MM", b"II"):
            tiff, end = seg[6:], ">" if seg[6:8] == b"MM" else "<"
            try:
                (ifd,) = struct.unpack(end + "I", tiff[4:8])
                (count,) = struct.unpack(end + "H", tiff[ifd:ifd + 2])
                for k in range(count):
                    tag, _, _, value = struct.unpack(end + "HHIH", tiff[ifd + 2 + 12 * k:ifd + 12 + 12 * k])
                    if tag == 0x0112:
                        return value
            except struct.error:
                return None
            return 1
        i += 2 + length
    return 1


def dimensions(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a JPEG or PNG from its header, None when it cannot be read."""
    fmt = image_format(data)
    if fmt == "png":
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        return struct.unpack(">II", data[16:24])
    if fmt == "jpeg":
        i = 2
        while i + 4 <= len(data):
            if data[i] != 0xFF:
                return None
            marker = data[i + 1]
            if marker == 0xFF:
                i += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            (length,) = struct.unpack(">H", data[i + 2:i + 4])
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 9 > len(data):
                    return None
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return (w, h)
            i += 2 + length
    return None


def fields_problems(where: str, e: dict, keys: tuple, optional: tuple, owner_type: str | None) -> list[str]:
    """The fields a sidecar and a manifest entry share: kind, caption, source, image_url, licence,
    licence_kind, credit and the optional date, person, lead and stand_in."""
    out: list[str] = []
    for k in sorted(set(e) - set(keys)):
        out.append(f"{where}: unknown field {k!r} (the fields are {', '.join(keys)})")
    for k in keys:
        if k not in optional and k not in e:
            out.append(f"{where}: missing {k}")
    for k in ("caption", "licence", "credit"):
        if k in e and not text_field(e[k]):
            out.append(f"{where}: {k} must be a non-empty string")
    for k in ("source", "image_url"):
        if k in e and not (isinstance(e[k], str) and HTTP.fullmatch(e[k])):
            out.append(f"{where}: {k} {e[k]!r} is not an http(s) URL")
    if "licence_kind" in e and e["licence_kind"] not in LICENCE_KINDS:
        out.append(f"{where}: licence_kind {e['licence_kind']!r} is not one of {', '.join(LICENCE_KINDS)}")
    if e.get("date") is not None and not (isinstance(e["date"], str) and DATE.fullmatch(e["date"])):
        out.append(f"{where}: date {e['date']!r} is refused. {PICTURE_DATE_RULE}")
    if owner_type is not None and "kind" in e:
        allowed = kinds_for(owner_type)
        if e["kind"] not in allowed:
            out.append(f"{where}: kind {e['kind']!r} does not fit a {owner_type} owner (one of {', '.join(allowed)})")
    if e.get("kind") == "headshot" and e.get("licence_kind") == "fair-use":
        out.append(f"{where}: a headshot must be free-licensed, never fair use")
    if e.get("kind") == "person":
        if not text_field(e.get("person")):
            out.append(f"{where}: a person picture names who it shows in person")
        if e.get("licence_kind") == "fair-use":
            out.append(f"{where}: a person picture must be free-licensed, never fair use")
    elif "person" in e:
        out.append(f"{where}: person belongs to a person picture only, not a {e.get('kind')!r} one")
    if "lead" in e:
        if e["lead"] is not True:
            out.append(f"{where}: lead is true or left out, not {e['lead']!r}")
        if owner_type == "person":
            out.append(f"{where}: lead belongs to a story's picture, not a headshot")
    if "stand_in" in e:
        if e["stand_in"] is not True:
            out.append(f"{where}: stand_in is true or left out, not {e['stand_in']!r}")
        if owner_type == "person":
            out.append(f"{where}: stand_in belongs to a story's picture, not a headshot")
        if e.get("kind") == "person":
            out.append(f"{where}: a stand-in is never a person picture")
        if e.get("licence_kind") == "fair-use":
            out.append(f"{where}: a stand-in must be free-licensed, never fair use")
        if text_field(e.get("caption")) and STAND_IN_WORDS not in e["caption"].lower():
            out.append(f"{where}: a stand-in's caption says so with the words {STAND_IN_WORDS!r}")
    return out


def load_profiles(root: Root) -> dict[str, dict]:
    """{story id: evidence profile} from data/scores.json, or {} when it is not there yet."""
    p = root.data / "scores.json"
    return {sid: s["profile"] for sid, s in load_json(p)["stories"].items()} if p.exists() else {}


def person_problem(where: str, story_id: str, e: dict, profiles: dict[str, dict]) -> str | None:
    """A person picture stands only beside a story two or more independent tellers tell, or one the
    person shown tells themselves."""
    if e.get("kind") != "person" or not text_field(e.get("person")):
        return None
    prof = profiles.get(story_id)
    if prof is None:
        return f"{where}: story {story_id} has no profile in data/scores.json (run pipeline.score) to allow a person picture"
    if prof["independent_tellers"] >= 2 or e["person"] in prof["tellers"]:
        return None
    return (f"{where}: a person picture of {e['person']!r} needs two or more independent tellers or {e['person']!r} "
            f"among them; story {story_id} is told by {', '.join(prof['tellers'])} only")


def file_problems(where: str, name: str, data: bytes, licence_kind) -> list[str]:
    """A stored image's bytes: a JPEG or a PNG with transparency, its extension saying which, within the size its
    licence allows. `name` is the file as the message shows it."""
    fmt = image_format(data)
    if fmt not in ("jpeg", "png"):
        return [f"{where}: {name} is neither a JPEG nor a PNG"]
    out: list[str] = []
    if (fmt == "png") != name.endswith(".png"):
        out.append(f"{where}: {name} is a {fmt.upper()}, its extension says otherwise")
    if fmt == "png" and not png_has_alpha(data):
        out.append(f"{where}: {name} is a PNG without transparency; it must be a .jpg")
    size = dimensions(data)
    limit = MAX_PX.get(licence_kind)
    if size is None:
        out.append(f"{where}: cannot read the pixel size of {name}")
    elif limit and max(size) > limit:
        out.append(f"{where}: {name} is {size[0]}x{size[1]}, larger than the {limit} px a {licence_kind} image may be")
    return out


def problems(root: Root, stories: dict, story_alias: dict[str, str], people: dict) -> list[str]:
    """Every sidecar well formed, its owner resolving, its kind fitting the owner, no fair-use headshot,
    its `file` the JPEG or PNG at images/<owner>/<n>.<ext> under site/ within the size its licence
    allows, and every file under site/images/ claimed by a sidecar."""
    out: list[str] = []
    try:
        sidecars = load_sidecars(root)
    except SystemExit as e:
        return [str(e)]
    claimed: set[str] = set()
    profiles = load_profiles(root)
    seen_urls: dict[tuple[str, str], dict[str, str]] = {}  # resolved owner -> {image_url: "<dir>/<n>"}
    leads: dict[tuple[str, str], str] = {}  # resolved owner -> "<dir>/<n>" of its lead picture
    for owner, rows in sorted(sidecars.items()):
        try:
            resolved = resolve_owner(owner, stories, story_alias, people)
        except SystemExit as e:
            out.append(str(e))
            resolved = None
        if resolved is None:
            out.append(f"data/images/{owner}: {owner!r} is no story id, alias or person id")
        urls = seen_urls.setdefault(resolved or ("unresolved", owner), {})
        for n, sc in rows:
            where = f"data/images/{owner}/{n}.json"
            out += fields_problems(where, sc, SIDECAR_KEYS, SIDECAR_OPTIONAL, resolved[0] if resolved else None)
            if resolved and resolved[0] == "story" and (bad := person_problem(where, resolved[1], sc, profiles)):
                out.append(bad)
            if "fetched" in sc and not (isinstance(sc["fetched"], str) and DAY.fullmatch(sc["fetched"])):
                out.append(f"{where}: fetched {sc['fetched']!r} is not YYYY-MM-DD")
            url = sc.get("image_url")
            if isinstance(url, str):
                if url in urls:
                    out.append(f"{where}: image_url is the same as data/images/{urls[url]}.json's")
                urls[url] = f"{owner}/{n}"
            if sc.get("lead") is True and resolved:
                if resolved in leads:
                    out.append(f"{where}: a second lead picture for the story, beside data/images/{leads[resolved]}.json")
                leads[resolved] = f"{owner}/{n}"
            f = sc.get("file")
            if not isinstance(f, str):
                out.append(f"{where}: file must be a path relative to site/")
                continue
            claimed.add(f)
            if f not in (f"images/{owner}/{n}.jpg", f"images/{owner}/{n}.png"):
                out.append(f"{where}: file {f!r} must be images/{owner}/{n}.jpg or images/{owner}/{n}.png")
                continue
            p = root.site / f
            if not p.is_file():
                out.append(f"{where}: site/{f} does not exist")
                continue
            out += file_problems(where, f"site/{f}", p.read_bytes(), sc.get("licence_kind"))
    for r in site_image_files(root):
        if r not in claimed:
            out.append(f"site/{r}: no sidecar under data/images claims it")
    return out


def site_image_files(root: Root) -> list[str]:
    """Every picture file under site/images/ (dot files left out), as the page's relative path images/<owner>/<n>.ext."""
    sd = site_images_dir(root)
    if not sd.exists():
        return []
    return [p.relative_to(root.site).as_posix() for p in sorted(sd.rglob("*")) if p.is_file() and not p.name.startswith(".")]


def block(sc: dict) -> dict:
    """The image as the page gets it; `lead` is there only on the picture chosen to stand first, `stand_in` only
    on a stand-in."""
    return {**{k: sc.get(k) for k in BLOCK_KEYS}, **{k: True for k in BLOCK_FLAGS if sc.get(k) is True}}


def blocks(root: Root, stories: dict, story_alias: dict[str, str], people: dict) -> tuple[dict[str, list[dict]], dict[str, dict]]:
    """({story id: [blocks]}, {person id: first headshot block}) for build.py; an alias's images fold into
    the surviving story after the story's own, and the `lead` picture stands before all of them. Fails on an
    owner that resolves to nothing and on a story with two leads."""
    by_story: dict[str, list[tuple[int, int, dict]]] = {}
    by_person: dict[str, dict] = {}
    for owner, rows in sorted(load_sidecars(root).items()):
        resolved = resolve_owner(owner, stories, story_alias, people)
        if resolved is None:
            raise SystemExit(f"build: data/images/{owner} names no story, alias or person (run pipeline.check)")
        typ, oid = resolved
        for n, sc in rows:
            if sc.get("kind") not in kinds_for(typ):
                raise SystemExit(f"build: data/images/{owner}/{n}.json has kind {sc.get('kind')!r}, which does not fit a {typ} (run pipeline.check)")
            if typ == "story":
                by_story.setdefault(oid, []).append((0 if owner == oid else 1, n, block(sc)))
            elif oid not in by_person:
                by_person[oid] = block(sc)
    for sid, rows in by_story.items():
        if (n := sum("lead" in b for _, _, b in rows)) > 1:
            raise SystemExit(f"build: story {sid} has {n} lead pictures, one at most (run pipeline.check)")
    return ({sid: [b for _, _, b in sorted(rows, key=lambda r: ("lead" not in r[2], r[0], r[1]))] for sid, rows in by_story.items()}, by_person)


# ---------- ingest ----------

DOWNLOAD_PAUSE_S = 2.0  # Wikimedia answers 429 to a burst of thumbnail requests
THROTTLE_WAITS_S = (30, 90, 180)  # after a 429 that names no wait of its own, the waits before each new try; then the download fails

# ---------- the network (both fetching stages, sources.py too) ----------
# A run behind a network allowlist names the hosts it may reach; the allowlist's proxy refuses every other.
# `hosts` and `sources.hosts` print a run's list from the same URLs the run fetches.
REDIRECT_HOSTS = {  # the hosts a URL's host is known to redirect to, added to a run's list
    "commons.wikimedia.org": ("thumb.wikimedia.org", "upload.wikimedia.org"),  # Special:FilePath, with and without ?width
    "archive.org": ("*.us.archive.org",),  # /download/ answers from a storage node that changes from one request to the next
}
PROXY_REFUSAL_HEADER = ("X-Proxy-Error", "blocked-by-allowlist")  # the proxy's answer to a plain-http host it refuses
PROXY_REFUSAL_TUNNEL = "Tunnel connection failed: 403"  # its answer to an https host it refuses


class HostRefused(SystemExit):
    """The network allowlist's proxy refused a host the run needs. It stops the run whatever `--keep-going` says: a
    refused host is a run sent without its hosts, never one failed entry."""

    def __init__(self, url: str, refused_url: str):
        self.host = urllib.parse.urlsplit(refused_url).hostname
        via = "" if refused_url == url else f" (reached by a redirect from {url})"
        super().__init__(f"fetch refused: a proxy refused {self.host}{via}; the run stops here. "
                         f"Allow {self.host} for the run (`--hosts` prints the list a run needs) and run again")


class _KeepAlive:
    """urllib sends `Connection: close`, and a proxy can cut the end off a body when the server then closes (an
    IncompleteRead); without the header the body is read to its Content-Length, behind a proxy or not."""

    def putheader(self, header, *values):
        if header.lower() != "connection":
            super().putheader(header, *values)


class _HTTPConnection(_KeepAlive, http.client.HTTPConnection):
    pass


class _HTTPSConnection(_KeepAlive, http.client.HTTPSConnection):
    pass


class _HTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTPConnection, req)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req, context=self._context)


class _Hops(urllib.request.HTTPRedirectHandler):
    """Follows redirects as urllib does and keeps the last URL asked, so a refusal names the host refused."""

    def __init__(self):
        self.last: str | None = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            self.last = new.full_url
        return new


def open_url(url: str, timeout: float):
    """The response to a GET of `url` with the stage's User-Agent, redirects followed. A host the allowlist's proxy
    refuses (the URL's own or a redirect's) raises `HostRefused`; every other error is urllib's, for the caller."""
    hops = _Hops()
    opener = urllib.request.build_opener(_HTTPHandler, _HTTPSHandler, hops)
    try:
        return opener.open(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)
    except urllib.error.HTTPError as e:
        name, value = PROXY_REFUSAL_HEADER
        if e.headers.get(name) == value:
            raise HostRefused(url, hops.last or url)
        raise
    except urllib.error.URLError as e:
        if isinstance(e.reason, OSError) and str(e.reason).startswith(PROXY_REFUSAL_TUNNEL):
            raise HostRefused(url, hops.last or url)
        raise


def fetch_hosts(urls) -> list[str]:
    """The hosts a run that fetches `urls` reaches: each URL's own and those it is known to redirect to, sorted."""
    out: set[str] = set()
    for u in urls:
        host = urllib.parse.urlsplit(u).hostname
        out.add(host)
        out.update(REDIRECT_HOSTS.get(host, ()))
    return sorted(out)


def request_url(url: str) -> str:
    """The URL as asked: a file name with a letter outside ASCII (Mystères) percent-encoded, an encoded one kept."""
    return urllib.parse.quote(url, safe=":/?=&%,()'!*;+@~$#")


def throttle_wait(retry_after: str | None, default: float) -> float:
    """The seconds to wait after a 429: what its Retry-After header asks for and one more, at most the longest wait
    of `THROTTLE_WAITS_S`; `default` when it names no number of seconds."""
    if retry_after is None or not retry_after.strip().isdigit():
        return default
    return min(int(retry_after) + 1, THROTTLE_WAITS_S[-1])


def download(url: str) -> bytes:
    for wait in THROTTLE_WAITS_S + (None,):
        try:
            with open_url(request_url(url), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and wait is not None:
                wait = throttle_wait(e.headers.get("Retry-After"), wait)
                print(f"throttled, waiting {wait:g} s: {url}", flush=True)
                time.sleep(wait)
                continue
            raise SystemExit(f"download failed: {url}: HTTP {e.code} {e.reason}")
        except urllib.error.URLError as e:
            raise SystemExit(f"download failed: {url}: {e.reason}")
        except (http.client.HTTPException, OSError) as e:
            raise SystemExit(f"download failed: {url}: {e}")
    raise AssertionError("unreachable: the last try either returns or raises")


# ---------- resizing: macOS ImageIO in memory ----------
# ImageIO decodes, scales and encodes in memory, through ctypes: no file is written but the stored one, so the
# stage runs where the system temporary folder may not be writable.
JPEG_QUALITY = 0.85


class _ImageIO:
    """The few CoreFoundation and ImageIO calls `encode` makes, bound once."""

    def __init__(self):
        vp, long_, size_t = ctypes.c_void_p, ctypes.c_long, ctypes.c_size_t
        try:
            cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            io = ctypes.CDLL("/System/Library/Frameworks/ImageIO.framework/ImageIO")
        except OSError as e:
            raise SystemExit(f"images: macOS ImageIO cannot be loaded ({e}); it resizes and converts the images")
        for lib, name, res, args in (
                (cf, "CFDataCreate", vp, [vp, ctypes.c_char_p, long_]), (cf, "CFDataCreateMutable", vp, [vp, long_]),
                (cf, "CFDataGetLength", long_, [vp]), (cf, "CFDataGetBytePtr", vp, [vp]), (cf, "CFRelease", None, [vp]),
                (cf, "CFStringCreateWithCString", vp, [vp, ctypes.c_char_p, ctypes.c_uint32]),
                (cf, "CFNumberCreate", vp, [vp, ctypes.c_int, vp]),
                (cf, "CFDictionaryCreate", vp, [vp, ctypes.POINTER(vp), ctypes.POINTER(vp), long_, vp, vp]),
                (io, "CGImageSourceCreateWithData", vp, [vp, vp]),
                (io, "CGImageSourceCreateThumbnailAtIndex", vp, [vp, size_t, vp]),
                (io, "CGImageDestinationCreateWithData", vp, [vp, vp, size_t, vp]),
                (io, "CGImageDestinationAddImage", None, [vp, vp, vp]),
                (io, "CGImageDestinationFinalize", ctypes.c_bool, [vp])):
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        self.cf, self.io = cf, io
        self.true = vp.in_dll(cf, "kCFBooleanTrue").value
        self.key_cb = ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks"))
        self.value_cb = ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks"))

    def const(self, name: str) -> int:
        return ctypes.c_void_p.in_dll(self.io, name).value


_IMAGEIO: _ImageIO | None = None


def encode(data: bytes, fmt: str, max_px: int) -> bytes:
    """`data` (an image ImageIO reads) encoded as `fmt` ("jpeg" at JPEG_QUALITY, or "png"), scaled down to at
    most `max_px` on the long side when larger, never enlarged; refused with the step that failed."""
    global _IMAGEIO
    if _IMAGEIO is None:
        _IMAGEIO = _ImageIO()
    x = _IMAGEIO
    cf, io, vp = x.cf, x.io, ctypes.c_void_p
    made: list[int] = []  # every CoreFoundation object made here, released at the end

    def keep(ref, step: str) -> int:
        if not ref:
            raise SystemExit(f"images: ImageIO could not {step}")
        made.append(ref)
        return ref

    def cfdict(pairs) -> int:
        keys = (vp * len(pairs))(*[k for k, _ in pairs])
        values = (vp * len(pairs))(*[v for _, v in pairs])
        return keep(cf.CFDictionaryCreate(None, keys, values, len(pairs), x.key_cb, x.value_cb), "make an options dictionary")

    def number(v) -> int:
        c = ctypes.c_double(v) if isinstance(v, float) else ctypes.c_long(v)
        kind = 6 if isinstance(v, float) else 4  # kCFNumberFloat64Type, kCFNumberSInt64Type
        return keep(cf.CFNumberCreate(None, kind, ctypes.byref(c)), "make a number")

    try:
        source = keep(io.CGImageSourceCreateWithData(keep(cf.CFDataCreate(None, data, len(data)), "hold the download"), None),
                      "read the download as an image")
        # the full image, scaled down to max_px when larger (never up) and turned upright by its EXIF orientation,
        # since the stored file carries no metadata
        image = keep(io.CGImageSourceCreateThumbnailAtIndex(source, 0, cfdict([
            (x.const("kCGImageSourceCreateThumbnailFromImageAlways"), x.true),
            (x.const("kCGImageSourceCreateThumbnailWithTransform"), x.true),
            (x.const("kCGImageSourceThumbnailMaxPixelSize"), number(max_px))])), f"decode and scale the image to {max_px} px")
        out = keep(cf.CFDataCreateMutable(None, 0), "hold the encoded image")
        uti = keep(cf.CFStringCreateWithCString(None, f"public.{fmt}".encode(), 0x08000100), "name the format")  # UTF-8
        dest = keep(io.CGImageDestinationCreateWithData(out, uti, 1, None), f"start a {fmt}")
        props = cfdict([(x.const("kCGImageDestinationLossyCompressionQuality"), number(JPEG_QUALITY))]) if fmt == "jpeg" else None
        io.CGImageDestinationAddImage(dest, image, props)
        if not io.CGImageDestinationFinalize(dest):
            raise SystemExit(f"images: ImageIO could not write the {fmt}")
        return ctypes.string_at(cf.CFDataGetBytePtr(out), cf.CFDataGetLength(out))
    finally:
        for ref in reversed(made):
            cf.CFRelease(ref)


def convert(data: bytes, out_stem: Path, max_px: int) -> Path:
    """The downloaded bytes as <out_stem>.png (a PNG with transparency) or <out_stem>.jpg (anything
    else ImageIO reads), at most `max_px` on the long side, never enlarged, upright. An upright JPEG (EXIF
    orientation 1 or none), or a PNG with transparency, already within the size is copied as downloaded; everything
    else is re-encoded (`encode`), which turns a JPEG upright, since the stored file keeps no orientation tag."""
    fmt = image_format(data)
    keep_png = fmt == "png" and png_has_alpha(data)
    target = out_stem.with_suffix(".png" if keep_png else ".jpg")
    size = dimensions(data) if fmt in ("jpeg", "png") else None
    as_is = (fmt == "jpeg" and jpeg_orientation(data) == 1) or keep_png
    if not (size and max(size) <= max_px and as_is):
        data = encode(data, "png" if keep_png else "jpeg", max_px)
        size = dimensions(data)
        if size is None or max(size) > max_px:
            raise SystemExit(f"images: ImageIO wrote {size}, expected at most {max_px} px on the long side")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def manifest_problems(entries, stories: dict, story_alias: dict[str, str], people: dict, profiles: dict[str, dict]) -> list[str]:
    if not isinstance(entries, list):
        return ["manifest: must be a JSON list of entries"]
    out: list[str] = []
    for i, e in enumerate(entries):
        where = f"manifest entry {i + 1}"
        if not isinstance(e, dict):
            out.append(f"{where}: must be an object")
            continue
        where += f" ({e.get('owner')!r})"
        owner = e.get("owner")
        resolved = None
        if not text_field(owner):
            out.append(f"{where}: owner must be a story id, an alias or a person id")
        else:
            try:
                resolved = resolve_owner(owner, stories, story_alias, people)
            except SystemExit as x:
                out.append(f"{where}: {x}")
            else:
                if resolved is None:
                    out.append(f"{where}: owner {owner!r} is no story id, alias or person id")
        out += fields_problems(where, e, MANIFEST_KEYS, MANIFEST_OPTIONAL, resolved[0] if resolved else None)
        if resolved and resolved[0] == "story" and (bad := person_problem(where, resolved[1], e, profiles)):
            out.append(bad)
    return out


def sidecar_for(e: dict, file: str, fetched: str) -> dict:
    """The sidecar of a manifest entry stored at `file` (relative to site/), in the schema's field order."""
    sc = {"file": file, "kind": e["kind"], "caption": e["caption"], "source": e["source"], "image_url": e["image_url"],
          "licence": e["licence"], "licence_kind": e["licence_kind"], "credit": e["credit"]}
    for k in MANIFEST_OPTIONAL:
        if e.get(k) is not None:  # a null date or person is absent, the key left out
            sc[k] = e[k]
    sc["fetched"] = fetched
    return sc


def owner_dirs(e: dict, stories: dict, story_alias: dict[str, str], people: dict) -> tuple[str, list[str]]:
    """(the resolved owner id, the directories its images may sit under: the id and, for a story, its aliases)."""
    typ, oid = resolve_owner(e["owner"], stories, story_alias, people)
    return oid, [oid] + (list(stories[oid].get("aliases", [])) if typ == "story" else [])


def copy_plan(root: Root, entries: list[dict], from_root: Root, stories: dict, story_alias: dict[str, str],
              people: dict) -> dict[int, tuple[bytes, str, str]]:
    """{entry index: (the file's bytes, its extension, the scratch sidecar's `fetched`)} for every entry the
    destination does not hold whose image_url a sidecar under `from_root` holds (the one under the entry's owner
    or its aliases when several do). Every copy is checked here, before anything is written: the scratch file
    exists and passes `file_problems` at the entry's licence, and the sidecar it would become passes
    `fields_problems` with a `fetched` of YYYY-MM-DD; any problem stops the run."""
    by_url: dict[str, list[tuple[str, int, dict]]] = {}
    for d, rows in load_sidecars(from_root).items():
        for n, sc in rows:
            by_url.setdefault(sc.get("image_url"), []).append((d, n, sc))
    held = load_sidecars(root)
    plan: dict[int, tuple[bytes, str, str]] = {}
    bad: list[str] = []
    for i, e in enumerate(entries):
        oid, dirs = owner_dirs(e, stories, story_alias, people)
        if any(sc.get("image_url") == e["image_url"] for d in dirs for _, sc in held.get(d, [])):
            continue
        found = by_url.get(e["image_url"], [])
        if len(found) > 1:
            found = [f for f in found if f[0] in dirs + [e["owner"]]]
        where = f"manifest entry {i + 1} ({e['owner']!r}) from {from_root.path}"
        if len(found) > 1:
            bad.append(f"{where}: image_url {e['image_url']} is held by several scratch sidecars: "
                       + ", ".join(f"data/images/{d}/{n}.json" for d, n, _ in found))
            continue
        if not found:
            continue
        d, n, sc = found[0]
        where = f"{where} data/images/{d}/{n}.json"
        f = sc.get("file")
        if not (isinstance(f, str) and f in (f"images/{d}/{n}.jpg", f"images/{d}/{n}.png")):
            bad.append(f"{where}: file {f!r} must be images/{d}/{n}.jpg or images/{d}/{n}.png")
            continue
        src = from_root.site / f
        if not src.is_file():
            bad.append(f"{where}: site/{f} does not exist under the scratch root")
            continue
        data, ext = src.read_bytes(), Path(f).suffix
        fetched = sc.get("fetched")
        if not (isinstance(fetched, str) and DAY.fullmatch(fetched)):
            bad.append(f"{where}: fetched {fetched!r} is not YYYY-MM-DD")
            continue
        problems_here = file_problems(where, f"site/{f}", data, e["licence_kind"])
        problems_here += fields_problems(where, sidecar_for(e, f"images/{oid}/1{ext}", fetched), SIDECAR_KEYS, SIDECAR_OPTIONAL, None)
        if problems_here:
            bad += problems_here
            continue
        plan[i] = (data, ext, fetched)
    if bad:
        raise SystemExit("images: the copies from the scratch root are refused:\n" + "\n".join(bad))
    return plan


def entry_source(i: int, e: dict, plan: dict, held: dict[str, list[tuple[int, dict]]], dirs: list[str]) -> tuple[str, str | None]:
    """How a run gets manifest entry `i`, the one test `ingest` and `hosts` share: ("kept", "<dir>/<n>") when a
    sidecar under the owner's directories holds its image_url, else ("copied", None) when the copy plan has it,
    else ("download", None)."""
    known = {sc.get("image_url"): f"{d}/{n}" for d in dirs for n, sc in held.get(d, [])}
    if e["image_url"] in known:
        return "kept", known[e["image_url"]]
    return ("copied", None) if i in plan else ("download", None)


def checked(root: Root, entries, from_root: Root | None) -> tuple[dict, dict, dict[str, str], dict]:
    """(stories, people, story aliases, the copy plan) once the manifest and any copies pass; refused otherwise."""
    stories, people = root.load_dir(root.stories), root.load_dir(root.people)
    story_alias = root.story_aliases(stories)
    bad = manifest_problems(entries, stories, story_alias, people, load_profiles(root))
    if bad:
        raise SystemExit("images: the manifest is refused:\n" + "\n".join(bad))
    plan = copy_plan(root, entries, from_root, stories, story_alias, people) if from_root is not None else {}
    return stories, people, story_alias, plan


def hosts(root: Root, entries, from_root: Root | None = None) -> list[str]:
    """The hosts `ingest` reaches for this manifest: those of the entries it downloads (neither held nor copied
    from `from_root`), as `fetch_hosts` gives them. Checks the manifest as `ingest` does; writes nothing."""
    stories, people, story_alias, plan = checked(root, entries, from_root)
    held = load_sidecars(root)
    return fetch_hosts(request_url(e["image_url"]) for i, e in enumerate(entries)
                       if entry_source(i, e, plan, held, owner_dirs(e, stories, story_alias, people)[1])[0] == "download")


def ingest(root: Root, entries, fetch=download, keep_going: bool = False, today: str | None = None, echo=print,
           from_root: Root | None = None) -> tuple[list[str], list[str]]:
    """Download, resize and record every manifest entry, or with `from_root` copy the ones a scratch root already
    made (`copy_plan`); return (the lines printed, the failures). `fetch` is the downloader and `echo` the printer
    (the fixture check passes a downloader that serves local bytes and a silent printer)."""
    stories, people, story_alias, plan = checked(root, entries, from_root)
    today = today or dt.date.today().isoformat()
    lines: list[str] = []
    failures: list[str] = []
    for i, e in enumerate(entries):
        oid, dirs = owner_dirs(e, stories, story_alias, people)
        held = load_sidecars(root)
        how, where = entry_source(i, e, plan, held, dirs)
        if how == "kept":
            line = f"kept     {where}  {e['image_url']}"
            echo(line)
            lines.append(line)
            continue
        n = max([k for k, _ in held.get(oid, [])], default=0) + 1
        while (images_dir(root) / oid / f"{n}.json").exists():
            n += 1
        url = e["image_url"]
        if how == "copied":
            data, ext, fetched = plan[i]
            target = site_images_dir(root) / oid / f"{n}{ext}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            verb = "copied "
        else:
            try:
                time.sleep(DOWNLOAD_PAUSE_S)
                data = fetch(url)
                if image_format(data) is None:
                    raise SystemExit(f"images: {url}: the download is neither a JPEG, a PNG nor a GIF")
                target = convert(data, site_images_dir(root) / oid / str(n), MAX_PX[e["licence_kind"]])
            except HostRefused:
                raise
            except SystemExit as x:
                msg = str(x) if url in str(x) else f"images: {url}: {str(x).removeprefix('images: ')}"
                if not keep_going:
                    raise SystemExit(msg)
                failures.append(msg)
                echo(f"failed   {oid}  {msg}")
                continue
            fetched, verb = today, "added  "
        sc = sidecar_for(e, target.relative_to(root.site).as_posix(), fetched)
        save_json(images_dir(root) / oid / f"{n}.json", sc)
        w, h = dimensions(target.read_bytes())
        line = f"{verb}  {oid}/{n}  {sc['file']} {w}x{h} {e['kind']} {e['licence_kind']}"
        echo(line)
        lines.append(line)
    return lines, failures


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--root", default=REPO)
    ap.add_argument("--keep-going", action="store_true", help="go on after a failed download; exit 1 at the end")
    ap.add_argument("--from", dest="from_root", type=Path, default=None,
                    help="a scratch root whose site/images and data/images already hold the manifest's pictures: copy them instead of downloading")
    ap.add_argument("--hosts", action="store_true",
                    help="print the hosts the run would reach, as a JSON list for a network allowlist, and stop; downloads nothing")
    a = ap.parse_args(argv)
    if a.from_root is not None and not (a.from_root / "data" / "images").is_dir():
        raise SystemExit(f"images: --from {a.from_root} has no data/images; give the root a builder ran pipeline.images on")
    from_root = Root(a.from_root) if a.from_root is not None else None
    if a.hosts:
        print(json.dumps(hosts(Root(a.root), load_json(a.manifest), from_root)))
        return 0
    entries = load_json(a.manifest)
    count = itertools.count(1)

    def echo(line: str) -> None:  # one line an entry, so the count is the run's progress
        print(f"{next(count)}/{len(entries)}  {line}", flush=True)
    _, failures = ingest(Root(a.root), entries, keep_going=a.keep_going, echo=echo, from_root=from_root)
    if failures:
        print(f"images: {len(failures)} download(s) failed:", file=sys.stderr)
        for f in failures:
            print(f"  {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
