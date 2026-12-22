# NHI-timeline

An interactive timeline of the stories told about non-human intelligence (NHI) and disclosure: which story is told about which era and which place, by whom, in which podcasts and documents, and how well each story is corroborated across the whole corpus. John's project (8 October 2026).

The timeline shows stories, not facts. A story is what someone said happened; the project records who said it, where, when, and who else says the same, and lets the corroboration do the ranking. Nothing here asserts that any story is true.

## Principles

- **Every story carries its tellings.** A story exists in the data only with at least one telling: an episode or document, a time code or page, and the quoted words. A story without a quote is a note, not a story.
- **Corroboration is counted, never judged by taste.** The score is a function of the tellings (how many independent tellers, of what kind, with what documents), normalised against the corpus, so a story's place on the timeline follows from the data and changes when the corpus grows.
- **Independence is explicit.** A teller who repeats another teller is not a second source; the data says whom a teller cites. The same person telling the same story on three podcasts is one teller.
- **Plain files are the database.** JSON for data, Markdown for notes, one file per thing, hand-correctable, diffable. No server, no binary store.
- **Fail loud.** Malformed data or a violated precondition raises with a clear message. A crash beats a quiet wrong score.
- **Living docs.** This file and the others describe the current state; git is the history. No changelogs, no dated narration in docs. No em dashes anywhere; commas, colons, periods, parentheses.
- **Photographs are free or credited, and a face stays beside its own words.** A story's pictures are objects and places (the place at the time preferred, the place today the last resort), or a person picture: a free-licensed photograph of someone the story is about, allowed only when two or more independent tellers tell the story or the person shown tells it themselves. Pictures are free-licensed (public domain, CC0, CC BY, CC BY-SA, US government works) or credited fair use (news photos, book covers, press images, never a person picture) kept at thumbnail size and flagged `fair-use`. A person's headshot is free-licensed only and shown only beside that person's own tellings, never as a story's picture. While any fair-use image is in `site/images/`, the page stays private.
- **Sources stay reachable.** Transcripts are YouTube's own captions (`yt-dlp`), kept under `sources/` by video id and cited by time code; nothing is scraped that the platform does not publish. When YouTube will not serve them, creator-watch's Gemini transcript is the fallback (`pipeline/gemini_captions.py`, marked `captions_source: gemini`, time stamps approximate). A public source a story names that can be read in the open (a paper, a book, a memo, a patent, a court record, an article) is checked, and the page shows what it says, verbatim, with its locator, URL and picture: a public-domain text kept whole as fetched, any other only as the quoted passages.
- **A source note reads the source as its tellers mean it.** It says what the source says that bears on the claim, then names the gap between source and tellers as a step in reading ("the step from watched to infiltrated is the tellers' reading; the text neither states nor excludes it"); it never argues from a word or name the source does not use, nor lets its silence stand as refutation or as corroboration. A disputed or anonymous document (the MJ-12 papers, the Eisenhower briefing document, a leaked report, a forum thread) is quoted beside the story as a source note only, never as a telling, so it moves no attestation, and the note opens with the document's provenance: where it comes from and what is disputed about it.

## Layout

`schema.md` gives the shape of every data file; each pipeline stage's module docstring (its `--help`) is its contract: read it before editing or running the stage.

- `data/stories/<slug>.json`: one story each, the heart of the project. Its `plain` telling is written by `explain.py` for an adult who follows the news (`prompts/explain.md` states the reader), `plain_by: "hand"` when a person wrote it. Its `discussion` holds `debunk`, `rebunk` and `note` entries written by hand and the `source` entries `sources.py` writes; recording a debunk asserts nothing about who is right.
- `data/notes/<story id>.json`: viewer notes on a story, pulled by hand from the page's artifact database and folded into the story by a person (`README.md`, To fold viewer notes). Notes on the page as a whole (the db's `feedback` collection) are read with ArtifactData by the session that acts on them and enter the repo only when a person acts on one, as a change or a line in `notes/`.
- `data/people/`, `data/episodes/<video id>.json`, `data/documents/`: the tellers, the episodes, the public documents.
- `data/eras.json`, `data/places.json`: the timeline's axes, hand-edited. `data/place-aliases.json`, `data/person-aliases.json`: free-text places and name spellings to ids.
- `data/person-folds.json`, `data/document-folds.json`: the decided folds (and the `distinct` person pairs), hand-correctable, applied by `people.py --fold` and `documents.py --fold`. A first-name or placeholder stub id ("jack", "guest", "max") is never folded (it would swallow every future Jack): its tellings are repointed by hand in the story files.
- `data/images/<owner>/<n>.json` and `site/images/<owner>/<n>.jpg` (or `.png`): a photograph's sidecar and file, git-tracked, free ones at most 1200 px on the long side, fair-use ones at most 480 px.
- `data/candidates/` (generated), `data/clips.json` (the clips ledger, hand-correctable with `"by": "hand"`), `data/links.json` (the link decisions), `data/scores.json` (generated).
- `sources/captions/<video id>.<lang>.vtt` and `.txt`, `sources/documents/<document id>.txt`: the evidence, git-tracked. `sources/manifests/`: the scouts' manifests ingested, the record of what was read where.
- `publish/assets.json`: the published page's picture map (page path to asset url); the publish procedure is in `README.md`, To publish the page.
- `pipeline/`: one module per stage, every stage taking `--root DIR`. In chain order: `captions` (`gemini_captions` its fallback), `extract` (Sonnet), `link`, `merge`, `clips`, `sources`, `documents --fold`, `people --fold`, `score`, `explain`, `images`, `build`; beside them `review` (a review page for John) and `check` (keeps the data honest; `--fixture` runs the chain offline on `tests/fixtures/`). `llm.py` is the one wrapper around `claude -p`. `common.py` holds the slug rule (`slugify`, never `slug`), the document-id rule (`is_document_id`) and the alias maps; `images.py` holds the downloader `sources.py` uses too.
- `prompts/`: the prompts the pipeline sends, as files, never inline strings.
- `tests/fixtures/`: a tiny fictional corpus the chain runs end to end offline, checked against `expect.json`; its `README.md` says what each case proves. Nothing in them is a real claim.
- `tests/walk.mjs`: walks the page in headless Chrome and leaves a picture and frame times per stop; run after any change under `site/` and look at the pictures (`README.md`, The page).
- `site/`: the 3D page, published from the desktop-app kit's build of `site/app.json`. Before editing it, read `README.md`, The page, and the header comment of the file. The kit's `kit/` scripts are never copied into this repo.
- `notes/`: research notes: the seed timeline, the queue, `prior-art.md`, `trust-prior.md` (the research behind the weights and the institutional-trust knob).
- `schema.md`: the data shapes. `scoring.md`: how the score is computed and why.

## The score, in short

A story's independent tellers (one who cites another teller is a repetition; citing a source's own words is not) are weighed by kind, an official's weight times the institutional-trust knob the page can move, with its documents; that attestation over the corpus median attestation is the score (1.0: as well attested as the typical story here), and the tier (`well-attested`, `told-by-several`, `told-once`) names the band the page foregrounds. A contradiction flags and never reduces; a shared teller is a count, never a link. `scoring.md` holds the full rule, the weights and the open questions.

## Working here

- Python 3.12, `uv`, no dependencies beyond the standard library; `../creator-watch` checked out beside this repo, with its `.venv` and keys file, for the Gemini fallback only; `yt-dlp` and `claude` on the path. `uv run python -m pipeline.<stage>`, and where `uv run` cannot start, `.venv/bin/python -m pipeline.<stage>` from the repo root; the order is in `README.md` under Run. `.venv/bin/python -m pipeline.check --fixture` after any change to the pipeline. The review stage and the fixture check read the artifact limit from the desktop-app kit, so `FLUXTECH_KIT` names the kit's folder in their environment.
- The fetching stages run from the repo root with `.venv/bin/python`, each run allowed exactly the sites it may reach: `.venv/bin/python -m pipeline.images <manifest> --hosts` (add `--from <scratch root>` when the run will have it) and `.venv/bin/python -m pipeline.sources <manifest> --hosts` print that list as JSON; the run is then `.venv/bin/python -m pipeline.images <manifest> --keep-going` (or `pipeline.sources`) with exactly that list. A refused host (one a redirect reaches included) stops the run with its name, `--keep-going` or not: add it to `images.REDIRECT_HOSTS` when a URL's host redirects there, then run again (what is held is kept). `pipeline.check` and `pipeline.check --fixture` fetch nothing and run with no hosts.
- `check --fixture` removes every temporary folder it makes (`check.TEMP_PREFIXES`) when each case ends, and keeps them only with `--keep-temp`, so a leftover is never tidied by glob. Never merge or rebuild while a fixture run is live: two stages on one temp root race.
- A branch never commits a rebuild of `site/data.json`, `site/data.js`, `site/plain.json` or `site/plain.js`: main rebuilds after the merge, and a conflict in those files on a merge is taken `--ours` and rebuilt.
- An explain shard run (`--shard i/n`) is restarted after any pipeline fix: a running shard keeps the code it started with.
- A story is edited by hand in its JSON when the pipeline gets it wrong; `check.py` keeps hand edits honest.
- Quotes are verbatim from the captions, with the video id and the time code: a substring of the caption text with the `[h:mm:ss]` prefixes stripped and whitespace collapsed, case and punctuation exact. A paraphrase is marked as one.
- The repo is public: no tracked text file holds a path on one machine, no tracked file outside the corpus, the built data and the third-party evidence holds a note on how one machine's tools are set up, and a folder the code needs comes from an environment variable with no default (`check.py`, `public_tree_problems`).
- Git: commit after each piece of work; `origin` is the GitHub repo `John-Therrien-WA/NHI-timeline`; push at the end of a session; never force-push.
- Prior art and the hazard list (what must never be stated as fact, the platforms' labelling rules) live in `notes/` and are read before anything is published.

## Open work

Each item: where, what is wrong or missing, the fix, the cheapest check.

- `pipeline/check.py:187` (`MACHINE_HOME`) still misses three spellings of a home-folder path in code: the macOS users folder written in backticks with no slash after it, a `getenv` call with spaces inside its parentheses around the quoted name, and the Linux home root. Fix: add the three to the pattern, each literal split as the others are. Check: a throwaway probe line of each spelling matches, and `check` still passes on the tracked tree.
- `public_tree_problems` (`pipeline/check.py:193`) has no test of its own; it runs only inside the full check (`:2349`). Fix: one `check --fixture` case that plants a tracked file with a machine path and expects the refusal naming it.
- `site/js/desktop.js:27`: before the kit is up, a failure shows in the page's own toast, a second status surface beside the kit's status line. Fix, if the set's rule is one surface: show it in the kit's boot failure line instead.
