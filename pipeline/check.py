"""Keep the data honest.

    uv run python -m pipeline.check [--root DIR]
    uv run python -m pipeline.check --fixture [--keep-temp]

Every story has at least one telling; every episode, document, person, era, place and related
story id resolves; every quote with an episode is a verbatim substring of that episode's caption
text (time codes stripped, whitespace collapsed, otherwise exact) and holds no time code of its own; kinds and relations are from the
schema; `score` is absent, null or numeric; every alias belongs to one story and is no story's id; `plain`, when present, is a non-empty string
and `plain_by` is absent or "hand" beside a `plain`;
every candidate `link` names a story or an alias; every telling a `same` link added carries a
`link_reason`, and so does every telling with a `difference`; every target of
data/person-aliases.json has a person file or is the id of a name a candidate gives (merge creates
it), is no alias itself, and no alias is the id of a different person; every `discussion` entry has
a known `kind`, a `by` and a `text`, a `source` that is an http(s) URL or an `episode` in
data/episodes with an h:mm:ss `time`, and only the schema's fields (role and date from their lists
and formats); every data/notes/<id>.json names a story or an alias and holds entries with `by`,
`date`, `text` and a `status` of open, folded or dropped; every image sidecar under data/images is
well formed, its owner a story, an alias or a person, its kind fitting the owner, no headshot or
stand-in fair use, a stand-in's caption saying that it stands in, its file the JPEG or PNG it names under site/ within the size its licence allows, and every file
under site/images has a sidecar (`images.problems`); data/clips.json, when present, is well formed
(`clips.ledger_problems`), and a telling that carries `replay_of` or `teller_was` is exactly what the
ledger makes of it (`replay_of` an episode in data/episodes or `{"outside": true}`, inside an
occurrence of a `clip` group, `teller_was` a person). A telling without either mark is not held to
the ledger, so the check passes between judging and applying. No telling cites its own teller (on a
replay, its `teller_was`); data/person-folds.json, when present, is well formed (every id of a `distinct`
pair a person file and a member of no group), no member id has a
person file or stands where a person id goes (a telling, a profile, an episode, a clip, an image, an
alias target), and every person's `aliases` are ids that are no person file and belong to one person;
data/document-folds.json, when present, is well formed, no member id has a document file or stands
where a document id goes (a telling's `document` or `documents`, a source manifest's `document.id`:
`documents.reference_sites`), every canonical has its document file, and every document's `aliases`
are ids that are no document file and belong to one document. Every document telling has its
text file under sources/documents, its quote a verbatim substring of it (inside the passage its
`page` names when the file holds passages), every document's `status`, `text_url` and `provenance` are well
formed (a provenance a non-empty string when present), every document a story quotes only in a
`source` note (the note's `source` is its url and no telling of the story names it) has a
provenance, and every text file there is a document's and in its format: a full text only for a
public-domain document with a text_url, [locator] passages for every other (`sources.problems`).
The page's own `DISCUSSION_KINDS` in site/js/model.js equals common.DISCUSSION_KINDS. The app's manifest
site/app.json (from which the kit's build writes the page's desktop-app manifest tag) lists only permissions in
common.DESKTOP_PERMISSIONS_ALLOWED (`page_manifest_problems`). When publish/assets.json (the asset map the publish
places beside the page) exists, it is an object whose every key is a picture file under site/images (a stale key
fails) and every value an asset url starting with one of common.ASSET_URL_PREFIXES and not with
common.ASSET_URL_OFFSITE, and the page's copies of both in site/app.js equal common's (`read_asset_map`); pictures
the map leaves out are listed as one warning. When site/data.json exists, every story in it
carries exactly the keys build writes (`build.STORY_KEYS`), so a stale build fails until build runs. Prints every problem, naming the
story and the entry, and exits 1 when there is one. Then it lists, as warnings that never fail the
check, the pairs of person ids of eight letters or more (hyphens dropped) within two edits of each
other ("greg-malatzi" and "greg-malazzi"; also the told-once tellings `gap_claims` finds): usually one person under two spellings, to fold by hand
through data/person-folds.json (a pair the file folds into one canonical, or lists as `distinct`, is not
listed: `warned_pairs`). The repo is public: every text file git tracks holds no path on one machine
(`MACHINE_PATH`), no tracked code builds one from the home folder (`MACHINE_HOME`), and every one outside the corpus,
the built data and the third-party evidence (`MACHINE_NOTE_EXEMPT`) no note on how its tools are set up (the words of
`MACHINE_NOTE`, `public_tree_problems`).

--fixture copies tests/fixtures/ to a temporary directory and runs the whole chain there with the
prepared answers and no `claude -p`; checks the result against tests/fixtures/expect.json and
that every prepared answer was asked for; runs both link modes, merge, clips, sources, documents --fold, people --fold, score and
explain again and verifies that nothing was asked
and nothing changed; and runs the `*_problems` cases. tests/fixtures/README.md says what each case
proves, and every `*_problems` case run_fixture or expectations calls must be named there. Every
temporary folder the check makes (`TEMP_PREFIXES`) is removed when its case ends, on success or
failure; `--keep-temp` keeps them and prints each path.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import json

from . import clips, explain, extract, images, sources
from .build import STORY_KEYS
from . import documents as documents_stage
from . import people as people_stage
from .common import (artifact_limit, ASSET_URL_OFFSITE, ASSET_URL_PREFIXES, DATE, DESKTOP_PERMISSIONS_ALLOWED, DISCUSSION_KEYS, DISCUSSION_KINDS, DISCUSSION_ROLES, HTTP, MACHINE_PATH, NOTE_KEYS, PICTURE_DATE_RULE, REPO, RELATIONS,
                     STORY_KINDS, TELLING_KINDS, Captions, Root, document_aliases, is_document_id, load_json, norm_ws, person_aliases, person_id, rel, save_json, seconds, text_field)

FIXTURES = REPO / "tests" / "fixtures"
TEMP_PREFIXES = ("nhi-fixture-", "nhi-link-group-", "nhi-sources-", "nhi-fold-", "nhi-docfold-", "nhi-explain-shard-", "nhi-fetch-", "nhi-public-")
KEEP_TEMP = False  # --keep-temp: the temporary folders stay, each path printed


def make_temp(prefix: str) -> Path:
    """A temporary folder of the check's; every caller removes it with `drop_temp` in a `finally`."""
    if prefix not in TEMP_PREFIXES:
        raise SystemExit(f"check: temporary folder prefix {prefix!r} is not one of TEMP_PREFIXES {TEMP_PREFIXES}")
    return Path(tempfile.mkdtemp(prefix=prefix))


def drop_temp(tmp: Path) -> None:
    """Remove a folder `make_temp` made, on success or failure, unless --keep-temp keeps it (the path printed)."""
    if KEEP_TEMP:
        print(f"check: kept {tmp}", file=sys.stderr)
    else:
        shutil.rmtree(tmp, ignore_errors=True)


MODEL_JS = REPO / "site" / "js" / "model.js"


def page_kinds_problems() -> list[str]:
    """The page's own list of discussion kinds (site/js/model.js `DISCUSSION_KINDS`) equals
    common.DISCUSSION_KINDS, or the page refuses a story whose entry the data allows."""
    m = re.search(r"const DISCUSSION_KINDS = \[([^\]]*)\];", MODEL_JS.read_text(encoding="utf-8"))
    if m is None:
        return [f"{rel(MODEL_JS, REPO)}: no `const DISCUSSION_KINDS = [...];` to compare with common.DISCUSSION_KINDS"]
    page = tuple(json.loads(f"[{m.group(1)}]"))
    if page != DISCUSSION_KINDS:
        return [f"{rel(MODEL_JS, REPO)}: DISCUSSION_KINDS is {list(page)}, common.DISCUSSION_KINDS is {list(DISCUSSION_KINDS)}"]
    return []


APP_JS = REPO / "site" / "app.js"


def page_asset_prefixes_problems() -> list[str]:
    """The page's own `ASSET_URL_PREFIXES` and `ASSET_URL_OFFSITE` in site/app.js equal common's, or the page
    refuses an asset map check passes (or loads one check refuses)."""
    page_js = APP_JS.read_text(encoding="utf-8")
    out = []
    for name, ours, pattern in (("ASSET_URL_PREFIXES", ASSET_URL_PREFIXES, r"const ASSET_URL_PREFIXES = (\[[^\]]*\]);"),
                                ("ASSET_URL_OFFSITE", ASSET_URL_OFFSITE, r'const ASSET_URL_OFFSITE = ("[^"]*");')):
        m = re.search(pattern, page_js)
        if m is None:
            out.append(f"{rel(APP_JS, REPO)}: no `const {name} = ...;` to compare with common.{name}")
            continue
        page = json.loads(m.group(1))
        page = tuple(page) if isinstance(page, list) else page
        if page != ours:
            out.append(f"{rel(APP_JS, REPO)}: {name} is {page!r}, common.{name} is {ours!r}")
    return out


APP_JSON = REPO / "site" / "app.json"


def page_manifest_problems() -> list[str]:
    """The app's manifest (site/app.json, read by the desktop-app kit's build, which writes the page's
    `claude-artifacts-manifest` tag from it) is a JSON object whose `permissions` is a list holding only permissions in
    common.DESKTOP_PERMISSIONS_ALLOWED. The installed app grants what the tag lists, so a permission added there
    (`full-access` reaches the person's files and programs) would otherwise ship unseen with the next publish."""
    where = rel(APP_JSON, REPO)
    if not APP_JSON.is_file():
        return [f"{where} is missing; it is the app's manifest the build makes the published page from"]
    try:
        manifest = json.loads(APP_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"{where} is not JSON ({e})"]
    if not isinstance(manifest, dict) or not isinstance(manifest.get("permissions"), list):
        return [f"{where}: `permissions` must be a list (empty for a page that asks for none)"]
    out = []
    for p in manifest["permissions"]:
        if p not in DESKTOP_PERMISSIONS_ALLOWED:
            out.append(f"{where} lists permission {p!r}, which is not in common.DESKTOP_PERMISSIONS_ALLOWED "
                       f"{list(DESKTOP_PERMISSIONS_ALLOWED)}; a permission is added there only with the feature that needs it")
    return out


# The repo is public: no tracked text carries a path on one machine or a note on how its tools are set up.
# The patterns are written in pieces so this file's own source never matches them.
# common.MACHINE_PATH holds in every tracked text file, the corpus included: no exemption.
# MACHINE_NOTE holds outside MACHINE_NOTE_EXEMPT, where third-party speech may use the words. MACHINE_NOTE_LOWER holds
# its word in lower case only, so a proper name (Larry Hatch's *U* database in notes/prior-art.md) passes.
MACHINE_NOTE = re.compile(r"allowed_" r"domains|sand" r"box|guard" r"rail|write" r" set|permission" r" prompt|shape" r" guard",
                          re.I)
MACHINE_NOTE_LOWER = re.compile(r"\bhat" r"ch(?:ed|es|ing)?\b")
# outside the word rule: the corpus and what is built from it, and the verbatim third-party words kept as evidence
MACHINE_NOTE_EXEMPT = ("data/", "site/data.", "site/plain.", "sources/captions/", "sources/documents/")
# MACHINE_HOME holds in tracked code (CODE_SUFFIXES): a path built from the home folder in parts names one machine's
# layout as surely as a written one, and MACHINE_PATH cannot see it. A folder the code needs comes from a named
# environment variable with no default, its absence refused naming the variable.
# Its spellings: Python's Path home method, expand-user, the HOME variable read from os.environ (by index or get) or
# getenv, and the password database's home field; Node's os home-dir call and the HOME of process.env (dotted or
# bracketed); Windows' profile variable; the shell's HOME variable, braced or not; and a Users folder joined from parts,
# with or without its leading slash. Each literal below is split, and none is written whole here, so this file does not match
# itself.
MACHINE_HOME = re.compile(r"\.ho" r"me\(\)|expand" r"user|environ\[[\"']HO" r"ME[\"']\]|environ\.get\(\s*[\"']HO" r"ME"
                          r"|getenv\([\"']HO" r"ME[\"']|home" r"dir\(|env\.HO" r"ME\b|env\[\s*[\"']HO" r"ME[\"']|\$\{?HO" r"ME\b"
                          r"|[\"']Us" r"ers[\"']|[\"']/Us" r"ers[\"'/]|pw_d" r"ir\b|USERPRO" r"FILE")
CODE_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".sh", ".html")


def public_tree_problems() -> list[str]:
    """Every file git tracks that is text (no NUL byte) holds no MACHINE_PATH match, one outside
    MACHINE_NOTE_EXEMPT no MACHINE_NOTE or MACHINE_NOTE_LOWER match either, and one with a CODE_SUFFIXES name no
    MACHINE_HOME match: the repo is public, and a path on this machine (written out or built from its home folder) or a
    note on how its tools are set up tells a reader nothing true about the timeline."""
    run = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True)
    if run.returncode != 0:
        return [f"check: git ls-files failed in {REPO.name} ({run.stderr.decode(errors='replace').strip()}); the public-tree rule cannot run"]
    out = []
    for name in run.stdout.decode().split("\0"):
        if not name:
            continue
        exempt = name.startswith(MACHINE_NOTE_EXEMPT)
        code = name.endswith(CODE_SUFFIXES)
        f = REPO / name
        if not f.is_file():
            continue  # a tracked file removed in the working tree
        raw = f.read_bytes()
        if b"\0" in raw:
            continue  # a picture or another binary file
        for n, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            m = MACHINE_PATH.search(line)
            if m:
                out.append(f"{name}:{n}: {m.group(0)!r} is a path on one machine; the repo is public")
                continue
            m = MACHINE_HOME.search(line) if code else None
            if m:
                out.append(f"{name}:{n}: {m.group(0)!r} builds a path from one machine's home folder; the repo is public: "
                           "name the folder by an environment variable with no default")
                continue
            m = None if exempt else MACHINE_NOTE.search(line) or MACHINE_NOTE_LOWER.search(line)
            if m:
                out.append(f"{name}:{n}: {m.group(0)!r} is a note on how one machine's tools are set up; the repo is public")
    return out


ASSET_MAP = "publish/assets.json"  # the asset map's home under the root; the publish places it beside the page as assets.json


def read_asset_map(root: Root) -> tuple[dict | None, list[str]]:
    """publish/assets.json, read once: (the map, its problems). None and no problems when there is none;
    None and the problem when it is no JSON object. A map's problems: a key that is no picture file under
    site/images/ (the page's relative path images/<owner>/<n>.ext, so a stale key fails), a value that is no
    string starting with one of common.ASSET_URL_PREFIXES, or one starting with common.ASSET_URL_OFFSITE."""
    f = root.path / ASSET_MAP
    if not f.exists():
        return None, []
    try:
        amap = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return None, [f"{ASSET_MAP}: not JSON ({e})"]
    if not isinstance(amap, dict):
        return None, [f"{ASSET_MAP}: must be an object of picture path to asset url, not {type(amap).__name__}"]
    files = set(images.site_image_files(root))
    out = []
    for k, v in amap.items():
        if k not in files:
            out.append(f"{ASSET_MAP}: key {k!r} is no picture file under site/images (a stale entry, or not a path relative to site/)")
        if not (isinstance(v, str) and v.startswith(ASSET_URL_PREFIXES)):
            out.append(f"{ASSET_MAP}: {k!r} maps to {v!r}; an asset url is a string starting with {' or '.join(ASSET_URL_PREFIXES)}")
        elif v.startswith(ASSET_URL_OFFSITE):
            out.append(f"{ASSET_MAP}: {k!r} maps to {v!r}; a url starting with {ASSET_URL_OFFSITE} is an address on another site, not an asset of the page")
    return amap, out


def unmapped_pictures(root: Root, amap: dict | None) -> list[str]:
    """The picture files under site/images/ that the asset map (`read_asset_map`'s map) gives no asset, none
    when there is no map (warnings: the published page would load them from beside itself)."""
    if amap is None:
        return []
    return [f for f in images.site_image_files(root) if f not in amap]


def discussion_problems(where: str, entries, episodes: dict) -> list[str]:
    """A story's `discussion`: a list of entries with kind, by and text, and a source URL or an episode with a time."""
    if not isinstance(entries, list):
        return [f"{where}: discussion must be a list"]
    out: list[str] = []
    for i, e in enumerate(entries):
        ew = f"{where} discussion entry {i + 1}"
        if not isinstance(e, dict):
            out.append(f"{ew}: must be an object")
            continue
        for k in sorted(set(e) - set(DISCUSSION_KEYS)):
            out.append(f"{ew}: unknown field {k!r} (the fields are {', '.join(DISCUSSION_KEYS)})")
        if e.get("kind") not in DISCUSSION_KINDS:
            out.append(f"{ew}: kind {e.get('kind')!r} is not one of {', '.join(DISCUSSION_KINDS)}")
        for k in ("by", "text"):
            if not text_field(e.get(k)):
                out.append(f"{ew}: {k} must be a non-empty string")
        if "role" in e and e["role"] not in DISCUSSION_ROLES:
            out.append(f"{ew}: role {e['role']!r} is not one of {', '.join(DISCUSSION_ROLES)}")
        if "date" in e and not (isinstance(e["date"], str) and DATE.fullmatch(e["date"])):
            out.append(f"{ew}: date {e['date']!r} is not YYYY, YYYY-MM or YYYY-MM-DD")
        if "source" in e and not (isinstance(e["source"], str) and HTTP.fullmatch(e["source"])):
            out.append(f"{ew}: source {e['source']!r} is not an http(s) URL")
        if ("episode" in e) != ("time" in e):
            out.append(f"{ew}: episode and time come together")
        if "episode" in e and e["episode"] not in episodes:
            out.append(f"{ew}: episode {e['episode']!r} is not in data/episodes")
        if "time" in e:
            try:
                seconds(e["time"])
            except SystemExit as x:
                out.append(f"{ew}: {x}")
        if "source" not in e and not ("episode" in e and "time" in e):
            out.append(f"{ew}: needs a source, or an episode and a time")
    return out


def notes_problems(root: Root, stories: dict, owner: dict[str, str]) -> list[str]:
    """data/notes/<story id>.json: `Root.load_notes` checks the shape and the status; here the story (or an alias of
    one) exists and every entry has by, date and text."""
    try:
        notes = root.load_notes()
    except SystemExit as e:
        return [str(e)]
    out: list[str] = []
    for key, entries in sorted(notes.items()):
        where = f"data/notes/{key}.json"
        if key not in stories and key not in owner:
            out.append(f"{where}: {key!r} is no story id or alias")
        for i, e in enumerate(entries):
            ew = f"{where} entry {i + 1}"
            for k in sorted(set(e) - set(NOTE_KEYS)):
                out.append(f"{ew}: unknown field {k!r} (the fields are {', '.join(NOTE_KEYS)})")
            for k in ("by", "text"):
                if not text_field(e.get(k)):
                    out.append(f"{ew}: {k} must be a non-empty string")
            if not (isinstance(e.get("date"), str) and DATE.fullmatch(e["date"])):
                out.append(f"{ew}: date {e.get('date')!r} is not YYYY, YYYY-MM or YYYY-MM-DD")
    return out


def built_story_problems(root: Root) -> list[str]:
    """When site/data.json exists, every story in it carries exactly the keys build writes (build.STORY_KEYS),
    so a stale build (one still carrying a retired field) fails check until build runs again."""
    f = root.site / "data.json"
    if not f.exists():
        return []
    out = []
    for s in load_json(f).get("stories", []):
        if set(s) != STORY_KEYS:
            extra, missing = sorted(set(s) - STORY_KEYS), sorted(STORY_KEYS - set(s))
            out.append(f"site/data.json story {s.get('id')}: keys out of step with build"
                       + (f", extra {extra}" if extra else "") + (f", missing {missing}" if missing else "") + ": run pipeline.build")
        elif any("repeats" not in t for t in s["tellings"]):
            out.append(f"site/data.json story {s.get('id')}: a telling has no repeats: run pipeline.build")
    return out


def problems(root: Root, asset_map: tuple[dict | None, list[str]] | None = None) -> list[str]:
    """Every problem under the root; `asset_map` is `read_asset_map(root)` when the caller has read it already."""
    out: list[str] = []
    try:
        stories, people, episodes, documents = (root.load_dir(d) for d in (root.stories, root.people, root.episodes, root.documents))
        eras, places = root.eras(), root.places()
    except SystemExit as e:
        return [str(e)]
    era_ids = {e["id"] for e in eras}
    place_ids = {p["id"] for p in places}
    caps: dict[str, Captions] = {}
    try:
        owner = root.story_aliases(stories)
    except SystemExit as e:
        return [str(e)]
    try:
        aliases = person_aliases(root.path)
    except SystemExit as e:
        out.append(str(e))
        aliases = {}
    clip_groups: list = []
    if (root.data / "clips.json").exists():
        try:
            ledger = load_json(root.data / "clips.json")
            bad = clips.ledger_problems(ledger, episodes)
            out += bad
            if not bad:
                clip_groups = ledger["groups"]
        except SystemExit as e:
            out.append(str(e))
    named: set[str] = set()  # the person ids the candidates' names resolve to (merge creates each)
    for f in sorted(root.candidates.glob("*.json")) if root.candidates.exists() else []:
        try:
            batch = load_json(f)
        except SystemExit as e:
            out.append(str(e))
            continue
        for c in batch.get("candidates", []):
            for n in [c.get("teller")] + list(c.get("cites") or []):
                if isinstance(n, str) and n.strip():
                    named.add(person_id(n, aliases))
        for c in batch.get("candidates", []):
            link = c.get("link")
            if link is None:
                continue
            where = f"{rel(f, root.path)}: {c.get('title')!r}"
            if link.get("decision") not in ("same", "variant", "new"):
                out.append(f"{where}: link decision {link.get('decision')!r} is not same, variant or new")
                continue
            if link["decision"] == "new":
                continue
            target = link.get("story") if link.get("story") in stories else owner.get(link.get("story"))
            if target is None:
                out.append(f"{where}: linked {link['decision']} to {link.get('story')!r}, which is no story or alias")
                continue
            if link["decision"] == "same":
                for t in stories[target]["tellings"]:
                    if t.get("episode") == batch.get("episode") and norm_ws(t.get("quote") or "") == norm_ws(c.get("quote") or "") \
                            and not (t.get("link_reason") or "").strip():
                        out.append(f"{where}: the telling its same link added to {target} has no link_reason")
    out += alias_problems(aliases, people, named)
    for sid, s in sorted(stories.items()):
        where = f"story {sid}"
        for key in ("id", "title", "tellings", "related"):
            if key not in s:
                out.append(f"{where}: missing {key}")
        if "summary" in s:
            out.append(f"{where}: carries the retired field summary (the page shows plain; strip the key from the story file)")
        if not s.get("tellings"):
            out.append(f"{where}: no telling (a story without a quote is a note, not a story)")
        if s.get("era") is not None and s["era"] not in era_ids:
            out.append(f"{where}: era {s['era']!r} is not in eras.json")
        if s.get("place") is not None and s["place"] not in place_ids:
            out.append(f"{where}: place {s['place']!r} is not in places.json")
        if s.get("place_text") is not None and not isinstance(s["place_text"], str):
            out.append(f"{where}: place_text must be a string or null")
        if s.get("kind") is not None and s["kind"] not in STORY_KINDS:
            out.append(f"{where}: kind {s['kind']!r} is not a story kind")
        y = s.get("years")
        if y is not None:
            if not isinstance(y, dict) or not all(isinstance(y.get(k), int) for k in ("from", "to")):
                out.append(f"{where}: years must be {{from, to}} integers or null")
            elif y["from"] > y["to"]:
                out.append(f"{where}: years from {y['from']} is after to {y['to']}")
            elif s.get("era") is not None:
                era = next(e for e in eras if e["id"] == s["era"]) if s["era"] in era_ids else None
                if era and not (era["from"] <= y["from"] <= era["to"]):
                    out.append(f"{where}: era {s['era']} does not hold {y['from']}")
        if "score" in s and s["score"] is not None and (isinstance(s["score"], bool) or not isinstance(s["score"], (int, float))):
            out.append(f"{where}: score must be absent, null or numeric")
        if "plain" in s and (not isinstance(s["plain"], str) or not s["plain"].strip()):
            out.append(f"{where}: plain must be a non-empty string when present")
        if "plain_by" in s:
            if s["plain_by"] != "hand":
                out.append(f"{where}: plain_by must be \"hand\" when present, got {s['plain_by']!r}")
            if "plain" not in s:
                out.append(f"{where}: plain_by without a plain telling")
        for i, t in enumerate(s.get("tellings") or []):
            tw = f"{where} telling {i + 1}"
            ep, doc = t.get("episode"), t.get("document")
            if bool(ep) == bool(doc):
                out.append(f"{tw}: needs exactly one of episode or document")
            if t.get("teller") not in people:
                out.append(f"{tw}: teller {t.get('teller')!r} is not in data/people")
            if t.get("kind") not in TELLING_KINDS:
                out.append(f"{tw}: kind {t.get('kind')!r} is not a telling kind")
            for c in t.get("cites", []):
                if c not in people:
                    out.append(f"{tw}: cites {c!r}, not in data/people")
            own = t.get("teller_was") or t.get("teller")  # a replay's cites are those of the teller it was
            if own in t.get("cites", []):
                out.append(f"{tw}: cites its own teller {own!r}")
            for d in t.get("documents", []):
                if d not in documents:
                    out.append(f"{tw}: credits document {d!r}, not in data/documents")
            if doc and doc not in documents:
                out.append(f"{tw}: document {doc!r} is not in data/documents")
            out += document_cites_problems(tw, t)
            if not (t.get("quote") or "").strip():
                out.append(f"{tw}: no quote")
            if "difference" in t and not (t.get("link_reason") or "").strip():
                out.append(f"{tw}: has a difference but no link_reason")
            if "replay_of" in t or "teller_was" in t:
                out += replay_problems(tw, t, episodes, people, clip_groups)
            if ep:
                if ep not in episodes:
                    out.append(f"{tw}: episode {ep!r} is not in data/episodes")
                    continue
                if not isinstance(t.get("from_s"), (int, float)):
                    out.append(f"{tw}: from_s must be seconds")
                if ep not in caps:
                    try:
                        caps[ep] = Captions(root.caption_text(episodes[ep]))
                    except SystemExit as e:
                        out.append(f"{tw}: {e}")
                        continue
                if extract.QUOTE_TIMECODE.search(t.get("quote") or ""):
                    out.append(f"{tw}: quote holds a caption time code: {t['quote'][:60]!r}")
                if t.get("quote") and not caps[ep].contains(t["quote"]):
                    out.append(f"{tw}: quote is not a verbatim substring of {ep}'s caption text: {t['quote'][:60]!r}")
        if "discussion" in s:
            out += discussion_problems(where, s["discussion"], episodes)
        for r in s.get("related") or []:
            if r.get("story") not in stories:
                out.append(f"{where}: related story {r.get('story')!r} does not exist")
            if r.get("relation") not in RELATIONS:
                out.append(f"{where}: relation {r.get('relation')!r} is not one of {RELATIONS}")
    out += notes_problems(root, stories, owner)
    out += images.problems(root, stories, owner, people)
    out += person_fold_problems(root, stories, people, episodes, clip_groups, aliases)
    out += document_fold_problems(root, stories, documents)
    out += sources.problems(root, stories, documents)
    out += page_kinds_problems()
    out += page_asset_prefixes_problems()
    out += page_manifest_problems()
    out += (asset_map if asset_map is not None else read_asset_map(root))[1]
    out += built_story_problems(root)
    for eid, e in episodes.items():
        if e.get("captions") and not (root.path / e["captions"]).exists():
            out.append(f"episode {eid}: captions file {e['captions']} is missing")
        if e.get("captions_source") not in (None, "gemini"):
            out.append(f"episode {eid}: captions_source {e['captions_source']!r} is not gemini or absent")
        if e.get("captions_source") == "gemini" and not isinstance(e.get("timestamps_approximate"), bool):
            out.append(f"episode {eid}: a gemini episode needs timestamps_approximate true or false")
    return out


def document_cites_problems(tw: str, t: dict) -> list[str]:
    """A document telling (the source's own words) cites nobody: the score drops every cite of a source's
    author, so an author's telling that cited its citer would turn the author into the repetition."""
    if t.get("document") and t.get("cites"):
        return [f"{tw}: a document telling cites {t['cites']}; the source's own words cite nobody"]
    return []


def replay_problems(tw: str, t: dict, episodes: dict, people: dict, groups: list) -> list[str]:
    """A telling marked by the clips stage: `replay_of` names an episode (or is `{"outside": true}`),
    `teller_was` a person, and both are what data/clips.json makes of the telling."""
    if not t.get("episode"):
        return [f"{tw}: replay_of or teller_was on a telling without an episode"]
    out: list[str] = []
    r = t.get("replay_of")
    if "replay_of" in t and r != {"outside": True}:
        if not (isinstance(r, dict) and set(r) == {"episode", "from_s"} and isinstance(r["from_s"], (int, float))):
            out.append(f"{tw}: replay_of {r!r} must be {{episode, from_s}} or {{\"outside\": true}}")
        elif r["episode"] not in episodes:
            out.append(f"{tw}: replay_of episode {r['episode']!r} is not in data/episodes")
    if "teller_was" in t and t["teller_was"] not in people:
        out.append(f"{tw}: teller_was {t['teller_was']!r} is not in data/people")
    if not out and clips.corrected(t, groups) != t:
        out.append(f"{tw}: replay_of and teller_was are not what data/clips.json makes of this telling "
                   f"(no clip group covers it, or its speaker or origin differ): run pipeline.clips")
    return out


def person_fold_problems(root: Root, stories: dict, people: dict, episodes: dict, clip_groups: list,
                         aliases: dict[str, str]) -> list[str]:
    """data/person-folds.json well formed and applied: no member id has a person file or is named where a
    person id goes (a telling, a cite, a story's profile, an episode's host or guests, a clip, an image
    directory or a person picture, an alias target: `people.reference_sites`); every person's `aliases` is a
    list of ids that are no person file and belong to no other person. `aliases` is data/person-aliases.json
    as `person_aliases` loaded it."""
    out: list[str] = []
    f = people_stage.folds_path(root)
    doc = load_json(f) if f.exists() else {"groups": [], "distinct": []}
    bad = people_stage.fold_file_problems(doc, rel(f, root.path))
    out += bad
    claimed: dict[str, str] = {}
    for pid, p in sorted(people.items()):
        al = p.get("aliases", [])
        if not (isinstance(al, list) and all(isinstance(a, str) for a in al)):
            out.append(f"person {pid}: aliases must be a list of person ids")
            continue
        for a in al:
            if a in people:
                out.append(f"person {pid}: alias {a!r} is also a person file (run pipeline.people --fold)")
            if a in claimed:
                out.append(f"person {pid}: alias {a!r} is also an alias of {claimed[a]}")
            claimed.setdefault(a, pid)
    if bad:
        return out
    groups = doc["groups"]
    out += people_stage.distinct_person_problems(doc["distinct"], set(people), rel(f, root.path))
    to = people_stage.fold_map(groups)
    for m in sorted(m for m in to if m in people):
        out.append(f"person-folds.json: member {m!r} still has data/people/{m}.json (run pipeline.people --fold)")
    for g in groups:
        if g["canonical"] not in people:
            out.append(f"person-folds.json: canonical {g['canonical']!r} has no person file (run pipeline.people --fold)")
    for x, w in people_stage.reference_sites(stories, episodes, clip_groups, images.load_sidecars(root), aliases):
        if isinstance(x, str) and x in to:
            out.append(f"{w}: names {x!r}, which person-folds.json folds into {to[x]!r} (run pipeline.people --fold)")
    return out


def document_fold_problems(root: Root, stories: dict, documents: dict) -> list[str]:
    """data/document-folds.json well formed and applied: no member id has a document file or is named where a
    document id goes (`documents.reference_sites`), every canonical has its document file and holds every member
    in its `aliases` (so merge and sources map the member to it), and no other document holds a member as an alias;
    every document's `aliases` is a list of ids that are no document file and belong to no other document."""
    out: list[str] = []
    f = documents_stage.folds_path(root)
    groups = load_json(f) if f.exists() else []
    bad = documents_stage.group_problems(groups, rel(f, root.path))
    out += bad
    claimed: dict[str, str] = {}
    for did, d in sorted(documents.items()):
        al = d.get("aliases", [])
        if not (isinstance(al, list) and all(is_document_id(a) for a in al)):
            out.append(f"document {did}: aliases must be a list of document ids")
            continue
        for a in al:
            if a in documents:
                out.append(f"document {did}: alias {a!r} is also a document file (run pipeline.documents --fold)")
            if a in claimed:
                out.append(f"document {did}: alias {a!r} is also an alias of {claimed[a]}")
            claimed.setdefault(a, did)
    if bad:
        return out
    to = documents_stage.fold_map(groups)
    for m in sorted(m for m in to if m in documents):
        out.append(f"document-folds.json: member {m!r} still has data/documents/{m}.json (run pipeline.documents --fold)")
    for g in groups:
        c = g["canonical"]
        if c not in documents:
            out.append(f"document-folds.json: canonical {c!r} has no document file (run pipeline.documents --fold)")
            continue
        for m in g["members"]:
            if m not in documents and m not in documents[c].get("aliases", []):
                out.append(f"document-folds.json: member {m!r} is not in the aliases of its canonical {c!r} "
                           f"(data/documents/{c}.json), so merge and sources would not map it there")
    for a, did in sorted(claimed.items()):
        if to.get(a, did) != did:
            out.append(f"document {did}: alias {a!r} is a member document-folds.json folds into {to[a]!r}, not into {did!r}")
    try:
        manifests = documents_stage.load_manifests(root)
    except SystemExit as e:
        return out + [str(e)]
    for x, w in documents_stage.reference_sites(stories, manifests, root.path):
        if isinstance(x, str) and x in to:
            out.append(f"{w}: names document {x!r}, which document-folds.json folds into {to[x]!r} (run pipeline.documents --fold)")
    return out


def alias_problems(aliases: dict[str, str], people: dict, named: set[str]) -> list[str]:
    out: list[str] = []
    for key, pid in sorted(aliases.items()):
        where = f"person-aliases.json: {key!r} -> {pid!r}"
        if pid not in people and pid not in named:
            out.append(f"{where}: the target has no person file and no candidate names it")
        if pid in aliases:
            out.append(f"{where}: the target is itself an alias (of {aliases[pid]!r}); point at the final id")
        if key in people and key != pid:
            out.append(f"{where}: the alias is the id of another person (data/people/{key}.json); fold that file into {pid}")
    return out


def asset_expectations(root: Root, read: tuple[dict | None, list[str]]) -> list[str]:
    """The fixture's publish/assets.json is read as a map, and the pictures it leaves out are
    expect.json's `assets.unmapped` (the count the warning gives)."""
    want = load_json(root.path / "expect.json").get("assets")
    if want is None:
        return ["expect: expect.json has no `assets` block for the fixture's publish/assets.json"]
    if read[0] is None:
        return [f"expect: the fixture's {ASSET_MAP} was not read as a map ({read[1]})"]
    got = len(unmapped_pictures(root, read[0]))
    return [] if got == want["unmapped"] else [f"expect: {got} picture(s) without an asset in {ASSET_MAP}, expected {want['unmapped']}"]


def expectations(root: Root) -> list[str]:
    """The fixture's expect.json against the chain's result and the extraction helpers."""
    from . import captions
    f = root.path / "expect.json"
    if not f.exists():
        return [f"fixture has no {f.name}"]
    exp, out = load_json(f), []
    for e in exp.get("times", []):
        batch = load_json(root.candidates / f"{e['episode']}.json")
        hits = [c for c in batch["candidates"] if c["title"] == e["title"]]
        if not hits:
            out.append(f"expect: {e['episode']} {e['title']!r} was not kept (dropped: {[d['title'] for d in batch['dropped']]})")
        elif hits[0]["from_s"] != e["from_s"]:
            out.append(f"expect: {e['episode']} {e['title']!r} at {hits[0]['from_s']}s, expected {e['from_s']}s")
    for pid in exp.get("absent_people", []):
        if (root.people / f"{pid}.json").exists():
            out.append(f"expect: data/people/{pid}.json exists; the person aliases or folds should have folded it")
    for e in exp.get("titles", []):
        got = captions.host_and_guests(e["show"], e["title"])
        if got != (e["host"], e["guests"]):
            out.append(f"expect: host_and_guests({e['show']!r}, {e['title']!r}) gave {got}, expected {(e['host'], e['guests'])}")
    eps = root.path / "refill-episodes"
    eps.mkdir()
    before = {"id": "FIXTUREREFL", "show": "American Alchemy", "title": "A made up title (Ft. Bo Fixture)",
              "host": None, "guests": [], "captions": "untouched", "published": "2026-01-04"}
    (eps / "FIXTUREREFL.json").write_text(json.dumps(before), encoding="utf-8")
    changed = captions.refill(eps)
    after = load_json(eps / "FIXTUREREFL.json")
    if len(changed) != 1 or after != {**before, "host": "jesse-michels", "guests": ["Bo Fixture"]}:
        out.append(f"expect: captions.refill changed {len(changed)} file(s) and wrote {after}")
    if captions.refill(eps):
        out.append("expect: a second captions.refill changed a file")
    stories = root.load_dir(root.stories)
    want = exp.get("stories", {})
    for sid in sorted(set(stories) ^ set(want)):
        out.append(f"expect: story {sid} {'exists but is not' if sid in stories else 'is missing, though it is'} in expect.json")
    for sid, e in sorted(want.items()):
        s = stories.get(sid)
        if s is None:
            continue
        got = {"tier": s.get("tier"), "contradicted": (s.get("profile") or {}).get("contradicted"), "attestation": s.get("attestation")}
        if got != {k: e[k] for k in got}:
            out.append(f"expect: story {sid} has {got}, expected {({k: e[k] for k in got})}")
        if "tellers" in e and (s.get("profile") or {}).get("tellers") != e["tellers"]:
            out.append(f"expect: story {sid} has independent tellers {(s.get('profile') or {}).get('tellers')}, expected {e['tellers']}")
        if "cites" in e and [t.get("cites", []) for t in s["tellings"]] != e["cites"]:
            out.append(f"expect: story {sid} has cites {[t.get('cites', []) for t in s['tellings']]}, expected {e['cites']}")
        if "years" in e and s.get("years") != e["years"]:
            out.append(f"expect: story {sid} has years {s.get('years')}, expected {e['years']}")
        if "aliases" in e and sorted(s.get("aliases", [])) != sorted(e["aliases"]):
            out.append(f"expect: story {sid} has aliases {s.get('aliases', [])}, expected {e['aliases']}")
        told_in = sorted({t["episode"] for t in s["tellings"] if t.get("episode")})
        if "episodes" in e and told_in != e["episodes"]:
            out.append(f"expect: story {sid} is told in {told_in}, expected {e['episodes']}")
        if "difference_tellings" in e:
            idx = [i for i, t in enumerate(s["tellings"]) if (t.get("difference") or "").strip()]
            if idx != e["difference_tellings"]:
                out.append(f"expect: story {sid}: the tellings with a difference are {idx}, expected {e['difference_tellings']}")
        for eid, fields in e.get("as_told", {}).items():
            told = next((t.get("as_told") or {} for t in s["tellings"] if t.get("episode") == eid), {})
            for k, v in fields.items():
                if told.get(k) != v:
                    out.append(f"expect: story {sid}: the telling from {eid} has as_told {k} {told.get(k)!r}, expected {v!r}")
    built = {s["id"]: s for s in load_json(root.site / "data.json")["stories"]}
    for sid, e in sorted(want.items()):
        b = built.get(sid)
        if b is None:
            out.append(f"expect: story {sid} is not in site/data.json")
            continue
        if not isinstance(b.get("discussion"), list) or not isinstance(b.get("notes_open"), int):
            out.append(f"expect: story {sid} in site/data.json lacks a discussion list or a notes_open count")
            continue
        if len(b["discussion"]) != e.get("discussion", 0):
            out.append(f"expect: story {sid} has {len(b['discussion'])} discussion entries in site/data.json, expected {e.get('discussion', 0)}")
        if b["notes_open"] != e.get("notes_open", 0):
            out.append(f"expect: story {sid} has notes_open {b['notes_open']} in site/data.json, expected {e.get('notes_open', 0)}")
        if "repeats" in e and [t.get("repeats") for t in b["tellings"]] != e["repeats"]:
            out.append(f"expect: story {sid} has repeats {[t.get('repeats') for t in b['tellings']]} in site/data.json, expected {e['repeats']}")
        files = [i.get("file") for i in b.get("images", [])] if isinstance(b.get("images"), list) else None
        if files != e.get("images", []):
            out.append(f"expect: story {sid} has images {files} in site/data.json, expected {e.get('images', [])}")
    prepared = load_json(root.path / "explain.json")
    plain = load_json(root.site / "plain.json")
    for sid in sorted(set(plain) - set(built)):
        out.append(f"expect: site/plain.json names {sid}, which is not a story in site/data.json")
    for sid, b in sorted(built.items()):
        if "plain" in b:
            out.append(f"expect: story {sid} carries plain in site/data.json; it belongs in site/plain.json")
        if not isinstance(plain.get(sid), str) or not plain[sid].strip():
            out.append(f"expect: story {sid} has no plain telling in site/plain.json")
            continue
        src = load_json(root.stories / f"{sid}.json")
        if src.get("plain_by") == "hand":
            if sid in prepared:
                out.append(f"expect: story {sid} is hand-written and must not be in explain.json")
            if plain[sid] != src["plain"]:
                out.append(f"expect: story {sid}: the hand-written plain telling did not reach site/plain.json unchanged")
        elif sid not in prepared:
            out.append(f"expect: story {sid} has a plain telling that explain.json did not give")
        elif plain[sid] != prepared[sid]:
            out.append(f"expect: story {sid}: plain in site/plain.json differs from explain.json")
    for sid in exp.get("plain_by_hand", []):
        src = load_json(root.stories / f"{sid}.json")
        if src.get("plain_by") != "hand":
            out.append(f"expect: story {sid} must still carry plain_by \"hand\" after the chain")
    people_built = load_json(root.site / "data.json")["people"]
    want_img = exp.get("people_images", {})
    for pid, pv in sorted(people_built.items()):
        got = (pv.get("image") or {}).get("file") if "image" in pv else "absent"
        if got != want_img.get(pid):
            out.append(f"expect: person {pid} has image {got!r} in site/data.json, expected {want_img.get(pid)!r}")
    for pid, e in sorted(exp.get("people_fold", {}).items()):
        f = root.people / f"{pid}.json"
        p = load_json(f) if f.exists() else {}
        if (p.get("name"), p.get("aliases")) != (e["name"], e["aliases"]):
            out.append(f"expect: person {pid} has name {p.get('name')!r} and aliases {p.get('aliases')}, expected {e['name']!r} and {e['aliases']}")
        if people_built.get(pid, {}).get("aliases") != e["aliases"]:
            out.append(f"expect: person {pid} has aliases {people_built.get(pid, {}).get('aliases')} in site/data.json, expected {e['aliases']}")
    out += image_refusal_problems(root)
    out += image_lead_problems(root)
    out += image_stand_in_problems(root)
    out += image_ingest_problems(root)
    out += person_fold_refusal_problems()
    out += document_fold_expectations(root, exp)
    out += document_fold_refusal_problems()
    flare = built.get("the-lantern-was-a-flare-1958", {}).get("discussion", [])
    if len(flare) < 2 or not str(flare[1].get("url", "")).endswith("t=27"):
        out.append(f"expect: the flare's second discussion entry has url {flare[1].get('url') if len(flare) > 1 else None!r}, expected one ending t=27")
    notes_file = root.notes / "the-lantern-was-a-flare-1958.json"
    kept = notes_file.read_text(encoding="utf-8")
    notes_file.write_text(json.dumps([{"by": "a", "date": "2026", "text": "t", "status": "Open"}]), encoding="utf-8")
    try:
        root.load_notes()
        out.append("expect: load_notes accepted a note with status 'Open'")
    except SystemExit:
        pass
    finally:
        notes_file.write_text(kept, encoding="utf-8")
    out += fold_discussion_problems()
    out += link_group_problems()
    out += clips_expectations(root, exp)
    out += clips_refusal_problems(root)
    out += replay_weight_problems()
    out += document_telling_cites_problems()
    out += cite_edges_problems()
    out += near_duplicate_problems()
    ledger = root.data / "links.json"
    got = [d["key"] for d in (load_json(ledger).get("downgraded", []) if ledger.exists() else [])]
    if got != exp.get("downgraded", []):
        out.append(f"expect: data/links.json downgraded {got}, expected {exp.get('downgraded', [])}")
    for e in exp.get("person_ids", []):
        got = (person_id(e["name"], person_aliases(root.path)), person_id(e["name"], person_aliases(REPO)))
        if got != (e["fixture"], e["repo"]):
            out.append(f"expect: {e['name']!r} resolves to {got} against the fixture and the repo root, expected {(e['fixture'], e['repo'])}")
    ep = load_json(root.episodes / "FIXTURE0001.json")
    template = (REPO / "prompts" / "extract.md").read_text(encoding="utf-8")
    prompt = extract.prompt_for(template, ep, "[0:00:00] words", "the host Ada Fixture")
    for line in (f"Title: {ep['title']}", f"Published: {ep['published']}"):
        if line not in prompt.splitlines():
            out.append(f"expect: the extraction prompt has no line {line!r}")
    if any(k in prompt for k in extract.PLACEHOLDERS):
        out.append("expect: the extraction prompt still holds a placeholder")
    return out


def _image_context(root: Root):
    stories, people = root.load_dir(root.stories), root.load_dir(root.people)
    return stories, root.story_aliases(stories), people


def image_refusal_problems(root: Root) -> list[str]:
    """`images.problems` refuses each kind of bad sidecar or file, written one at a time into the
    fixture root and removed again: the fixture's own images must pass, and each case must be named."""
    import struct
    stories, alias, people = _image_context(root)
    vault = "the-vault-beneath-mount-fictus-1971"
    good = load_json(root.data / "images" / "bo-fixture" / "1.json")
    png = (root.site / "images" / "bo-fixture" / "1.png").read_bytes()
    big = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 600, 40, 8, 2, 0, 0, 0)
    story_sc = {**good, "kind": "object", "caption": "A fictional crate."}
    opaque = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    alias_sc = load_json(root.data / "images" / vault / "1.json")
    alias_jpg = (root.site / "images" / vault / "1.jpg").read_bytes()
    survivor = alias[vault]  # the vault's directory is an alias; its survivor must not hold the same image_url
    lantern = "the-lantern-over-the-harbour-of-nowhere-1958"  # told by bo-fixture alone; survivor by two tellers
    person_sc = {**story_sc, "kind": "person", "person": "Someone Fixture"}
    stand_in = {**story_sc, "caption": "A fictional crate. It stands in for the one in the vault.", "stand_in": True}
    cases = [  # (what, owner dir, n, sidecar or None, site file bytes or None, ext, the words the problem must carry, None when it must pass)
        ("a fair-use headshot", "bo-fixture", 2, {**good, "licence_kind": "fair-use"}, png, "png", "never fair use"),
        ("a headshot as a story's picture", vault, 2, {**good, "file": f"images/{vault}/2.png"}, png, "png", "does not fit a story owner"),
        ("an object owned by a person", "bo-fixture", 2, {**story_sc}, png, "png", "does not fit a person owner"),
        ("an owner that is nothing", "nobody-fixture", 1, {**good, "file": "images/nobody-fixture/1.png"}, png, "png", "is no story id, alias or person id"),
        ("an unknown field", "bo-fixture", 2, {**good, "photographer": "x"}, png, "png", "unknown field 'photographer'"),
        ("a missing licence", "bo-fixture", 2, {k: v for k, v in good.items() if k != "licence"}, png, "png", "missing licence"),
        ("a source that is not http(s)", "bo-fixture", 2, {**good, "source": "file:///x"}, png, "png", "is not an http(s) URL"),
        ("a missing file", "bo-fixture", 2, {**good}, None, "png", "does not exist"),
        ("a file that is no image", "bo-fixture", 2, {**good}, b"not an image at all", "png", "neither a JPEG nor a PNG"),
        ("a file at another path", "bo-fixture", 2, {**good, "file": "images/bo-fixture/7.png"}, png, "png", "must be images/bo-fixture/2.jpg"),
        ("a fair-use image above 480 px", vault, 2, {**story_sc, "licence_kind": "fair-use", "file": f"images/{vault}/2.png"}, big, "png", "larger than the 480 px"),
        ("a file no sidecar claims", "bo-fixture", 9, None, png, "png", "no sidecar under data/images claims it"),
        ("a PNG without transparency", "bo-fixture", 2, {**good}, opaque, "png", "without transparency"),
        ("an alias directory's image_url again under the survivor", survivor, 1, {**alias_sc, "file": f"images/{survivor}/1.jpg"}, alias_jpg, "jpg", "image_url is the same as"),
        ("a fair-use person picture", survivor, 2, {**person_sc, "licence_kind": "fair-use"}, png, "png", "never fair use"),
        ("a person picture naming no one", survivor, 2, {k: v for k, v in person_sc.items() if k != "person"}, png, "png", "names who it shows"),
        ("a person named on an object", survivor, 2, {**story_sc, "person": "Someone Fixture"}, png, "png", "belongs to a person picture only"),
        ("a person picture beside one other teller's story", lantern, 2, {**person_sc}, png, "png", "needs two or more independent tellers"),
        ("a person picture beside a story two tellers tell", survivor, 2, {**person_sc}, png, "png", None),
        ("a person picture beside the person's own story", lantern, 2, {**person_sc, "person": "bo-fixture"}, png, "png", None),
        ("a stand-in whose caption does not say so", survivor, 2, {**stand_in, "caption": "A fictional crate."}, png, "png", "with the words 'stands in for'"),
        ("a fair-use stand-in", survivor, 2, {**stand_in, "licence_kind": "fair-use"}, png, "png", "a stand-in must be free-licensed"),
        ("a stand-in of kind person", survivor, 2, {**stand_in, "kind": "person", "person": "Someone Fixture"}, png, "png", "never a person picture"),
        ("a stand-in headshot", "bo-fixture", 2, {**stand_in, "kind": "headshot"}, png, "png", "stand_in belongs to a story's picture"),
        ("a stand_in of false", survivor, 2, {**stand_in, "stand_in": False}, png, "png", "stand_in is true or left out"),
    ]
    out: list[str] = []
    for what, owner_dir, n, sc, data, ext, words in cases:
        sc_file = root.data / "images" / owner_dir / f"{n}.json"
        img = root.site / "images" / owner_dir / f"{n}.{ext}"
        made = []
        if sc is not None:
            sc ={**sc, "file": sc["file"] if sc.get("file") != good["file"] else f"images/{owner_dir}/{n}.{ext}"}
            sc_file.parent.mkdir(parents=True, exist_ok=True)
            sc_file.write_text(json.dumps(sc), encoding="utf-8")
            made.append(sc_file)
        if data is not None:
            img.parent.mkdir(parents=True, exist_ok=True)
            img.write_bytes(data)
            made.append(img)
        try:
            got = images.problems(root, stories, alias, people)
        finally:
            for f in made:
                f.unlink()
            for d in {f.parent for f in made}:
                if not any(d.iterdir()):
                    d.rmdir()
        if words is None:
            if got:
                out.append(f"expect: images.problems refused {what}: {got}")
        elif not any(words in g for g in got):
            out.append(f"expect: images.problems let {what} through (got {got})")
    left = images.problems(root, stories, alias, people)
    if left:
        out.append(f"expect: the fixture's own images have problems after the refusal cases: {left}")
    return out


def image_lead_problems(root: Root) -> list[str]:
    """The picture marked `lead` stands first in the story's block whatever its directory, number and kind,
    and is the only one to carry the field; a second lead under the story's alias stops check and build, and
    a lead that is not true or is on a headshot is refused."""
    vault = "the-vault-beneath-mount-fictus-1971"  # an alias directory holding one place-then picture
    stories, alias, people = _image_context(root)
    survivor = alias[vault]
    sc = {**load_json(root.data / "images" / "bo-fixture" / "1.json"), "kind": "object", "caption": "A fictional crate."}
    png = (root.site / "images" / "bo-fixture" / "1.png").read_bytes()
    held = load_json(root.data / "images" / vault / "1.json")
    out: list[str] = []
    try:
        (root.site / "images" / survivor).mkdir(parents=True)
        for n in (1, 2):
            save_json(root.data / "images" / survivor / f"{n}.json",
                      {**sc, "file": f"images/{survivor}/{n}.png", "image_url": f"https://example.org/fixture/lead{n}.png",
                       **({"lead": True} if n == 2 else {})})
            (root.site / "images" / survivor / f"{n}.png").write_bytes(png)
        if got := images.problems(root, stories, alias, people):
            out.append(f"expect: images.problems refused a story's lead picture: {got}")
        got = [(b["file"], b.get("lead")) for b in images.blocks(root, stories, alias, people)[0][survivor]]
        want = [(f"images/{survivor}/2.png", True), (f"images/{survivor}/1.png", None), (held["file"], None)]
        if got != want:
            out.append(f"expect: images.blocks gave {got}, expected the lead picture first: {want}")
        save_json(root.data / "images" / vault / "1.json", {**held, "lead": True})
        if not any("a second lead picture" in g for g in images.problems(root, stories, alias, people)):
            out.append("expect: images.problems let a second lead picture under the story's alias through")
        try:
            images.blocks(root, stories, alias, people)
            out.append("expect: images.blocks built a story with two lead pictures")
        except SystemExit as x:
            if "2 lead pictures" not in str(x):
                out.append(f"expect: images.blocks stopped on two lead pictures without saying so: {x}")
        for bad, typ, words in (({"lead": False}, "story", "lead is true or left out"), ({"lead": True}, "person", "not a headshot")):
            if not any(words in g for g in images.fields_problems("case", {**sc, **bad}, images.SIDECAR_KEYS, images.SIDECAR_OPTIONAL, typ)):
                out.append(f"expect: images.fields_problems let {bad} on a {typ}'s picture through")
    finally:
        save_json(root.data / "images" / vault / "1.json", held)
        for d in (root.data / "images" / survivor, root.site / "images" / survivor):
            shutil.rmtree(d, ignore_errors=True)
    return out


def image_stand_in_problems(root: Root) -> list[str]:
    """An `artwork` and a stand-in go through `images.ingest`, pass `images.problems` and reach the story's block,
    the stand-in alone carrying `stand_in` there and in its sidecar."""
    vault = "a-vault-under-mount-fictus-1971"
    stories, alias, people = _image_context(root)
    jpeg = (root.site / "images" / "the-vault-beneath-mount-fictus-1971" / "1.jpg").read_bytes()
    base = {"owner": vault, "source": "https://example.org/fixture/artwork", "licence": "Public domain (fixture)",
            "licence_kind": "free", "credit": "Fixture Survey Office"}
    entries = [{**base, "kind": "artwork", "image_url": "https://example.org/fixture/engraving.jpg",
                "caption": "A fictional engraving of the vault."},
               {**base, "kind": "object", "image_url": "https://example.org/fixture/other-crate.jpg",
                "caption": "A fictional crate of the same type. It Stands in for the one in the vault.", "stand_in": True}]
    want = [("artwork", None), ("object", True)]
    out: list[str] = []
    try:
        with mock.patch.object(images, "DOWNLOAD_PAUSE_S", 0):
            images.ingest(root, entries, fetch=lambda url: jpeg, echo=lambda line: None)
        if got := images.problems(root, stories, alias, people):
            out.append(f"expect: images.problems refused an artwork or a stand-in: {got}")
        got = [(sc["kind"], sc.get("stand_in")) for _, sc in images.load_sidecars(root)[vault]]
        if got != want:
            out.append(f"expect: images.ingest wrote the sidecars {got}, expected {want}")
        got = [(b["kind"], b.get("stand_in")) for b in images.blocks(root, stories, alias, people)[0][vault]][:2]
        if got != want:
            out.append(f"expect: images.blocks gave {got}, expected {want}")
    except SystemExit as x:
        out.append(f"expect: images.ingest refused an artwork and a stand-in: {x}")
    finally:
        for d in (root.data / "images" / vault, root.site / "images" / vault):
            shutil.rmtree(d, ignore_errors=True)
    return out


def image_ingest_problems(root: Root) -> list[str]:
    """`images.ingest` offline, with a downloader that serves the fixture's own JPEG: a new object
    image lands under the story id as 1.jpg with its sidecar, an image_url the alias directory already
    holds is kept, a second run keeps everything, a failed download stops the run or, with keep_going,
    is listed while the rest goes on, and a bad manifest is refused before anything is fetched. The
    files it makes pass `images.problems` and are removed afterwards."""
    jpeg = (root.site / "images" / "the-vault-beneath-mount-fictus-1971" / "1.jpg").read_bytes()
    asked: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        if url.endswith("/gone.jpg"):
            raise SystemExit(f"download failed: {url}: HTTP 404 Not Found")
        if url.endswith("/slow.jpg"):  # the real downloader, its urlopen timing out
            with mock.patch.object(images.urllib.request.OpenerDirector, "open", side_effect=TimeoutError("timed out")):
                return images.download(url)
        if url.endswith("/page.jpg"):
            return b"<html>"
        return jpeg

    def quiet(line: str) -> None:
        pass

    vault = "a-vault-under-mount-fictus-1971"
    entry = {"owner": vault, "kind": "object", "image_url": "https://example.org/fixture/crate.jpg",
             "source": "https://example.org/fixture/crate", "licence": "Public domain (fixture)", "licence_kind": "free",
             "credit": "Fixture Survey Office", "caption": "A fictional crate in a fictional vault.", "date": "1971-05"}
    held = {**entry, "owner": "the-vault-beneath-mount-fictus-1971", "image_url": "https://example.org/fixture/mount-fictus.jpg", "kind": "place-then"}
    out: list[str] = []
    made_dir = root.data / "images" / vault
    made_site = root.site / "images" / vault
    try:
        lines, failures = images.ingest(root, [entry, held], fetch=fetch, echo=quiet, today="2026-10-16")
        sc_file = made_dir / "1.json"
        if not sc_file.exists() or not (made_site / "1.jpg").exists():
            out.append(f"expect: images.ingest did not write {vault}/1.json and site/images/{vault}/1.jpg (printed {lines})")
        else:
            sc = load_json(sc_file)
            want = {"file": f"images/{vault}/1.jpg", **{k: entry[k] for k in ("kind", "caption", "source", "image_url", "licence", "licence_kind", "credit", "date")}, "fetched": "2026-10-16"}
            if sc != want or list(sc) != [k for k in images.SIDECAR_KEYS if k in sc]:
                out.append(f"expect: images.ingest wrote the sidecar {sc}, expected {want} in the schema's field order")
        if asked != [entry["image_url"]] or failures or not lines[1].startswith("kept"):
            out.append(f"expect: images.ingest fetched {asked} and printed {lines}, expected one fetch and the held image kept")
        asked.clear()
        lines, _ = images.ingest(root, [entry, held], fetch=fetch, echo=quiet)
        if asked or not all(l.startswith("kept") for l in lines):
            out.append(f"expect: a second images.ingest fetched {asked} and printed {lines}, expected everything kept")
        gone = {**entry, "image_url": "https://example.org/fixture/gone.jpg"}
        later = {**entry, "image_url": "https://example.org/fixture/lid.jpg", "licence_kind": "fair-use"}
        try:
            images.ingest(root, [gone, later], fetch=fetch, echo=quiet)
            out.append("expect: images.ingest went on after a failed download without keep_going")
        except SystemExit as x:
            if "HTTP 404" not in str(x) or "gone.jpg" not in str(x):
                out.append(f"expect: a failed download raised {x!s}, expected the URL and the HTTP status")
        waits = [images.throttle_wait(v, 30) for v in ("14", None, "Wed, 21 Oct 2026 07:28:00 GMT", "9999")]
        if waits != [15, 30, 30, images.THROTTLE_WAITS_S[-1]]:
            out.append(f"expect: throttle_wait gave {waits}, expected the header's seconds and one more, the default twice, the longest wait")
        lines, failures = images.ingest(root, [gone, later], fetch=fetch, echo=quiet, keep_going=True)
        if len(failures) != 1 or not (made_dir / "2.json").exists():
            out.append(f"expect: images.ingest with keep_going listed {failures} and wrote {sorted(p.name for p in made_dir.iterdir())}, expected one failure and 2.json")
        for what, url in (("a download that times out", "https://example.org/fixture/slow.jpg"),
                          ("a download that is no image", "https://example.org/fixture/page.jpg")):
            lines, failures = images.ingest(root, [{**entry, "image_url": url}], fetch=fetch, echo=quiet, keep_going=True)
            if len(failures) != 1 or url not in failures[0]:
                out.append(f"expect: images.ingest with keep_going listed {failures} for {what}, expected one failure naming {url}")
        stories, alias, people = _image_context(root)
        left = images.problems(root, stories, alias, people)
        if left:
            out.append(f"expect: the images ingest wrote fail the check: {left}")
        out += image_copy_problems(root, entry, jpeg, fetch, asked, quiet)
        out += picture_date_problems(root, entry, fetch, quiet)
        for what, bad in (("a fair-use headshot", {**entry, "owner": "bo-fixture", "kind": "headshot", "licence_kind": "fair-use"}),
                          ("an owner that is nothing", {**entry, "owner": "nobody-fixture"}),
                          ("a headshot for a story", {**entry, "kind": "headshot"}),
                          ("an object for a person", {**entry, "owner": "bo-fixture"}),
                          ("a file:// image_url", {**entry, "image_url": "file:///etc/hosts"}),
                          ("a missing credit", {k: v for k, v in entry.items() if k != "credit"})):
            asked.clear()
            try:
                images.ingest(root, [{**entry, "image_url": "https://example.org/fixture/first.jpg"}, bad], fetch=fetch, echo=quiet)
                out.append(f"expect: images.ingest accepted a manifest with {what}")
            except SystemExit:
                if asked:
                    out.append(f"expect: images.ingest fetched {asked} before refusing a manifest with {what}")
    finally:
        shutil.rmtree(made_dir, ignore_errors=True)
        shutil.rmtree(made_site, ignore_errors=True)
    return out


def image_copy_problems(root: Root, entry: dict, jpeg: bytes, fetch, asked: list[str], quiet) -> list[str]:
    """`images.ingest` with `from_root`, a prepared scratch root holding a sidecar and file at 1 under the owner: the
    entry its sidecar's image_url matches is copied, not fetched, under the destination's next free number with the
    bytes as they are and the scratch sidecar's `fetched`, an entry without a match is downloaded, and a scratch
    sidecar whose file is missing is refused before anything is written or fetched. Called inside
    `image_ingest_problems`, whose `finally` removes what lands under the owner; the scratch root is removed here."""
    vault = entry["owner"]
    scratch = root.path / "images-from-scratch"
    out: list[str] = []
    try:
        sr = Root(scratch)
        url = "https://example.org/fixture/copied.jpg"
        sc = {"file": f"images/{vault}/1.jpg", **{k: entry[k] for k in ("kind", "caption", "source")}, "image_url": url,
              **{k: entry[k] for k in ("licence", "licence_kind", "credit", "date")}, "fetched": "2026-10-01"}
        save_json(sr.data / "images" / vault / "1.json", sc)
        (sr.site / "images" / vault).mkdir(parents=True, exist_ok=True)
        (sr.site / "images" / vault / "1.jpg").write_bytes(jpeg)
        held = root.data / "images" / vault
        n = max(int(f.stem) for f in held.glob("*.json")) + 1
        asked.clear()
        copied = {**entry, "image_url": url}
        fresh = {**entry, "image_url": "https://example.org/fixture/fresh.jpg"}
        lines, failures = images.ingest(root, [copied, fresh], fetch=fetch, echo=quiet, today="2026-10-23", from_root=sr)
        got = load_json(held / f"{n}.json") if (held / f"{n}.json").exists() else None
        if got != {**sc, "file": f"images/{vault}/{n}.jpg"}:
            out.append(f"expect: images.ingest --from wrote {got} at {vault}/{n}, expected the scratch sidecar renumbered to {n} with its fetched kept")
        f = root.site / "images" / vault / f"{n}.jpg"
        if not f.exists() or f.read_bytes() != jpeg:
            out.append(f"expect: images.ingest --from did not copy the scratch file's bytes to site/images/{vault}/{n}.jpg")
        if asked != [fresh["image_url"]] or failures or not lines[0].startswith("copied"):
            out.append(f"expect: images.ingest --from fetched {asked} and printed {lines}, expected the copy and one fetch of the unmatched entry")
        stories, alias, people = _image_context(root)
        left = images.problems(root, stories, alias, people)
        if left:
            out.append(f"expect: the images copied with --from fail the check: {left}")
        (sr.site / "images" / vault / "1.jpg").unlink()
        save_json(sr.data / "images" / vault / "1.json", {**sc, "image_url": "https://example.org/fixture/lost.jpg"})
        asked.clear()
        before = {**snapshot(root.data), **snapshot(root.site)}
        try:
            images.ingest(root, [fresh, {**entry, "image_url": "https://example.org/fixture/lost.jpg"}], fetch=fetch, echo=quiet, from_root=sr)
            out.append("expect: images.ingest --from accepted a scratch sidecar whose file is missing")
        except SystemExit as x:
            if "does not exist" not in str(x):
                out.append(f"expect: a scratch sidecar whose file is missing was refused for another reason: {x}")
        if asked or {**snapshot(root.data), **snapshot(root.site)} != before:
            out.append(f"expect: images.ingest --from fetched {asked} or wrote files before refusing a scratch sidecar whose file is missing")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return out


PICTURE_IMAGE = {"kind": "object", "image_url": "https://example.org/fixture/century.jpg", "source": "https://example.org/fixture/century",
                 "licence": "Public domain (fixture)", "licence_kind": "free", "credit": "Fixture Survey Office",
                 "caption": "A fictional woodcut, made in the 16th century."}


def picture_date_problems(root: Root, entry: dict, fetch, quiet) -> list[str]:
    """A picture date of "16th century" is refused by `images.ingest` with the rule `common.PICTURE_DATE_RULE`, and a
    null date is absent: the entry lands with no `date` in its sidecar. Called inside `image_ingest_problems`, whose
    `finally` removes what lands under the owner."""
    out: list[str] = []
    try:
        images.ingest(root, [{**entry, **PICTURE_IMAGE, "date": "16th century"}], fetch=fetch, echo=quiet)
        out.append("expect: images.ingest accepted the picture date '16th century'")
    except SystemExit as x:
        if PICTURE_DATE_RULE not in str(x):
            out.append(f"expect: images.ingest refused the date '16th century' without the rule {PICTURE_DATE_RULE!r}: {x}")
    lines, _ = images.ingest(root, [{**entry, **PICTURE_IMAGE, "date": None}], fetch=fetch, echo=quiet)
    held = [sc for _, sc in images.load_sidecars(root).get(entry["owner"], []) if sc["image_url"] == PICTURE_IMAGE["image_url"]]
    if len(held) != 1 or "date" in held[0]:
        out.append(f"expect: images.ingest of a null date wrote {held} (printed {lines}), expected one sidecar with no date")
    return out


def link_group_problems() -> list[str]:
    """A group call of `link.run_candidates` on a tiny root, with a fake model: `#n` resolves to an
    earlier telling's provisional story or to the held story it joins, a `same` through `#n` at another
    grain is downgraded naming the real id, a refused answer is asked once more with a note, a second
    refusal stops the run, a run killed after one group resumes at the first unlinked candidate with the
    killed run's provisional stories offered again, every `same` or `variant` names a story in its
    `against`, and `--existing` refuses `--batch`."""
    from . import link, llm
    tmp = make_temp("nhi-link-group-")
    out: list[str] = []
    try:
        root = Root(tmp)
        root.stories.mkdir(parents=True)
        root.candidates.mkdir(parents=True)
        vault = {"id": "a-vault-1971", "title": "A vault under Mount Fictus", "years": {"from": 1971, "to": 1971},
                 "place_text": "Mount Fictus", "kind": "program", "related": [],
                 "tellings": [{"episode": "G0", "from_s": 1, "teller": "cy-fixture", "quote": "We dug a vault under the mountain.",
                               "kind": "firsthand", "cites": [], "documents": []}]}
        save_json(root.stories / "a-vault-1971.json", vault)
        def cand(title, kind, year, n):
            return {"title": title, "story_kind": kind, "years_text": str(year), "years": {"from": year, "to": year},
                    "place_text": None, "teller": "Ida Fixture", "kind": "firsthand", "quote": f"quote {n}",
                    "from_s": n, "to_s": n + 1, "cites": [], "documents": []}
        cands = [cand("The ring in the ice", "sighting", 1980, 1), cand("A melted ring", "sighting", 1980, 2),
                 cand("Guarding the vault", "program", 1971, 3), cand("The vault again", "program", 1971, 4),
                 cand("A crate in the vault", "incident", 1971, 5)]
        plan = {"The ring in the ice": ("new", None, "same"), "A melted ring": ("same", "The ring in the ice", "same"),
                "Guarding the vault": ("same", "a-vault-1971", "same"), "The vault again": ("same", "Guarding the vault", "same"),
                "A crate in the vault": ("same", "Guarding the vault", "narrower")}
        joined = {"Guarding the vault": "a-vault-1971"}  # a target in an earlier group: the story it ended in
        prompts: list[str] = []
        def model(bad=(), dead_after=None, always=False):
            def complete(prompt, schema, *, model, timeout):
                prompts.append(prompt)
                if dead_after is not None and len(prompts) > dead_after:
                    raise llm.LlmUnavailable("usage limit (fake)")
                titles = re.findall(r'<telling number="\d+">\ntitle: (.*)', prompt)
                ds = []
                for n, t in enumerate(titles, 1):
                    dec, target, grain = plan[t]
                    if target in titles:
                        story = f"#{titles.index(target) + 1}"
                    else:  # the earlier telling went in another group: name the story it joined
                        story = joined.get(target, target)
                    if t in bad and (always or "previous answer was refused" not in prompt):
                        story = "no-such-story"
                    ds.append({"candidate": n, "reason": f"fake reason {n}", "story": story, "grain": grain,
                               "decision": dec, "difference": ""})
                return {"decisions": ds}
            return complete
        f = root.candidates / "G1.json"
        save_json(f, {"episode": "G1", "candidates": cands})
        asker = link.Asker(root, "fake", 1, None, complete=model(bad={"A melted ring"}))
        link.run_candidates(root, None, asker)
        got = {c["title"]: c["link"] for c in load_json(f)["candidates"]}
        if asker.calls != 1 or len(prompts) != 2 or "previous answer was refused" not in prompts[1]:
            out.append(f"expect: a refused group must be asked once more with a note (calls {asker.calls}, prompts {len(prompts)})")
        if got["A melted ring"].get("story") != got["The ring in the ice"].get("id") or got["A melted ring"]["decision"] != "same":
            out.append(f"expect: '#1' must resolve to the ring's provisional story, got {got['A melted ring']}")
        if got["The vault again"].get("story") != "a-vault-1971":
            out.append(f"expect: '#n' of a telling that joined a held story must resolve to it, got {got['The vault again']}")
        dg = got["A crate in the vault"]
        if dg["decision"] != "new" or dg.get("downgraded", {}).get("story") != "a-vault-1971" or "#" in dg["downgraded"]["why"]:
            out.append(f"expect: a narrower same through '#n' must be downgraded naming a-vault-1971, got {dg}")
        if got["The ring in the ice"]["against"] != ["a-vault-1971"]:
            out.append(f"expect: the ring's against must be what its group was offered, ['a-vault-1971'], got {got['The ring in the ice']['against']}")
        for t, ln in got.items():
            if ln["decision"] in ("same", "variant") and ln["story"] not in ln["against"]:
                out.append(f"expect: {t!r} is {ln['decision']} {ln['story']}, which must be in its against {ln['against']}")
        ledger = load_json(root.data / "links.json")
        if [d["key"] for d in ledger.get("downgraded", [])] != ["A crate in the vault"]:
            out.append(f"expect: data/links.json must list the crate's downgrade, got {ledger.get('downgraded')}")
        save_json(f, {"episode": "G1", "candidates": [dict(c) for c in cands]})
        prompts.clear()
        try:
            link.run_candidates(root, None, link.Asker(root, "fake", 1, None, complete=model(bad=set(plan), always=True)))
            out.append("expect: a group refused twice must stop the run")
        except SystemExit:
            pass
        prompts.clear()
        try:
            link.run_candidates(root, None, link.Asker(root, "fake", 1, None, complete=model(dead_after=1)), size=2)
            out.append("expect: an unavailable model must stop the run")
        except llm.LlmUnavailable:
            pass
        linked = [c["title"] for c in load_json(f)["candidates"] if "link" in c]
        if linked != ["The ring in the ice", "A melted ring"]:
            out.append(f"expect: a run killed after its first group of two must keep exactly that group's links, got {linked}")
        prompts.clear()
        ring = next(c["link"] for c in load_json(f)["candidates"] if c["title"] == "The ring in the ice")
        joined["The ring in the ice"] = ring["id"]
        plan["A crate in the vault"] = ("same", "The ring in the ice", "same")
        resumed = link.Asker(root, "fake", 1, None, complete=model())
        try:
            link.run_candidates(root, None, resumed, size=2)
        except SystemExit as e:
            out.append(f"expect: a resumed run must offer the ring the killed run created: {e}")
        told = [t for x in prompts for t in re.findall(r'<telling number="\d+">\ntitle: (.*)', x)]
        if resumed.calls != 2 or "The ring in the ice" in told:
            out.append(f"expect: a resumed run must ask only the unlinked candidates, in two groups (calls {resumed.calls})")
        after = {c["title"]: c.get("link") for c in load_json(f)["candidates"]}
        if not all(after.values()):
            out.append("expect: a resumed run must link every candidate")
        elif after["A crate in the vault"]["story"] != ring["id"]:
            out.append(f"expect: a resumed candidate same as the ring must join {ring['id']}, got {after['A crate in the vault']}")
        else:
            for t, ln in after.items():
                if ln["decision"] in ("same", "variant") and ln["story"] not in ln["against"]:
                    out.append(f"expect: resumed {t!r} is {ln['decision']} {ln['story']}, which must be in its against {ln['against']}")
        try:
            link.main(["--existing", "--batch", "5", "--root", str(tmp)])
            out.append("expect: link --existing --batch must fail loud")
        except SystemExit:
            pass
    finally:
        drop_temp(tmp)
    return out


def clips_expectations(root: Root, exp: dict) -> list[str]:
    """The clips ledger's verdicts and the tellings it marks, as expect.json gives them; then a hand-marked
    `not-a-clip` restores the replayed telling's teller, and putting the ledger back marks it again."""
    out: list[str] = []
    ledger_file = root.data / "clips.json"
    ledger = load_json(ledger_file)
    got = {g["id"]: {"verdict": g["verdict"], "speaker": g["speaker"], "also_heard": g["also_heard"], "origin": g["origin"],
                     "episodes": [o["episode"] for o in g["occurrences"]]} for g in ledger["groups"]}
    if got != exp.get("clips", {}):
        out.append(f"expect: data/clips.json holds {got}, expected {exp.get('clips', {})}")
    stories = root.load_dir(root.stories)
    marked = [{"story": sid, "episode": t["episode"], "teller": t["teller"], "teller_was": t.get("teller_was"),
               "replay_of": t.get("replay_of")} for sid, s in sorted(stories.items()) for t in s["tellings"]
              if "replay_of" in t or "teller_was" in t]
    if marked != exp.get("replays", []):
        out.append(f"expect: the tellings the clips stage marked are {marked}, expected {exp.get('replays', [])}")
    if not marked:
        return out
    sid = marked[0]["story"]
    story_file = root.stories / f"{sid}.json"
    kept_ledger, kept_story = ledger_file.read_text(encoding="utf-8"), story_file.read_text(encoding="utf-8")
    try:
        hand = load_json(ledger_file)
        for g in hand["groups"]:
            g.update({"verdict": "not-a-clip", "speaker": None, "speaker_name": None, "also_heard": [], "origin": None, "by": "hand"})
        save_json(ledger_file, hand)
        clips.apply(root, write=True)
        t = next(t for t in load_json(story_file)["tellings"] if t["episode"] == marked[0]["episode"])
        if t["teller"] != marked[0]["teller_was"] or "replay_of" in t or "teller_was" in t:
            out.append(f"expect: a hand not-a-clip must restore {sid}'s telling to {marked[0]['teller_was']} unmarked, got {t}")
        ledger_file.write_text(kept_ledger, encoding="utf-8")
        clips.apply(root, write=True)
        if story_file.read_text(encoding="utf-8") != kept_story:
            out.append(f"expect: applying the ledger again must mark {sid} exactly as before")
    finally:
        ledger_file.write_text(kept_ledger, encoding="utf-8")
        story_file.write_text(kept_story, encoding="utf-8")
    return out


def clips_refusal_problems(root: Root) -> list[str]:
    """`clips.Asker` with a fake model: a refused answer is asked once more with a note, a second refusal stops."""
    prompts: list[str] = []
    good = {"group": 1, "reason": "r", "verdict": "clip", "speaker": "fay-fixture", "also_heard": [], "origin": "#1"}

    def model(always: bool):
        def complete(prompt, schema, *, model, timeout):
            prompts.append(prompt)
            if always or "previous answer was refused" not in prompt:
                return {"groups": [{**good, "origin": "#9"}]}
            return {"groups": [good]}
        return complete

    out: list[str] = []
    got = clips.Asker(root, "fake", 1, None, complete=model(False)).ask("<group number=\"1\">", ["g"], [2])
    if len(prompts) != 2 or "previous answer was refused" not in prompts[1] or got[0]["origin"] != "#1":
        out.append(f"expect: a refused clips answer must be asked once more with a note (prompts {len(prompts)}, got {got})")
    prompts.clear()
    try:
        clips.Asker(root, "fake", 1, None, complete=model(True)).ask("<group number=\"1\">", ["g"], [2])
        out.append("expect: a clips answer refused twice must stop the run")
    except SystemExit:
        pass
    return out


def replay_weight_problems() -> list[str]:
    """`score.attest`: a replay labelled first-hand never lifts a speaker whose own telling is second-hand,
    and a speaker heard only in replays keeps the replay's kind."""
    from . import score
    own = {"episode": "A", "from_s": 1, "teller": "fay-fixture", "quote": "q", "kind": "secondhand", "cites": [], "documents": []}
    replay = {**own, "episode": "B", "kind": "firsthand", "teller_was": "hal-fixture", "replay_of": {"episode": "A", "from_s": 1}}
    out = []
    p = score.attest({"id": "r", "tellings": [own, replay]})["profile"]
    if (p["independent_tellers"], p["secondhand"], p["firsthand"]) != (1, 1, 0):
        out.append(f"expect: a first-hand replay beside a second-hand own telling must count one second-hand teller, got {p}")
    p = score.attest({"id": "r", "tellings": [replay]})["profile"]
    if (p["independent_tellers"], p["firsthand"]) != (1, 1):
        out.append(f"expect: a speaker heard only in a replay must count by the replay's kind, got {p}")
    return out


def document_telling_cites_problems() -> list[str]:
    """`document_cites_problems`: a document telling that cites someone is reported, one with no cites passes."""
    tell = {"document": "d", "page": "I", "teller": "ivo-fixture", "quote": "q", "kind": "firsthand", "cites": ["bo"], "documents": []}
    out = []
    if not document_cites_problems("t", tell):
        out.append("expect: a document telling with cites ['bo'] must be reported")
    if document_cites_problems("t", {**tell, "cites": []}) or document_cites_problems("t", {k: v for k, v in tell.items() if k != "cites"}):
        out.append("expect: a document telling with empty or absent cites must pass")
    return out


def cite_edges_problems() -> list[str]:
    """`score.cite_edges`, which the score's graph and the page's "repeats" both read: a host citing a source's
    author (who tells the story only in a document telling) and a witness who tells it in an episode has the
    witness as its one edge and stays a repetition of the witness alone."""
    from . import score
    ep = {"episode": "E", "from_s": 1, "quote": "q", "documents": []}
    story = {"id": "e", "tellings": [
        {**ep, "teller": "bo", "kind": "host", "cites": ["ivo", "cy"]},
        {**ep, "teller": "cy", "kind": "firsthand", "cites": []},
        {"document": "d", "page": "I", "teller": "ivo", "quote": "q", "kind": "firsthand", "cites": [], "documents": []}]}
    out = []
    if score.cite_edges(story) != [["cy"], [], []]:
        out.append(f"expect: cite_edges gives {score.cite_edges(story)}, expected [['cy'], [], []]")
    if score.independent(story) != (["cy", "ivo"], ["bo"]):
        out.append(f"expect: independent gives {score.independent(story)}, expected (['cy', 'ivo'], ['bo'])")
    return out


def within_edits(a: str, b: str, k: int) -> bool:
    """Levenshtein distance of a and b is at most k (stops early once every path exceeds k)."""
    if abs(len(a) - len(b)) > k:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > k:
            return False
        prev = cur
    return prev[-1] <= k


def near_duplicate_people(ids) -> list[tuple[str, str]]:
    """Pairs of person ids of 8 letters or more (hyphens dropped) within two edits of each other."""
    keys = sorted((pid.replace("-", ""), pid) for pid in ids)
    by_len: dict[int, list[tuple[str, str]]] = {}
    for k, pid in keys:
        by_len.setdefault(len(k), []).append((k, pid))
    out = []
    for k, pid in keys:
        if len(k) < 8:
            continue
        for n in range(len(k), len(k) + 3):
            for k2, pid2 in by_len.get(n, []):
                if (n, k2) > (len(k), k) and within_edits(k, k2, 2):
                    out.append((pid, pid2))
    return out


def warned_pairs(ids, doc: dict) -> list[tuple[str, str]]:
    """The near-duplicate pairs still to warn about: those data/person-folds.json (`doc`, as
    `people.load_fold_file` gives it) neither folds into one canonical nor lists as distinct."""
    to = people_stage.fold_map(doc["groups"])
    judged = people_stage.distinct_pairs(doc)
    return [(x, y) for x, y in near_duplicate_people(ids)
            if to.get(x, x) != to.get(y, y) and frozenset((x, y)) not in judged]


def gap_claims(r: Root) -> list[tuple[str, str]]:
    """The told-once stories whose plain telling, not written by hand, matches explain.GAP_CLAIM, with the words."""
    tiers, out = load_json(r.data / "scores.json")["stories"], []
    for f in sorted(r.stories.glob("*.json")):
        s = load_json(f)
        m = explain.GAP_CLAIM.search(s.get("plain") or "")
        if m and s.get("plain_by") != "hand" and tiers[s["id"]]["tier"] == "told-once":
            out.append((s["id"], m.group(0)))
    return out


def near_duplicate_problems() -> list[str]:
    """The near-duplicate warning pairs two spellings of one name and leaves short or distinct ids alone."""
    ids = ["greg", "greg-malatzi", "greg-malazzi", "james-fox", "james-woods", "bob-jameson", "robert-jameson", "donald-trump"]
    got = near_duplicate_people(ids)
    want = [("greg-malatzi", "greg-malazzi")]
    out = [] if got == want else [f"expect: near-duplicate people {want}, got {got}"]
    ids += ["scott-kelly", "scott-pelley", "shane-ryan", "shawn-ryan"]
    doc = {"groups": [{"canonical": "greg-malatzi", "name": "Greg Malatzi", "members": ["greg-malazzi"], "reason": "r"}],
           "distinct": [{"pair": ["scott-pelley", "scott-kelly"], "reason": "r"}]}
    got = warned_pairs(ids, doc)
    want = [("shane-ryan", "shawn-ryan")]
    if got != want:
        out.append(f"expect: the warned pairs leave out a folded and a distinct pair (in either order), {want}, got {got}")
    return out


def fold_discussion_problems() -> list[str]:
    """`link.fold` appends the folded story's discussion to the survivor's, in order, and drops none."""
    from . import link
    d1 = {"kind": "debunk", "by": "Ida Fixture", "source": "https://example.org/a", "text": "Ida Fixture says it was a lamp."}
    d2 = {"kind": "rebunk", "by": "Jo Fixture", "source": "https://example.org/b", "text": "Jo Fixture says the lamp was off."}
    d3 = {"kind": "note", "by": "Kit Fixture", "source": "https://example.org/c", "text": "Kit Fixture says the date is wrong."}
    base = {"title": "t", "years": None, "place_text": None, "kind": "sighting", "related": [], "tellings": []}
    stories = {"a": {**base, "id": "a", "discussion": [d1]}, "b": {**base, "id": "b", "discussion": [d2, d3]},
               "c": {**base, "id": "c"}, "d": {**base, "id": "d", "discussion": [d1]}}
    link.fold(stories, "b", "a", "r", "")
    link.fold(stories, "d", "c", "r", "")
    out = []
    if stories["a"].get("discussion") != [d1, d2, d3]:
        out.append(f"expect: fold left the survivor's discussion as {stories['a'].get('discussion')}, expected three entries in order")
    if stories["c"].get("discussion") != [d1]:
        out.append(f"expect: fold into a story without discussion left {stories['c'].get('discussion')}, expected the folded one's entry")
    return out


SOURCE_MANIFEST = Path("sources") / "manifest.json"


class SourceFetch:
    """The fixture's text downloader: a URL ending in /served/<name> is sources/served/<name> of the root;
    any other URL fails as a 404 would. Counts the calls and keeps the URLs asked for."""

    def __init__(self, root: Root):
        self.root, self.calls, self.urls = root, 0, []

    def __call__(self, url: str) -> str:
        self.calls += 1
        self.urls.append(url)
        name = url.rsplit("/served/", 1)[-1] if "/served/" in url else None
        f = self.root.path / "sources" / "served" / name if name else None
        if f is None or not f.is_file():
            raise SystemExit(f"fetch failed: {url}: HTTP 404 Not Found")
        return f.read_text(encoding="utf-8")


def fetch_hosts_problems(root: Root, pending: list[str]) -> list[str]:
    """The hosts a fetching run reaches, read from the entries it would fetch (`sources.hosts`, `images.hosts`, and
    each stage's `--hosts`, which prints the list as JSON): `pending` is `sources.hosts` of the fixture's manifest
    before the chain's sources run, its served text not yet held, so example.org; after the run it is empty. The
    images list leaves out a picture the owner holds and adds the hosts `images.REDIRECT_HOSTS` gives a Commons URL."""
    import contextlib
    import io
    out: list[str] = []
    manifest = load_json(root.path / SOURCE_MANIFEST)
    if pending != ["example.org"]:
        out.append(f"expect: sources.hosts before the sources run gave {pending}, expected ['example.org']")
    if (now := sources.hosts(root, manifest)) != []:
        out.append(f"expect: sources.hosts after the sources run gave {now}, expected [] (the text is held)")
    owner = "the-vault-beneath-mount-fictus-1971"
    sc = load_json(root.data / "images" / owner / "1.json")
    held = {**{k: sc[k] for k in images.MANIFEST_KEYS if k in sc}, "owner": owner}
    new = {**held, "image_url": "https://example.org/fixture/hosts.jpg"}
    commons = {**held, "image_url": "https://commons.wikimedia.org/wiki/Special:FilePath/Fixture.jpg?width=1280"}
    redirected = sorted({"commons.wikimedia.org", *images.REDIRECT_HOSTS["commons.wikimedia.org"]})
    for entries, want in (([held, new], ["example.org"]), ([held], []), ([held, commons], redirected)):
        if (got := images.hosts(root, entries)) != want:
            out.append(f"expect: images.hosts of {[e['image_url'] for e in entries]} gave {got}, expected {want}")
    tmp = make_temp("nhi-fetch-")
    try:
        f = tmp / "images.json"
        f.write_text(json.dumps([held, commons]), encoding="utf-8")
        before = images.load_sidecars(root)
        for stage, args, want in ((images, [str(f)], redirected), (sources, [str(root.path / SOURCE_MANIFEST)], [])):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                code = stage.main(args + ["--root", str(root.path), "--hosts"])
            if code != 0 or printed.getvalue() != json.dumps(want) + "\n":
                out.append(f"expect: {stage.__name__} --hosts exited {code} printing {printed.getvalue()!r}, expected {json.dumps(want)!r}")
        if images.load_sidecars(root) != before:
            out.append("expect: images --hosts wrote a sidecar")
    finally:
        drop_temp(tmp)
    return out


def fetch_refusal_problems(root: Root) -> list[str]:
    """The real downloaders against a local server, and an allowlist proxy's refusal of an https host stood in by a
    mock: a download sends no `Connection: close` (the proxy cuts the end off a body when the server then closes);
    the proxy's 403 behind a redirect raises `images.HostRefused` naming the redirect's host; a refused host stops
    `images.ingest` and `sources.run` under keep_going, never a listed failure, with nothing written."""
    import http.server
    import threading
    import urllib.error
    out: list[str] = []
    jpeg = (root.site / "images" / "the-vault-beneath-mount-fictus-1971" / "1.jpg").read_bytes()
    seen: list[str | None] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except ConnectionResetError:  # the downloader drops a kept-alive connection once it has its body
                pass

        def do_GET(self):
            seen.append(self.headers.get("Connection"))
            if self.path == "/hop":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{port}/refused")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            refused = self.path == "/refused"
            body = b"Connection blocked by network allowlist\n" if refused else jpeg
            self.send_response(403 if refused else 200)
            if refused:
                self.send_header(*images.PROXY_REFUSAL_HEADER)
            self.send_header("Content-Type", "text/plain" if refused else "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        got = images.download(f"http://127.0.0.1:{port}/fixture.jpg")
        if got != jpeg or seen != [None]:
            out.append(f"expect: images.download read {len(got)} of {len(jpeg)} bytes sending Connection {seen}, expected all with none")
        try:
            images.download(f"http://127.0.0.1:{port}/hop")
            out.append("expect: images.download read a body the proxy refused")
        except SystemExit as x:
            if not isinstance(x, images.HostRefused) or "localhost" not in str(x) or "redirect" not in str(x):
                out.append(f"expect: a refusal behind a redirect raised {type(x).__name__}: {x}, expected HostRefused naming localhost and the redirect")
    finally:
        srv.shutdown()
        srv.server_close()
    refusal = urllib.error.URLError(OSError(f"{images.PROXY_REFUSAL_TUNNEL} host not on the allowlist"))
    vault = "the-vault-beneath-mount-fictus-1971"
    sc = load_json(root.data / "images" / vault / "1.json")
    entry = {**{k: sc[k] for k in images.MANIFEST_KEYS if k in sc}, "owner": vault, "image_url": "https://refused.example.org/x.jpg"}
    m0 = load_json(root.path / SOURCE_MANIFEST)[0]
    pamphlet = {**m0, "images": [], "text": {"url": "https://refused.example.org/pamphlet.txt", "passages": []},
                "document": {**m0["document"], "title": "The Refused Pamphlet", "url": "https://refused.example.org/pamphlet",
                             "text_url": "https://refused.example.org/pamphlet.txt"}}
    for what, go in (("images.ingest", lambda: images.ingest(root, [entry], echo=lambda *_: None, keep_going=True)),
                     ("sources.run", lambda: sources.run(root, [pamphlet], echo=lambda *_: None, keep_going=True))):
        before = snapshot(root.path)
        with mock.patch.object(images, "DOWNLOAD_PAUSE_S", 0), \
                mock.patch.object(images.urllib.request.OpenerDirector, "open", side_effect=refusal):
            try:
                res = go()
                out.append(f"expect: {what} with keep_going went on after a refused host: {res}")
            except SystemExit as x:
                if not isinstance(x, images.HostRefused) or "refused.example.org" not in str(x):
                    out.append(f"expect: {what} raised {type(x).__name__}: {x}, expected HostRefused naming refused.example.org")
        if snapshot(root.path) != before:
            out.append(f"expect: {what} wrote files before a refused host stopped it")
    return out


def image_resize_problems(root: Root) -> list[str]:
    """`images.convert` re-encodes in memory with ImageIO, so it runs where the temporary folder may not be
    writable (no temporary file): the fixture's JPEG scaled to 20 px, the same JPEG marked EXIF-turned stored upright both when
    scaled and when within the size, a PNG with transparency kept a PNG and scaled, a GIF stored as a JPEG of its
    own size, never enlarged."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rgba = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 40, 30, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + bytes((200, 40, 40, 128)) * 40 for _ in range(30))))
            + chunk(b"IEND", b""))
    gif = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
    jpeg = (root.site / "images" / "the-vault-beneath-mount-fictus-1971" / "1.jpg").read_bytes()
    # the same JPEG marked EXIF orientation 6 (shown turned a quarter clockwise): stored upright, so portrait
    tiff = b"MM\x00*\x00\x00\x00\x08" + struct.pack(">HHHIHH", 1, 0x0112, 3, 1, 6, 0) + b"\x00\x00\x00\x00"
    turned = jpeg[:2] + b"\xff\xe1" + struct.pack(">H", 2 + 6 + len(tiff)) + b"Exif\x00\x00" + tiff + jpeg[2:]
    out: list[str] = []
    tmp = make_temp("nhi-fetch-")
    try:
        for what, data, max_px, suffix, want in (
                ("a JPEG above 20 px", jpeg, 20, ".jpg", lambda d: max(d) == 20),
                ("a JPEG marked turned a quarter", turned, 20, ".jpg", lambda d: d[1] == 20 and d[0] < 20),
                ("a JPEG marked turned a quarter within the size", turned, 4000, ".jpg", lambda d: d == (32, 48)),
                ("a PNG with transparency", rgba, 20, ".png", lambda d: d == (20, 15)),
                ("a GIF", gif, 20, ".jpg", lambda d: d == (1, 1))):
            try:
                made = images.convert(data, tmp / what.replace(" ", "-"), max_px)
            except SystemExit as x:
                out.append(f"expect: images.convert refused {what}: {x}")
                continue
            body = made.read_bytes()
            dims = images.dimensions(body)
            if made.suffix != suffix or dims is None or not want(dims) or (suffix == ".png") != images.png_has_alpha(body):
                out.append(f"expect: images.convert stored {what} as {made.name} of {dims}, expected a {suffix} at most {max_px} px, upright, never enlarged")
    finally:
        drop_temp(tmp)
    return out


def run_sources(root: Root, fetch) -> dict:
    return sources.run(root, load_json(root.path / SOURCE_MANIFEST), manifest=root.path / SOURCE_MANIFEST, fetch=fetch,
                       echo=lambda *_: None)


def source_expectations(root: Root, exp: dict) -> list[str]:
    """expect.json `sources`: the documents the stage made or filled, the text files, the tellings it added, the
    images manifest it wrote (which pipeline.images must accept), and what explain sends the model."""
    from . import explain
    want = exp.get("sources")
    if not want:
        return ["expect: expect.json has no sources section"]
    out: list[str] = []
    documents = root.load_dir(root.documents)
    for did, fields in want["documents"].items():
        d = documents.get(did)
        if d is None:
            out.append(f"expect: sources made no document {did}")
            continue
        for k, v in fields.items():
            if d.get(k) != v:
                out.append(f"expect: document {did} has {k} {d.get(k)!r}, expected {v!r}")
    texts = sorted(p.stem for p in sources.text_dir(root).glob("*.txt"))
    if texts != sorted(want["texts"]):
        out.append(f"expect: sources/documents holds {texts}, expected {sorted(want['texts'])}")
    stories = root.load_dir(root.stories)
    for sid, tellings in want["tellings"].items():
        got = [{k: t.get(k) for k in ("document", "page", "teller", "kind")} for t in stories[sid]["tellings"] if t.get("document")]
        if got != tellings:
            out.append(f"expect: story {sid} has the document tellings {got}, expected {tellings}")
        notes = [d for d in stories[sid].get("discussion", []) if d.get("kind") == "source"]
        if len(notes) != want["source_notes"].get(sid, 0):
            out.append(f"expect: story {sid} has {len(notes)} source notes, expected {want['source_notes'].get(sid, 0)}")
        text = explain.story_text(stories[sid], stories, root.load_dir(root.people), root.load_dir(root.episodes), documents, {})
        for line in want["explain_lines"].get(sid, []):
            if line not in text:
                out.append(f"expect: explain's text for {sid} lacks {line!r}")
    built = {s["id"]: s for s in load_json(root.site / "data.json")["stories"]}
    for sid, docs in want["site_documents"].items():
        got = {d["id"]: d.get("provenance") for d in built[sid]["documents"]}
        for did, provenance in docs.items():
            if did not in got:
                out.append(f"expect: site/data.json's documents of {sid} are {sorted(got)}, without {did}")
            elif got[did] != provenance:
                out.append(f"expect: site/data.json gives {did} in {sid} the provenance {got[did]!r}, expected {provenance!r}")
    ims = sources.images_manifest_path(root.path / SOURCE_MANIFEST)
    entries = load_json(ims) if ims.exists() else []
    if len(entries) != want["images"]:
        out.append(f"expect: {rel(ims, root.path)} holds {len(entries)} images, expected {want['images']}")
    stories_now, people = root.load_dir(root.stories), root.load_dir(root.people)
    out += [f"expect: pipeline.images refuses the sources' images manifest: {p}" for p in
            images.manifest_problems(entries, stories_now, root.story_aliases(stories_now), people, images.load_profiles(root))]
    return out


def source_ingest_problems(root: Root) -> list[str]:
    """The stage's other paths, on a copy of the finished fixture root: passages of a book in copyright under
    their locators (appended by a second entry), a slug taken by another document, a wrong locator, a quote
    that is not verbatim, a failed fetch of a public-domain text (stopping the run, or listed under keep_going),
    a full text for a document of unknown status and for one in copyright, an issuer standing in as teller (its
    tellings `official` whatever the entry's kind) on a document whose stub title the manifest's replaces, and
    the check's refusals of a missing text file, a wrong page, a stray text file and a full text kept for a
    document that is not public domain."""
    tmp = make_temp("nhi-sources-")
    try:
        return _source_ingest_problems(root, tmp)
    finally:
        drop_temp(tmp)


def _source_ingest_problems(root: Root, tmp: Path) -> list[str]:
    shutil.copytree(root.path, tmp, dirs_exist_ok=True)
    r = Root(tmp)
    out: list[str] = []
    sid = "the-harbour-light-was-a-weather-balloon-1958"
    book = {"id": None, "title": "Balloons Over Nowhere", "author": "Lu Fixture", "issuer": None, "date": "2001",
            "url": "https://example.org/balloons", "text_url": None, "status": "in-copyright"}

    def entry(passages, quotes, **kw):
        return {"story": sid, "document": {**book, **kw.pop("document", {})}, "text": {"url": kw.pop("url", None), "passages": passages},
                "quotes": quotes, "teller": None, "kind": "researcher", "differs": None, "images": [], **kw}

    p2 = {"locator": "chapter 2", "text": "The fishermen of Nowhere launched weather balloons from the mole every summer evening."}
    p5 = {"locator": "chapter 5", "text": "A balloon caught in the harbour wind could hang over the water for an hour."}
    q2 = {"quote": "launched weather balloons from the mole every summer evening", "locator": "chapter 2"}
    q5 = {"quote": "could hang over the water for an hour", "locator": "chapter 5"}
    fetch = SourceFetch(r)
    quiet = lambda *_: None
    sources.run(r, [entry([p2], [q2])], fetch=fetch, echo=quiet)
    sources.run(r, [entry([p5], [q5])], fetch=fetch, echo=quiet)
    did = "balloons-over-nowhere"
    text = (sources.text_path(r, did)).read_text(encoding="utf-8") if sources.text_path(r, did).exists() else ""
    if text != f"[chapter 2]\n{p2['text']}\n\n[chapter 5]\n{p5['text']}\n":
        out.append(f"expect: the passages file of {did} is {text!r}")
    told = [(t.get("page"), t.get("teller")) for t in load_json(r.stories / f"{sid}.json")["tellings"] if t.get("document") == did]
    if told != [("chapter 2", "lu-fixture"), ("chapter 5", "lu-fixture")]:
        out.append(f"expect: the book's tellings are {told}, expected chapter 2 and chapter 5 by lu-fixture")
    if fetch.calls:
        out.append(f"expect: a passages entry fetched {fetch.calls} time(s)")
    other = entry([p2], [q2], document={"url": "https://example.org/balloons-again", "date": "2010"})
    sources.run(r, [other], fetch=fetch, echo=quiet)
    if not (r.documents / f"{did}-2010.json").exists():
        out.append(f"expect: a second document titled like {did} with another url and year did not become {did}-2010")
    out += [f"expect: after the passages entries, {p}" for p in problems(r)]
    refused = [
        ("a wrong locator", entry([p2], [{**q2, "locator": "chapter 3"}])),
        ("a quote that is not verbatim", entry([p2], [{**q2, "quote": "launched balloons from the mole"}])),
        ("a failed fetch", entry([], [q2], url="https://example.org/nowhere.txt",
                                 document={"id": "fetched-nowhere", "status": "public-domain", "text_url": "https://example.org/nowhere.txt"})),
        ("a full text for a document of unknown status", entry([], [q2], url="https://example.org/served/lanterns-of-nowhere.txt",
                                                               document={"id": "unknown-full", "status": "unknown",
                                                                         "text_url": "https://example.org/served/lanterns-of-nowhere.txt"})),
    ]
    for what, e in refused:
        before = snapshot(r.path)
        try:
            sources.run(r, [e], fetch=fetch, echo=quiet)
            out.append(f"expect: sources accepted {what}")
        except SystemExit as x:
            if what.startswith("a full text") and "public-domain" not in str(x):
                out.append(f"expect: {what} was refused for another reason: {x}")
        if snapshot(r.path) != before:
            out.append(f"expect: sources wrote files for an entry refused for {what}")
    note = "Balloons Over Nowhere says the light was a balloon."
    note_only = [
        ("a note-only entry with a teller", entry([p2], [q2], note_only=True, kind=None, teller="Lu Fixture", differs=note), "note-only"),
        ("a note-only entry with a kind", entry([p2], [q2], note_only=True, differs=note), "note-only"),
        ("a note-only entry with no source note", entry([p2], [q2], note_only=True, kind=None), "note-only"),
        ("a note-only entry on a document with no provenance, after a valid entry",
         [entry([p5], [q5], document={"id": "valid-first", "title": "Valid First", "url": "https://example.org/valid-first"}),
          entry([p2], [q2], note_only=True, kind=None, differs=note, document={"id": "unproven-letters", "title": "Unproven Letters"})],
         "provenance"),
    ]
    for what, e, needle in note_only:
        before = snapshot(r.path)
        try:
            sources.run(r, e if isinstance(e, list) else [e], fetch=fetch, echo=quiet)
            out.append(f"expect: sources accepted {what}")
        except SystemExit as x:
            if needle not in str(x):
                out.append(f"expect: {what} was refused without naming {needle!r}: {x}")
        if snapshot(r.path) != before:
            out.append(f"expect: sources wrote files for an entry refused for {what}")
    before = snapshot(r.path)
    try:
        sources.run(r, [entry([p2], [q2], images=[{**PICTURE_IMAGE, "owner": sid, "date": "16th century"}])], fetch=fetch, echo=quiet)
        out.append("expect: sources accepted a picture dated '16th century'")
    except SystemExit as x:
        if PICTURE_DATE_RULE not in str(x):
            out.append(f"expect: sources refused a picture dated '16th century' without the rule {PICTURE_DATE_RULE!r}: {x}")
    if snapshot(r.path) != before:
        out.append("expect: sources wrote files for an entry refused for a picture dated '16th century'")
    res = sources.run(r, [refused[2][1], entry([p2], [q2])], fetch=fetch, keep_going=True, echo=quiet)
    if len(res["failures"]) != 1 or "404" not in res["failures"][0]:
        out.append(f"expect: keep_going listed {res['failures']}, expected the one failed fetch")
    try:
        sources.run(r, [entry([], [q2], url="https://example.org/served/lanterns-of-nowhere.txt")], fetch=fetch, echo=quiet)
        out.append("expect: sources accepted a fetched full text for a document in copyright")
    except SystemExit as x:
        if "refused" not in str(x):
            out.append(f"expect: a full text for a document in copyright was refused only at ingest: {x}")
    stub = {"id": "harbour-board-balloon-notice", "title": "harbour board balloon notice", "issuer": None, "date": None,
            "url": None, "kind": None, "attests": []}
    save_json(r.documents / f"{stub['id']}.json", stub)
    notice = {"id": stub["id"], "title": "Notice to Mariners No. 7", "author": None, "issuer": "Harbour Board of Nowhere",
              "date": "1958", "url": "https://example.org/notice-7", "text_url": None, "status": "unknown"}
    pn = {"locator": "p. 1", "text": "Weather balloons are released from the mole at dusk and may show a light."}
    said: list[str] = []
    sources.run(r, [entry([pn], [{"quote": "may show a light", "locator": "p. 1"}], document=notice)], fetch=fetch, echo=said.append)
    told = [t for t in load_json(r.stories / f"{sid}.json")["tellings"] if t.get("document") == stub["id"]]
    if [(t["teller"], t["kind"]) for t in told] != [("harbour-board-of-nowhere", "official")]:
        out.append(f"expect: an issuer standing in as teller of a `researcher` entry told {[(t['teller'], t['kind']) for t in told]}, "
                   "expected harbour-board-of-nowhere as official")
    if load_json(r.people / "harbour-board-of-nowhere.json").get("roles") != ["official"]:
        out.append("expect: the issuer standing in as teller is not a person of role official")
    if load_json(r.documents / f"{stub['id']}.json")["title"] != notice["title"]:
        out.append("expect: a document's stub title was not replaced by the manifest's title")
    if not any(line.startswith("title ") and notice["title"] in line for line in said):
        out.append(f"expect: the title replacement was not reported; the stage said {said}")
    f = sources.text_path(r, did)
    kept = f.read_text(encoding="utf-8")
    f.unlink()
    if not any("has no text file" in p for p in problems(r)):
        out.append("expect: check passed a document telling without a text file")
    f.write_text(kept.replace("[chapter 5]", "[chapter 6]"), encoding="utf-8")
    if not any("not [chapter 5]" in p for p in problems(r)):
        out.append("expect: check passed an in-copyright quote under another locator than its page")
    f.write_text(kept, encoding="utf-8")
    (sources.text_dir(r) / "stray.txt").write_text("words\n", encoding="utf-8")
    if not any("stray.txt" in p for p in problems(r)):
        out.append("expect: check passed a text file no document has")
    (sources.text_dir(r) / "stray.txt").unlink()
    lanterns = load_json(r.documents / "the-lanterns-of-nowhere.json")
    save_json(r.documents / "the-lanterns-of-nowhere.json", {**lanterns, "status": "unknown"})
    if not any("text before the first [locator]" in p for p in problems(r)):
        out.append("expect: check passed a full text kept for a document that is not public domain")
    save_json(r.documents / "the-lanterns-of-nowhere.json", lanterns)
    letters = load_json(r.documents / "the-nowhere-letters.json")
    save_json(r.documents / "the-nowhere-letters.json", {k: v for k, v in letters.items() if k != "provenance"})
    if not any("the-nowhere-letters" in p and "provenance" in p for p in problems(r)):
        out.append("expect: check passed a document a story quotes only in a source note, with no provenance")
    save_json(r.documents / "the-nowhere-letters.json", {**letters, "provenance": " "})
    if not any("the-nowhere-letters" in p and "provenance" in p for p in problems(r)):
        out.append("expect: check passed a document whose provenance is blank")
    save_json(r.documents / "the-nowhere-letters.json", letters)
    twin = r.documents / "the-nowhere-letters-twin.json"
    save_json(twin, {**letters, "id": twin.stem, "provenance": "A typed copy the Gazette says it never received."})
    if not any("different provenances" in p for p in problems(r)):
        out.append("expect: check passed two documents of one url with different provenances, which build refuses")
    twin.unlink()
    return out


def person_fold_refusal_problems() -> list[str]:
    """`people.run` on a tiny root of its own: each refusal is named before anything is written, and a fold into
    a new canonical creates it, merges the fields (a member's own earlier aliases kept, and a member an earlier
    fold put into another member accepted), moves a headshot to the canonical's next free number and drops one
    whose image_url the canonical holds."""
    tmp = make_temp("nhi-fold-")
    out: list[str] = []
    try:
        root = Root(tmp)
        png = (FIXTURES / "site" / "images" / "bo-fixture" / "1.png").read_bytes()
        sc = load_json(FIXTURES / "data" / "images" / "bo-fixture" / "1.json")

        def person(pid, name, **kw):
            save_json(root.people / f"{pid}.json", {"id": pid, "name": name, "roles": [], "affiliation": None, "links": [], "note": "", **kw})

        def headshot(owner, n, url):
            save_json(root.data / "images" / owner / f"{n}.json", {**sc, "file": f"images/{owner}/{n}.png", "image_url": url})
            (root.site / "images" / owner).mkdir(parents=True, exist_ok=True)
            (root.site / "images" / owner / f"{n}.png").write_bytes(png)

        person("ivo-fixtur", "Ivo Fixtur", roles=["witness"], links=["https://example.org/a"])
        person("ivo-fixtor", "Ivo Fixtor", roles=["host", "witness"], affiliation="Fixture Hour", links=["https://example.org/b"],
               aliases=["x-fixture"])  # an earlier fold, kept on the canonical; x-fixture is also a member below
        person("jo-fixture", "Jo Fixture")
        headshot("ivo-fixtur", 1, "https://example.org/ivo-1.png")
        headshot("ivo-fixtor", 1, "https://example.org/ivo-1.png")
        headshot("ivo-fixtor", 2, "https://example.org/ivo-2.png")
        tell = {"episode": "E", "from_s": 1, "teller": "ivo-fixtur", "quote": "q", "kind": "firsthand", "cites": ["ivo-fixtor", "jo-fixture"]}
        save_json(root.stories / "s.json", {"id": "s", "title": "t", "tellings": [tell], "related": []})
        save_json(root.data / "person-aliases.json", {"Ivo Fixxtur": "ivo-fixtur"})
        good = {"canonical": "ivo-fixture", "name": "Ivo Fixture", "members": ["ivo-fixtur", "ivo-fixtor", "x-fixture"], "reason": "r"}

        def missing_headshot():
            headshot("jo-fixture", 1, "https://example.org/jo-1.png")
            (root.site / "images" / "jo-fixture" / "1.png").unlink()
        folds = root.data / "person-folds.json"

        def doc(groups, distinct=()):
            return {"groups": groups, "distinct": [{"pair": list(p), "reason": "r"} for p in distinct]}
        refusals = [
            ("a file that is a bare list of groups", [good], "must be an object with exactly groups, distinct"),
            ("a malformed group", doc([{**good, "why": "x"}]), "must be an object with exactly"),
            ("a member in two groups", doc([good, {**good, "canonical": "ivo-fix", "members": ["ivo-fixtor"]}]), "also a member of group 1"),
            ("a member that is another group's canonical", doc([good, {**good, "canonical": "jo-fixture", "members": ["ivo-fixture"]}]),
             "is the canonical of group 1"),
            ("a member named nowhere", doc([{**good, "members": ["ivo-fixtur", "nobody-fixture"]}]), "'nobody-fixture' has no person file and no reference"),
            ("a member headshot whose file is missing", doc([good, {**good, "canonical": "jo-fixtures", "members": ["jo-fixture"]}]),
             "data/images/jo-fixture/1.json: its file 'images/jo-fixture/1.png' is missing under site/", missing_headshot),
            ("a malformed distinct pair", {**doc([good]), "distinct": [{"pair": ["jo-fixture"], "reason": "r"}]},
             "distinct pair 1: pair must be two different person ids"),
            ("a distinct pair naming one id twice", doc([good], [("jo-fixture", "jo-fixture")]),
             "distinct pair 1: pair must be two different person ids, got ['jo-fixture', 'jo-fixture']"),
            ("a distinct pair listed twice in reverse order", doc([good], [("jo-fixture", "ivo-fixture"), ("ivo-fixture", "jo-fixture")]),
             "distinct pair 2 (ivo-fixture, jo-fixture): the pair is also distinct pair 1"),
            ("a distinct pair with a blank reason", {**doc([good]), "distinct": [{"pair": ["jo-fixture", "ivo-fixture"], "reason": " "}]},
             "distinct pair 1 (jo-fixture, ivo-fixture): reason must be a non-empty string"),
            ("a distinct id that a group folds", doc([good], [("ivo-fixtor", "jo-fixture")]),
             "distinct pair 1 (ivo-fixtor, jo-fixture): 'ivo-fixtor' is a member of group 1 (ivo-fixture)"),
            ("a distinct id that is no person", doc([good], [("jo-fixture", "nobody-fixture")]),
             "distinct pair 1 (jo-fixture, nobody-fixture): 'nobody-fixture' is no person"),
            ("a group whose reason says the ids differ", doc([{**good, "reason": "  Different: Ivo Fixtur is his cousin"}]),
             "group 1 (ivo-fixture): the reason begins with 'different'"),
            ("a group whose reason says the ids are not the same", doc([{**good, "reason": "NOT the same man"}]),
             "group 1 (ivo-fixture): the reason begins with 'not the same'"),
            ("a distinct pair whose reason says the ids are the same", {**doc([good]), "distinct": [{"pair": ["jo-fixture", "ivo-fixture"], "reason": " same person, another spelling"}]},
             "distinct pair 1 (jo-fixture, ivo-fixture): the reason begins with 'same'"),
        ]
        for label, groups, needle, *setup in refusals:
            save_json(folds, groups)
            for f in setup:
                f()
            before = {**snapshot(root.data), **snapshot(root.site)}
            try:
                people_stage.run(root)
                out.append(f"expect: people --fold accepted {label}")
            except SystemExit as e:
                if needle not in str(e):
                    out.append(f"expect: people --fold refused {label} without naming it ({needle!r}): {e}")
            if {**snapshot(root.data), **snapshot(root.site)} != before:
                out.append(f"expect: people --fold wrote something before refusing {label}")
            if setup:
                shutil.rmtree(root.data / "images" / "jo-fixture")
                shutil.rmtree(root.site / "images" / "jo-fixture")
        save_json(folds, doc([good], [("ivo-fixture", "jo-fixture")]))  # a distinct pair may name a canonical the fold creates
        people_stage.run(root)
        p = load_json(root.people / "ivo-fixture.json")
        want = {"id": "ivo-fixture", "name": "Ivo Fixture", "roles": ["witness", "host"], "affiliation": "Fixture Hour",
                "links": ["https://example.org/a", "https://example.org/b"], "note": "", "aliases": ["ivo-fixtur", "ivo-fixtor", "x-fixture"]}
        if p != want:
            out.append(f"expect: the new canonical is {p}, expected {want}")
        if any((root.people / f"{m}.json").exists() for m in good["members"]):
            out.append("expect: the member person files must be gone after the fold")
        t = load_json(root.stories / "s.json")["tellings"][0]
        if (t["teller"], t["cites"]) != ("ivo-fixture", ["jo-fixture"]):
            out.append(f"expect: the folded telling has teller {t['teller']!r} and cites {t['cites']}, expected ivo-fixture and [jo-fixture]")
        shots = sorted(rel(f, tmp) for f in tmp.rglob("*") if f.is_file() and "images" in f.parts)
        want_shots = ["data/images/ivo-fixture/1.json", "data/images/ivo-fixture/2.json", "site/images/ivo-fixture/1.png", "site/images/ivo-fixture/2.png"]
        if shots != want_shots:
            out.append(f"expect: the headshots after the fold are {shots}, expected {want_shots}")
        urls = [load_json(root.data / "images" / "ivo-fixture" / f"{n}.json")["image_url"] for n in (1, 2)]
        if urls != ["https://example.org/ivo-1.png", "https://example.org/ivo-2.png"]:
            out.append(f"expect: the moved headshots hold {urls}")
        al = person_aliases(tmp)
        for text in ("Ivo Fixxtur", "Ivo Fixtur", "ivo-fixtor"):
            if person_id(text, al) != "ivo-fixture":
                out.append(f"expect: {text!r} resolves to {person_id(text, al)!r} after the fold, expected ivo-fixture")
        before = {**snapshot(root.data), **snapshot(root.site)}
        people_stage.run(root)
        if {**snapshot(root.data), **snapshot(root.site)} != before:
            out.append("expect: a second people --fold on the tiny root changed something")
    finally:
        drop_temp(tmp)
    return out


def document_fold_expectations(root: Root, exp: dict) -> list[str]:
    """The fixture's document fold as expect.json's `documents_fold` gives it: the members gone, each canonical's
    fields, aliases and text locators, the document ids each named story's tellings hold, and no telling crediting
    one document twice."""
    want = exp.get("documents_fold", {})
    out: list[str] = []
    for did in want.get("absent", []):
        for f in (root.documents / f"{did}.json", sources.text_path(root, did)):
            if f.exists():
                out.append(f"expect: {rel(f, root.path)} exists; the document fold should have folded it")
    for did, e in sorted(want.get("documents", {}).items()):
        f = root.documents / f"{did}.json"
        d = load_json(f) if f.exists() else {}
        for k, v in e.items():
            if k == "locators":
                t = sources.text_path(root, did)
                got = [loc for loc, _ in sources.DocumentText.read(t, root.path, True).passages] if t.exists() else None
                if got != v:
                    out.append(f"expect: {rel(t, root.path)} holds the passages {got}, expected {v}")
            elif d.get(k) != v:
                out.append(f"expect: document {did} has {k} {d.get(k)!r}, expected {v!r}")
    stories = root.load_dir(root.stories)
    for sid, v in sorted(want.get("story_documents", {}).items()):
        ts = stories.get(sid, {}).get("tellings", [])
        got = sorted({x for t in ts for x in [t.get("document"), *t.get("documents", [])] if x})
        if got != v:
            out.append(f"expect: story {sid} names the documents {got}, expected {v}")
    for sid, s in sorted(stories.items()):
        for i, t in enumerate(s["tellings"]):
            if len(set(t.get("documents", []))) != len(t.get("documents", [])):
                out.append(f"expect: story {sid} telling {i + 1} credits a document twice: {t['documents']}")
    return out


def document_fold_refusal_problems() -> list[str]:
    """`documents.run` on a tiny root of its own: each refusal is named before anything is written; a fold merges
    the fields (a member's own earlier alias kept and accepted as a member), merges two passages texts and drops
    the passage they share, renames a lone member text to a new canonical, rewrites a manifest id and the tellings
    (a telling crediting two members credits the canonical once), and afterwards merge and sources resolve an
    alias, a title slug or a manifest id, to the canonical. A second run changes nothing."""
    from . import merge
    tmp = make_temp("nhi-docfold-")
    out: list[str] = []
    try:
        root = Root(tmp)
        texts = sources.text_dir(root)

        def doc(did, title, text=None, **kw):
            save_json(root.documents / f"{did}.json", {"id": did, "title": title, "issuer": None, "date": None, "url": None,
                                                       "kind": None, "attests": [], **kw})
            if text is not None:
                texts.mkdir(parents=True, exist_ok=True)
                (texts / f"{did}.txt").write_text(text, encoding="utf-8")

        doc("log-a", "Log A", "[1]\nThe boat left at nine.\n", attests=["a"])
        doc("log-b", "Log B", "[2]\nThe boat came back at ten.\n", issuer="Harbour", date="1958", url="https://example.org/b",
            kind="official", attests=["b"], aliases=["log-z"])  # an earlier fold, kept; log-z is also a member below
        doc("log-c", "Log C", "[1]\nThe boat left at nine.\n\n[3]\nNobody saw a lantern.\n", date="1958", attests=["b", "c"])
        doc("log-d", "Log D", date="1957")  # disagrees with log-b's date
        doc("lone-member", "Lone member", "[7]\nA lone passage.\n", issuer="Lone issuer")
        doc("pam", "Pam", "Full text of pam.\n", status="public-domain", text_url="https://example.org/pam.txt")
        doc("pam-q", "Pam Q", "[1]\nFull text of pam.\n")
        doc("pam-r", "Pam R", "Another full text.\n", status="public-domain", text_url="https://example.org/pam-r.txt")
        doc("pam-s", "Pam S", status="public-domain", text_url="https://example.org/pam-s.txt")
        doc("other", "Other")
        t1 = {"document": "log-b", "page": "2", "teller": "x", "quote": "The boat came back at ten.", "kind": "official", "cites": [], "documents": []}
        t2 = {"episode": "E", "from_s": 1, "teller": "x", "quote": "q", "kind": "firsthand", "cites": [], "documents": ["log-a", "log-c", "log-b", "other"]}
        save_json(root.stories / "s.json", {"id": "s", "title": "t", "tellings": [t1, t2], "related": []})
        manifests = documents_stage.manifests_dir(root)
        save_json(manifests / "m.json", [{"story": "s", "document": {"id": "log-c", "title": "Log C"}}])
        save_json(manifests / "m.images.json", [{"owner": "log-c", "image_url": "https://example.org/i.jpg"}])
        good = {"canonical": "log-a", "title": "Log A (folded)", "members": ["log-b", "log-c", "log-z"], "reason": "r"}
        lone = {"canonical": "lone", "title": "Lone", "members": ["lone-member"], "reason": "r"}

        def twice_told():
            tell = {"page": "1", "teller": "x", "quote": "The boat left at nine.", "kind": "official", "cites": [], "documents": []}
            save_json(root.stories / "s2.json", {"id": "s2", "title": "t", "related": [],
                                                 "tellings": [{"document": "log-a", **tell}, {"document": "log-c", **tell}]})
        folds = documents_stage.folds_path(root)
        refusals = [
            ("a malformed group", [{**good, "name": "x"}], "must be an object with exactly"),
            ("a canonical longer than an id", [{**good, "canonical": "a" * 61}], "is not a document id"),
            ("a canonical in two groups", [good, {**lone, "canonical": "log-a"}], "also the canonical of group 1"),
            ("conflicting fields", [{**good, "members": ["log-b", "log-d"]}], "date"),
            ("a title whose slug is another document", [{**good, "title": "Other"}], "alias 'other' is the document other"),
            ("a member in two groups", [good, {**lone, "members": ["log-c"]}], "also a member of group 1"),
            ("a member that is another group's canonical", [good, {**lone, "members": ["log-a"]}], "is the canonical of group 1"),
            ("a member named nowhere", [{**good, "members": ["log-b", "nobody-doc"]}], "'nobody-doc' has no document file and no reference"),
            ("a canonical folded earlier", [{**good, "canonical": "log-z", "members": ["log-c"]}], "the canonical was folded into 'log-b' earlier"),
            ("a member folded earlier elsewhere", [{**good, "canonical": "log-c", "members": ["log-z"]}], "member 'log-z' was folded into 'log-b' earlier"),
            ("texts of two formats", [{**lone, "canonical": "pam", "members": ["pam-q"]}], "the text files are of two formats"),
            ("two full texts that differ", [{**lone, "canonical": "pam", "members": ["pam-r"]}], "two full texts that differ"),
            ("a text the folded document does not keep", [{**lone, "canonical": "log-a", "members": ["pam-s"]}],
             "but the folded document keeps a full text"),
            ("a story told twice by one quote", [good], "story s2: tellings 1 and 2 would become the same telling of log-a", twice_told),
        ]
        for label, groups, needle, *setup in refusals:
            save_json(folds, groups)
            for f in setup:
                f()
            before = snapshot(tmp)
            try:
                documents_stage.run(root, echo=lambda line: None)
                out.append(f"expect: documents --fold accepted {label}")
            except SystemExit as e:
                if needle not in str(e):
                    out.append(f"expect: documents --fold refused {label} without naming it ({needle!r}): {e}")
            if snapshot(tmp) != before:
                out.append(f"expect: documents --fold wrote something before refusing {label}")
            if setup:
                (root.stories / "s2.json").unlink()
        save_json(folds, [good, lone])
        documents_stage.run(root, echo=lambda line: None)
        a = load_json(root.documents / "log-a.json")
        want = {"id": "log-a", "title": "Log A (folded)", "issuer": "Harbour", "date": "1958", "url": "https://example.org/b",
                "kind": "official", "attests": ["a", "b", "c"], "aliases": ["log-b", "log-z", "log-c", "log-a-folded"]}
        if a != want:
            out.append(f"expect: the folded canonical is {a}, expected {want}")
        if any((root.documents / f"{m}.json").exists() or (texts / f"{m}.txt").exists() for m in ("log-b", "log-c", "lone-member")):
            out.append("expect: the member document files and texts must be gone after the fold")
        merged = (texts / "log-a.txt").read_text(encoding="utf-8")
        if merged != "[1]\nThe boat left at nine.\n\n[2]\nThe boat came back at ten.\n\n[3]\nNobody saw a lantern.\n":
            out.append(f"expect: the merged passages are {merged!r}")
        lone_text = texts / "lone.txt"
        if not lone_text.exists() or lone_text.read_text(encoding="utf-8") != "[7]\nA lone passage.\n":
            out.append("expect: the lone member's text was not renamed to the new canonical's")
        lone_doc = load_json(root.documents / "lone.json") if (root.documents / "lone.json").exists() else None
        if (lone_doc or {}).get("issuer") != "Lone issuer":
            out.append(f"expect: the new canonical is {lone_doc}, expected one with the member's issuer")
        s = load_json(root.stories / "s.json")["tellings"]
        if (s[0]["document"], s[1]["documents"]) != ("log-a", ["log-a", "other"]):
            out.append(f"expect: the folded tellings name {s[0]['document']!r} and credit {s[1]['documents']}, expected log-a and [log-a, other]")
        if load_json(manifests / "m.json")[0]["document"]["id"] != "log-a" or load_json(manifests / "m.images.json")[0]["owner"] != "log-c":
            out.append("expect: the manifest's document id must be log-a and its images manifest left as it was")
        docs = root.load_dir(root.documents)
        if merge.ensure_document(docs, "Log B", document_aliases(docs)) != "log-a":
            out.append("expect: merge makes a new document of the title Log B, which the fold made an alias of log-a")
        if merge.ensure_document(docs, "Log A (folded)", document_aliases(docs)) != "log-a":
            out.append("expect: merge makes a new document of the group's title Log A (folded), which the fold made an alias of log-a")
        for m, did in (({"id": "log-c", "title": "Log C", "url": None, "text_url": None, "date": None}, "log-a"),
                       ({"id": None, "title": "Lone member", "url": None, "text_url": None, "date": None}, "lone")):
            if sources.find_document(docs, m) != (did, False):
                out.append(f"expect: sources finds {sources.find_document(docs, m)} for {m}, expected {did}, held")
        before = snapshot(tmp)
        documents_stage.run(root, echo=lambda line: None)
        if snapshot(tmp) != before:
            out.append("expect: a second documents --fold on the tiny root changed something")
        save_json(root.data / "eras.json", [])  # the axes the whole-root check reads
        save_json(root.data / "places.json", [])
        a = load_json(root.documents / "log-a.json")
        save_json(root.documents / "log-a.json", {**a, "aliases": []})
        if not any("'log-b'" in x and "log-a" in x and "aliases" in x for x in problems(root)):
            out.append("expect: check passes a fold whose member log-b is missing from its canonical log-a's aliases")
    finally:
        drop_temp(tmp)
    return out


def explain_answer_problems() -> list[str]:
    """`explain.Asker` with a fake model: an answered id that spells out the asked id's truncated last
    word (`...-by-entities-2026` for `...-by-entiti-2026`), or that drops its `-<year>` suffix, is saved
    under the asked id; an id two asked ids begin, or that none does, is refused and the group asked
    once more with a note, and a second refusal stops the run."""
    from . import explain
    out = []
    asked = ["bledsoe-prophecy-of-missiles-stopped-by-entiti-2026", "a-bone-on-mars-in-a-jpl-negative",
             "navy-pilots-describe-a-tic-tac-off-san-diego-2004"]
    good = {"tellings": [{"id": "bledsoe-prophecy-of-missiles-stopped-by-entities-2026", "plain": "One."},
                         {"id": "a-bone-on-mars-in-a-jpl-negative", "plain": "Two."},
                         {"id": "navy-pilots-describe-a-tic-tac-off-san-diego", "plain": "Three."}]}
    got = explain.validate(good, asked)
    if got != {asked[0]: "One.", asked[1]: "Two.", asked[2]: "Three."}:
        out.append(f"expect: a spelled-out or suffix-dropped id must map back to the asked id, got {got}")
    for bad, why in [("bledsoe-prophecy-of-missiles-stopped-by-entities-2025", "another year"),
                     ("a-bone-on-mars", "a shorter id"),
                     ("the-vault-beneath-mount-fictus-1971", "an id none asked begins")]:
        try:
            explain.validate({"tellings": [{"id": bad, "plain": "x"}] + good["tellings"][1:]}, asked)
            out.append(f"expect: explain.validate accepted {bad!r} ({why})")
        except ValueError:
            pass
    two = ["hill-abduction-in-new-hampshire-1961", "hill-abduction-in-new-hampshire-1961-2"]
    try:
        explain.validate({"tellings": [{"id": "hill-abduction-in-new-hampshire-1961-20", "plain": "x"}]}, two)
        out.append("expect: explain.validate accepted an id two asked ids begin")
    except ValueError:
        pass
    prompts: list[str] = []

    def fake(prompt, schema, **kw):
        prompts.append(prompt)
        return {"tellings": [{"id": "no-such-story", "plain": "x"}]}

    asker = explain.Asker(Root(REPO), "fake", 1, None, complete=fake)
    try:
        asker.ask("", asked)
        out.append("expect: a group refused twice must stop the explain run")
    except SystemExit:
        pass
    if len(prompts) != 2 or "previous answer was refused" not in prompts[1] or "letter for letter" not in prompts[1]:
        out.append(f"expect: a refused explain answer must be asked once more with a note (prompts {len(prompts)})")
    return out


def explain_shard_problems(root: Root) -> list[str]:
    """On a copy of the explained root with the stage's tellings removed, `explain --shard 1/2` then
    `--shard 2/2` (groups of two) explain disjoint halves of the ordered list, every other story
    each, and together give every story the telling the full run gave it."""
    from . import explain
    tmp = make_temp("nhi-explain-shard-")
    out: list[str] = []
    try:
        shutil.copytree(root.path, tmp, dirs_exist_ok=True)
        copy = Root(tmp)
        full = copy.load_dir(copy.stories)
        for sid, s in full.items():
            if s.get("plain_by") != "hand":
                save_json(copy.stories / f"{sid}.json", {k: v for k, v in s.items() if k != "plain"})
        stripped = copy.load_dir(copy.stories)
        order = explain.ordered(stripped, None)
        told = set(explain.todo(stripped, None, False))
        if len(told) < 3:
            return [f"expect: the shard case needs three stories to explain, the fixture has {len(told)}"]
        done: list[set[str]] = []
        for i in (1, 2):
            before = {sid for sid, s in copy.load_dir(copy.stories).items() if s.get("plain")}
            explain.run(copy, explain.Asker(copy, "fixture", 1, tmp / "explain.json"), force=False, size=2, shard=(i, 2))
            after = {sid for sid, s in copy.load_dir(copy.stories).items() if s.get("plain")}
            done.append(after - before)
            want = set(explain.shard_of(order, (i, 2))) & told
            if done[-1] != want:
                out.append(f"expect: explain --shard {i}/2 explained {sorted(done[-1])}, not the untold stories among every "
                           f"other one of the ordered list from the {i}th {sorted(want)}")
        if done[0] & done[1]:
            out.append(f"expect: explain --shard 1/2 and 2/2 both explained {sorted(done[0] & done[1])}")
        got = copy.load_dir(copy.stories)
        for sid, s in full.items():
            if got[sid].get("plain") != s.get("plain"):
                out.append(f"expect: after explain --shard 1/2 and 2/2, story {sid}'s plain differs from the full run's")
        for bad in ("0/2", "3/2", "1", "a/b"):
            try:
                explain.parse_shard(bad)
                out.append(f"expect: explain --shard {bad} was accepted")
            except SystemExit:
                pass
        return out
    finally:
        drop_temp(tmp)


def retired_summary_problems(root: Root) -> list[str]:
    """A story that still carries the retired `summary` field is refused by name; the file is restored after."""
    f = sorted(root.stories.glob("*.json"))[0]
    kept = f.read_text(encoding="utf-8")
    s = load_json(f)
    save_json(f, {**s, "summary": "an insider line"})
    try:
        want = f"story {s['id']}: carries the retired field summary"
        if not any(x.startswith(want) for x in problems(root)):
            return [f"expect: check does not refuse story {s['id']} carrying summary"]
        return []
    finally:
        f.write_text(kept, encoding="utf-8")


def quote_timecode_problems(root: Root) -> list[str]:
    """A story whose quote holds a caption time code is refused by name; the file is restored after."""
    f, s = next((f, s) for f in sorted(root.stories.glob("*.json")) for s in [load_json(f)] if s["tellings"][0].get("episode"))
    kept = f.read_text(encoding="utf-8")
    first = s["tellings"][0]
    first["quote"] = first["quote"].replace(" ", " [0:00:16] ", 1)
    save_json(f, s)
    try:
        if not any(s["id"] in x and "quote holds a caption time code" in x for x in problems(root)):
            return [f"expect: check does not refuse story {s['id']}, whose quote holds a caption time code"]
        return []
    finally:
        f.write_text(kept, encoding="utf-8")


def stale_build_problems(root: Root) -> list[str]:
    """A built story in site/data.json carrying `summary` is refused as a stale build; the file is restored after."""
    f = root.site / "data.json"
    kept = f.read_text(encoding="utf-8")
    data = json.loads(kept)
    sid = data["stories"][0]["id"]
    data["stories"][0]["summary"] = "an insider line"
    f.write_text(json.dumps(data), encoding="utf-8")
    try:
        want = f"site/data.json story {sid}: keys out of step with build, extra ['summary']"
        if not any(x.startswith(want) for x in built_story_problems(root)):
            return [f"expect: check does not refuse the stale built story {sid} carrying summary"]
        return []
    finally:
        f.write_text(kept, encoding="utf-8")


def public_build_problems(root: Root) -> list[str]:
    """`public.run` on the finished fixture root, the vault given a fair-use picture beside its free one and another
    story a fair-use picture alone, three.js answered by invented bytes: the build holds the free picture and the
    headshots as WebP and nothing of the fair-use ones, site/data.json is not touched, and a second build fetches
    nothing and changes no byte. Then one fault at a time is planted in the build and `public.problems` must name it; a
    three.js with other bytes, a data file older than its records and a folder of something else must be refused."""
    from . import build, public
    vault = "the-vault-beneath-mount-fictus-1971"
    stories = root.load_dir(root.stories)
    survivor = root.story_aliases(stories).get(vault, vault)  # the story that shows the vault's pictures
    alone = next(s for s in sorted(stories) if s != survivor)
    record = load_json(root.data / "images" / vault / "1.json")
    jpeg = (root.site / "images" / vault / "1.jpg").read_bytes()
    kept = {f: f.read_bytes() for f in (root.site / n for n in ("data.json", "data.js", "plain.json", "plain.js"))}
    fake = {k: f"// {k}".encode() for k in public.THREE_SHA256}
    asked: list[str] = []
    made: list[Path] = []
    out: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        return fake[url.removeprefix(public.THREE_NPM)]

    def refusal(what: str, needle: str, call) -> None:
        try:
            call()
        except SystemExit as x:
            if needle not in str(x):
                out.append(f"expect: public refused {what} with {str(x)!r}, expected {needle!r}")
        else:
            out.append(f"expect: public did not refuse {what}")

    tmp = make_temp("nhi-public-")
    try:
        for sid, n in ((vault, 90), (alone, 90)):
            f, side = root.site / "images" / sid / f"{n}.jpg", root.data / "images" / sid / f"{n}.json"
            made += [f, side]
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(jpeg)
            save_json(side, {**record, "kind": "object", "file": f"images/{sid}/{n}.jpg", "credit": "Fixture Press",
                             "licence": "Press image (fixture)", "licence_kind": "fair-use"})
        with mock.patch.object(public, "THREE_SHA256", {k: hashlib.sha256(v).hexdigest() for k, v in fake.items()}), \
                mock.patch("builtins.print"):
            refusal("a data file older than its picture records", "run pipeline.build", lambda: public.run(root, tmp / "stale", fetch))
            build.run(root, root.site / "data.json")
            full = (root.site / "data.json").read_bytes()
            to = tmp / "build"
            public.run(root, to, fetch)
            first = snapshot(to)
            text = (to / "data.json").read_text(encoding="utf-8")
            pictures = sorted(k for k in first if k.startswith("images/"))
            want = sorted(["images/bo-fixture/1.webp", "images/fay-fixture/1.webp", f"images/{vault}/1.webp"])
            if pictures != want:
                out.append(f"expect: the public build holds the pictures {pictures}, expected {want}")
            if "fair-use" in text or "Fixture Press" in text:
                out.append("expect: the public data.json still names a fair-use picture or its credit")
            if {s["id"]: len(s["images"]) for s in json.loads(text)["stories"] if s["id"] in (survivor, alone)} != {survivor: 1, alone: 0}:
                out.append("expect: in the public data the vault keeps its free picture and the other story has none")
            if (root.site / "data.json").read_bytes() != full:
                out.append("expect: the public build changed site/data.json")
            f = root.stories / f"{alone}.json"
            was = f.read_bytes()
            save_json(f, {**load_json(f), "title": "Reworded since the build"})
            refusal("a story reworded since the build", f"story {alone} (its words)", lambda: public.run(root, tmp / "stale", fetch))
            f.write_bytes(was)
            asked.clear()
            public.run(root, to, fetch)
            if asked or snapshot(to) != first:
                out.append(f"expect: a second public build changes nothing, it fetched {asked} or changed a file")

            def planted(what: str, needle: str, name: str, body: bytes) -> None:
                f = to / name
                was = f.read_bytes() if f.is_file() else None
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(body)
                found = public.problems(to)
                if not any(needle in p for p in found):
                    out.append(f"expect: public.problems on {what} gives {found}, expected {needle!r}")
                f.unlink() if was is None else f.write_bytes(was)

            data, page = json.loads(text), (to / "index.html").read_bytes()
            block = next(s for s in data["stories"] if s["id"] == survivor)["images"][0]
            for what, change in (("a fair-use picture in the data", {"licence_kind": "fair-use"}),
                                 ("a picture whose licence forbids the use", {"licence": "CC BY-NC-ND 4.0"})):
                was = dict(block)
                block.update(change)
                planted(what, "has no free licence", "data.json", json.dumps(data).encode())
                block.clear()
                block.update(was)
            planted("a picture file nothing names", "a picture nothing names", f"images/{vault}/90.webp", b"x")
            planted("the asset map", "assets.json: not a file of the build", "assets.json", b"{}")
            planted("a hidden file", "a name the public site does not serve", "js/_x.js", b"")
            planted("a script from another site", "not a relative address", "index.html",
                    page.replace(b"</body>", b'<script src="https://example.org/x.js"></script></body>'))
            planted("a robots tag", "has a robots tag", "index.html", page.replace(b"</head>", b'<meta name="robots" content="noindex"></head>'))
            planted("a storage key the legal page does not name", "browser-storage keys", "js/notes.js",
                    (to / "js" / "notes.js").read_bytes() + b'\nlocalStorage.setItem("nhi-new-key", 1);')
            refusal("a three.js with other bytes", "has the sha256", lambda: public.run(root, tmp / "other", lambda url: b"altered"))
            (tmp / "taken").mkdir()
            (tmp / "taken" / "letter.txt").write_text("not a build", encoding="utf-8")
            refusal("a folder that is no public build", "neither empty nor an earlier public build", lambda: public.run(root, tmp / "taken", fetch))
    finally:
        for f in made:
            f.unlink(missing_ok=True)
        for d in {f.parent for f in made}:
            if d.exists() and not any(d.iterdir()):
                d.rmdir()
        for f, body in kept.items():
            f.write_bytes(body)
        drop_temp(tmp)
    return out


def fixture_readme_problems() -> list[str]:
    """Every `*_problems` case run_fixture or expectations calls is named in tests/fixtures/README.md, which says
    what each proves."""
    import inspect
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    called = sorted(set(re.findall(r"\b(\w+_problems)\(", inspect.getsource(_run_fixture) + inspect.getsource(expectations))))
    return [f"tests/fixtures/README.md does not name {name}, a case the fixture chain calls" for name in called
            if name != "fixture_readme_problems" and name not in readme]


def review_size_problems(root: Root) -> list[str]:
    """`review.run` on the finished fixture root, with two stories given a 7 MB picture each (a JPEG padded, about
    9.3 MB as a data URI): the page for those two and a third is refused over the artifact limit with nothing
    written, the message naming the size and the split [first], [second, third]. The pictures are removed after."""
    from . import review
    sids = sorted(root.load_dir(root.stories))[:3]
    jpeg = (root.site / "images" / "the-vault-beneath-mount-fictus-1971" / "1.jpg").read_bytes()
    sc = load_json(root.data / "images" / "the-vault-beneath-mount-fictus-1971" / "1.json")
    made: list[Path] = []
    out: list[str] = []
    try:
        for k, sid in enumerate(sids[:2]):
            n = 90 + k
            f = root.site / "images" / sid / f"{n}.jpg"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(jpeg + b"\0" * 7_000_000)
            side = root.data / "images" / sid / f"{n}.json"
            save_json(side, {**sc, "kind": "object", "file": f"images/{sid}/{n}.jpg", "image_url": f"https://example.org/big-{k}.jpg"})
            made += [f, side]
        page = root.path / "review-big.html"
        try:
            review.run(root, sids, page, "Big Review", "")
            out.append("expect: review wrote a page over the artifact limit")
        except SystemExit as x:
            msg = str(x)
            want = [f"  1: {sids[0]}", f"  2: {sids[1]} {sids[2]}"]
            if f"bytes, over the {artifact_limit('text_file_bytes'):,} bytes" not in msg or any(w not in msg.splitlines() for w in want):
                out.append(f"expect: review refused the oversized page with {msg!r}, expected its size and the split {want}")
        if page.exists():
            out.append("expect: review wrote the oversized page before refusing it")
    finally:
        for f in made:
            f.unlink()
        for d in {f.parent for f in made}:
            if not any(d.iterdir()):
                d.rmdir()
    return out


def temp_cleanup_problems() -> list[str]:
    """A fixture run that fails (a copy of tests/fixtures whose first prepared extract answer is not JSON, run
    through `run_fixture`) leaves no temporary folder of the check's behind, with `tempfile` pointed at a folder
    of its own so a live run elsewhere is never looked at."""
    own = Path(tempfile.mkdtemp(prefix="nhi-tempcheck-"))
    try:
        broken = own / "broken"
        shutil.copytree(FIXTURES, broken)
        first = sorted((broken / "answers").glob("*.json"))[0]
        first.write_text("{", encoding="utf-8")
        with mock.patch.object(tempfile, "tempdir", str(own)), mock.patch.object(sys.modules[__name__], "KEEP_TEMP", False):
            try:
                run_fixture(broken)
                failed = False
            except (Exception, SystemExit):
                failed = True
        out = [] if failed else ["expect: the fixture run on a broken copy did not fail"]
        left = sorted(p.name for p in own.iterdir() if p.name.startswith(TEMP_PREFIXES))
        if left:
            out.append(f"expect: a failed fixture run left the temporary folders {left} behind")
        return out
    finally:
        shutil.rmtree(own, ignore_errors=True)


def snapshot(d: Path) -> dict[str, str]:
    return {rel(f, d): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(d.rglob("*")) if f.is_file()}


def run_fixture(fixtures: Path = FIXTURES) -> list[str]:
    if not fixtures.exists():
        raise SystemExit(f"no fixtures at {fixtures}")
    tmp = make_temp("nhi-fixture-")
    try:
        return _run_fixture(fixtures, tmp)
    finally:
        drop_temp(tmp)


def _run_fixture(fixtures: Path, tmp: Path) -> list[str]:
    from . import build, explain, extract, link, merge, score
    shutil.copytree(fixtures, tmp, dirs_exist_ok=True)
    root = Root(tmp)
    answers = sorted((tmp / "answers").glob("*.json"))
    if not answers:
        raise SystemExit("fixture has no answers/*.json")
    links = tmp / "links"
    existing = links / "existing.json"
    out: list[str] = []
    for f in answers:
        if not (links / f.name).exists():
            extract.run(root, f.stem, model="fixture", chunk_words=12000, fixture=f, timeout=1)
    merge.run(root)
    askers = [link.Asker(root, "fixture", 1, existing)]
    link.run_existing(root, askers[0])
    linked = [f.stem for f in answers if (links / f.name).exists()]
    prepared: list = []
    for e in linked:
        extract.run(root, e, model="fixture", chunk_words=12000, fixture=tmp / "answers" / f"{e}.json", timeout=1)
        more = load_json(links / f"{e}.json")
        if not isinstance(more, list) or any(g.get("episode") != e for g in more):
            raise SystemExit(f"fixture: links/{e}.json must be a list of groups of episode {e}")
        prepared += more
    together = tmp / "links-together.json"  # one link call over every linked episode, so they can join each other
    together.write_text(json.dumps(prepared), encoding="utf-8")
    askers.append(link.Asker(root, "fixture", 1, together))
    link.run_candidates(root, linked, askers[-1])
    merge.run(root)
    for a in askers:
        unused = sorted(set(a.fixture) - set(a.used))
        if unused:
            out.append(f"link: prepared answers never asked for: {unused}")
    clip_asker = clips.Asker(root, "fixture", 1, tmp / "clips.json")
    clips.run(root, clip_asker)
    unused = sorted(set(clip_asker.fixture) - clip_asker.used)
    if unused:
        out.append(f"clips: prepared answers never asked for: {unused}")
    pending_hosts = sources.hosts(root, load_json(root.path / SOURCE_MANIFEST))
    source_fetch = SourceFetch(root)
    run_sources(root, source_fetch)
    if (asked := images.fetch_hosts(source_fetch.urls)) != pending_hosts:
        out.append(f"expect: the sources run fetched from {asked}, but sources.hosts gave {pending_hosts}")
    documents_stage.run(root, echo=lambda line: None)
    people_stage.run(root)
    score.run(root)
    explain.run(root, explain.Asker(root, "fixture", 1, tmp / "explain.json"))
    build.run(root, root.site / "data.json")
    read = read_asset_map(root)
    out += problems(root, read)
    out += expectations(root)
    out += asset_expectations(root, read)
    out += source_expectations(root, load_json(root.path / "expect.json"))
    out += source_ingest_problems(root)
    out += fetch_hosts_problems(root, pending_hosts)
    out += fetch_refusal_problems(root)
    out += image_resize_problems(root)
    before = {**snapshot(root.data), **snapshot(root.site / "images"), **{f"sources/{k}": v for k, v in snapshot(root.path / "sources").items()}}
    again = link.Asker(root, "fixture", 1, None)
    link.run_existing(root, again)
    link.run_candidates(root, None, again)
    if again.calls:
        out.append(f"link is not idempotent: a second run asked {again.calls} question(s)")
    stats = merge.run(root)
    clip_again = clips.Asker(root, "fixture", 1, tmp / "clips.json")
    clips.run(root, clip_again)
    if clip_again.calls:
        out.append(f"clips is not idempotent: a second run asked {clip_again.calls} question(s)")
    src_again = SourceFetch(root)
    if run_sources(root, src_again)["changed"] or src_again.calls:
        out.append(f"sources is not idempotent: a second run changed stories or fetched {src_again.calls} time(s)")
    if any(v for k, v in documents_stage.run(root, echo=lambda line: None).items() if k != "groups"):
        out.append("documents --fold is not idempotent: a second run reported changes")
    if any(v for k, v in people_stage.run(root).items() if k != "groups"):
        out.append("people --fold is not idempotent: a second run reported changes")
    score.run(root)
    explained = explain.Asker(root, "fixture", 1, tmp / "explain.json")
    explain.run(root, explained)
    if explained.calls:
        out.append(f"explain is not idempotent: a second run asked {explained.calls} question(s)")
    after = {**snapshot(root.data), **snapshot(root.site / "images"), **{f"sources/{k}": v for k, v in snapshot(root.path / "sources").items()}}
    if before != after:
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        out.append(f"the chain is not idempotent: a second run of link, merge, clips, sources, documents, people, score and explain changed {changed}")
    if any(v for k, v in stats.items()):
        out.append(f"merge is not idempotent: a second run reported {stats}")
    out += retired_summary_problems(root)
    out += quote_timecode_problems(root)
    out += stale_build_problems(root)
    out += public_build_problems(root)
    out += explain_shard_problems(root)
    out += explain_answer_problems()
    out += review_size_problems(root)
    out += temp_cleanup_problems()
    out += fixture_readme_problems()
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=REPO)
    ap.add_argument("--fixture", action="store_true")
    ap.add_argument("--keep-temp", action="store_true", help="keep the temporary folders the fixture chain makes, each path printed")
    a = ap.parse_args(argv)
    global KEEP_TEMP
    KEEP_TEMP = a.keep_temp
    if a.fixture:
        out = run_fixture()
    else:
        read = read_asset_map(Root(a.root))
        out = problems(Root(a.root), read) + public_tree_problems()
    for p in out:
        print(p)
    if not a.fixture:
        r = Root(a.root)
        try:
            doc = people_stage.load_fold_file(r)
        except SystemExit:
            doc = {"groups": [], "distinct": []}  # the problems above name it
        pairs = warned_pairs([f.stem for f in r.people.glob("*.json")], doc)
        for x, y in pairs:
            print(f"warning: people {x} and {y} may be one person; fold them through data/person-folds.json or list them there as distinct")
        if pairs:
            print(f"check: {len(pairs)} near-duplicate person pair(s), warnings only")
        for sid, words in gap_claims(r):
            print(f"warning: story {sid}: its plain telling may claim a gap (\"{words}\"); tell it again with explain --force, or leave it when the words are innocent")
        unmapped = unmapped_pictures(r, read[0])
        if unmapped:
            print(f"warning: {len(unmapped)} picture(s) under site/images have no asset in {ASSET_MAP}; the published page "
                  f"loads them from beside itself, where the artifact holds no picture files: {', '.join(unmapped[:5])}"
                  + (", ..." if len(unmapped) > 5 else ""))
    label = "fixture" if a.fixture else str(a.root)
    if out:
        print(f"check: {len(out)} problem(s) in {label}")
        return 1
    print(f"check: ok ({label})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
