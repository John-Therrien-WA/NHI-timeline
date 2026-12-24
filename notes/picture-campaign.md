# Picture campaign

The aim: every story carries at least one picture, a stand-in where nothing closer exists, a well-attested story several, so the page can show a picture as the story's card instead of a bare sphere. The campaign runs as waves of `scout` agents, each given a batch of stories and this brief, each returning a pick and an alternate per story; the writer makes the manifest `pipeline/images.py` ingests from the picks, an alternate taking the place of a pick that fails. The rules below are the project's (`CLAUDE.md` Principles, `schema.md` Images); the brief restates them for an agent that has read neither.

## Scout brief

NHI-timeline shows stories people have told about non-human intelligence, each with who told it. The page never claims a story is true. Stories without a picture get lost on it, so every one gets a picture. Every story in your batch must come back with a picture. "Nothing found" is not an answer; the ladder below always ends somewhere good.

You write no files. Your final message is the manifest (form below), nothing else but the closing lines asked for.

### Read first
1. Your batch file (named in your prompt): `id`, `title`, `years`, `place_text`, `claims`, `summary`, `plain`, `independent_tellers`, `tellers`. `plain` says what the story is about; go by it, not the title.
2. The used-sources list (named in your prompt): the source pages of the pictures already on the timeline, the `source` of every sidecar under `data/images/`. Do not return any of them.

### The ladder: take the highest rung that gives a good picture
1. The very thing: the object, craft, building, instrument, or the event itself.
2. The document: its first page, cover, a patent drawing, a newspaper page, a manuscript leaf, a hearing room.
3. The named place, at the time if possible, else today.
4. A person the story is about (rules below).
5. An artwork of the story's subject: an engraving, painting, relief, manuscript illumination, old map. Natural for scripture, myth and ancient history.
6. A stand-in: an object of the same type (the same model of truck, radar, helmet, missile capsule, telephone, laboratory instrument), a landscape of the same region, a period scene. Pick the one concrete, visual detail in the telling that a reader would remember (a pilot's glove, a tray of soil, a dog whistle, a chessboard, a casino at night) and find a fine photograph of that thing.
Prefer a striking, legible picture to a dull exact one when both are honest: it is seen as a small card in a dark 3D scene, so one clear subject beats a crowded view, a logo or a page of small print. Never a generic starry sky, a stock "alien" or a UFO drawing.

### One picture each, all different
For each story return a `pick` and an `alternate`, two different photographs. No photograph may appear twice anywhere in your answer. Stories in your batch belong together, so plan the whole set first: give each its own object, spot or angle.

### Hard rules
- **Honest captions.** One or two plain sentences: what the photograph shows and when, then how it relates to the story ("the account is told of ..."). Never state that the story happened. A picture that is not of the very thing, place, document, person or subject of the story is a stand-in: set `"stand_in": true` and say in the caption what it really shows and that it stands in, using the words "stands in for", with the picture as the subject so that a plural needs no second sentence ("The picture stands in for the interviews the account describes."). An artwork of the story's own subject is not a stand-in; a later artist's picture says who made it and when. No em dashes.
- **Stand-ins are free-licensed only, never show an identifiable face, and are never kind `person`.**
- **People.** Kind `person` needs a free licence and `independent_tellers` of 2 or more, or the person shown among `tellers`; put their person id in `person` (a file name in `data/people/`, without `.json`; if they have none, their name). Only someone the story itself is about, and only where the story does not accuse them of a crime or wrongdoing. For any other kind, no recognisable living person's face.
- **Never**: the scene, victim or grave of a death, or a photograph taken in connection with one (several stories concern deaths: use the person's field of work, a document or an instrument); an AI-generated, digitally faked or altered image, or a claimed UFO or alien photograph presented as real (Commons has some: read the file's description and categories); an image of a real person in a made-up situation.
- **Licence.** `free`: public domain, CC0, CC BY, CC BY-SA, US government work. `fair-use` only on rungs 1 and 2 when nothing free exists (a book cover, a document scan, a press image of the very object). Copy the licence as the source states it; a file whose licence you did not see is not returned.
- **Format.** JPEG or PNG (not SVG, TIFF, PDF, WebP), at least about 600 px on the long side, no borders of text or watermarks. A file you have not opened the description page or imageinfo of is not returned: file names from memory are often wrong.

### Searching
Wikimedia Commons first, through WebFetch:
- search: `https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch=<words>&srnamespace=6&srlimit=20&format=json`, or `https://commons.wikimedia.org/w/index.php?search=<words>&ns6=1`
- licence, author, date, size: `https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo&iiprop=extmetadata|url|mime|size&titles=File:<name>&format=json` (several titles joined with `|`)
- the images of the Wikipedia article on the subject; Commons categories.
Then NASA, NARA, Library of Congress, DVIDS, government sites, Google Patents, archive.org. WebSearch is a shared, limited resource: your prompt says how many calls the batch may spend (none unless it says so), for a story whose subject you cannot name or place otherwise. Join titles in one imageinfo call instead of asking for them one by one. When a site answers 429, wait the seconds its Retry-After names before the next request to it: another story on the same site is throttled too.
Judge a picture by its description, title and categories, or fetch a small thumbnail and look at it; say `"doubt"` where you are unsure what it looks like.

### Answer
One fenced JSON block, a list with one object per story in batch order:
{"story": "<id>", "pick": {E}, "alternate": {E}, "doubt": "<optional, one line>"}
where E is
{"owner": "<story id>", "kind": "object" | "place-then" | "place-now" | "person" | "artwork", "image_url": "...", "source": "...", "licence": "...", "licence_kind": "free" | "fair-use", "credit": "...", "caption": "...", "date": "YYYY or YYYY-MM or YYYY-MM-DD, only when the source gives it", "person": "only for kind person", "stand_in": true (only for a stand-in, else left out)}
`object` covers documents, craft, buildings and instruments. `artwork` is a painting, engraving, relief, sculpture or illumination that depicts the story's subject.
For a Commons file `image_url` is `https://commons.wikimedia.org/wiki/Special:FilePath/<File_name_with_underscores>?width=1280` (`?width=480` for fair use) and `source` is `https://commons.wikimedia.org/wiki/File:<File_name>`; percent-encode special characters. For another host, `image_url` is the direct file and `source` the page it is on. `credit` is the Artist field as it stands, else the Source field.
A range or a decade goes into the caption in words, never into `date`.
After the block, two lines: `Stand-ins: N of M`, and `WebSearch calls: N`.

## Running a wave

- A scout's final message is capped at 6,000 characters, which the JSON form above passes at about four stories. Give the wave a compact line form (a line per picture: story number, file name, kind, caption of at most 110 characters, doubt) and batches of at most 12, and build the manifest from the lines with a script.
- Compare each scout's picks and alternates with every batch already chosen as the answer arrives, before a contact sheet is made: scouts cannot see each other's picks.
- Build the contact sheets one after another, never side by side: Wikimedia throttles the previews too.
- The download prints its count (`12/207`) and its waits. Report progress from that count, never from a count of files in the folder.

## State

Written by the lead only. Each wave: the batches, the agents, what came back, what the ingest kept, the commit.

- Wave 1 (pilot, 17 October 2026, 23:45 CEST): the 100 well-attested stories without pictures, five batches of twenty by score, five scouts in parallel. The scouts returned 125 entries for 77 of the 100 stories; 23 found nothing usable. Ingest kept 124 (123 free, 1 fair-use, the Condon Report cover); Homestead AAF 1943 for the Nixon and Gleason story still hit a Wikimedia 429 and is left out. A visual pass over contact sheets found no faces; the figures in the Oberth museum picture are mannequins. Pace: about 5 minutes and 90k tokens per batch of 20. Ingest lessons: Wikimedia answers a burst of full-size `Special:FilePath` downloads with 429 and asks for its standard thumbnail widths, so a manifest names `?width=1280` (sips still caps at 1200), and `images.py` waits a 429 out (30, 90, 180 s) before it fails a download. Each ingest ran behind a network allowlist; the stage is idempotent, so a re-run only adds the missing. After this wave the run stops for John: expected coverage and pace reported, his yes starts the told-by-several wave (77 stories, four batches) and the told-once waves (2885 stories, 116 batches of 25).
- Wave 2 (22 October 2026): the told-by-several and told-once stories without pictures, in batches of 25 by score, the batch files drawn by the lead. Batches 1 to 10 ran (1 to 4 in the session's sixth and seventh contexts, 5 to 10 in the eighth), each with one builder and one Opus scout: the scout found the pictures, the builder verified the manifest on a scratch copy of the repo and looked at every picture, and the lead ingested on main one batch at a time, each batch its own commit. What the ingests kept: batches 1 and 3 together 43 pictures on 31 stories, batch 2 26 on 20, batch 4 37 on 22, batch 5 24 on 20 (22 in its commit, 2 on retry), batch 6 21 on 20 (Wilson's and Armstrong's portraits on retry), batch 7 21 on 17, batch 8 24 on 17 (the Potala on retry), batch 9 28 on 19, batch 10 26 on 21. The files Wikimedia's rate limit held back were retried as one combined manifest at the close, in two runs; every one of them landed, the last four (Wilson, Armstrong, the Potala, the Malmstrom launch control facility for the Wall Street Journal story) in the final run. Main after the wave: 547 pictures (12 fair-use, 83 person pictures, 38 headshots) on 361 stories and 38 people. Lessons: Wikimedia's 429s dominate the pace (a batch of 25 takes 40 to 60 minutes of waits, and builders downloading in parallel make it worse; one combined retry manifest at the end is the cheap fix); a manifest names the `?width=1280` form; a `person` field must be a person id; a person picture stands only where two or more independent tellers name the person (one teller naming them beside a narrator who names no one is a drop: Lundahl, Smyslov, Grusch in batch 9, Sarfatti); the scene of a death is never used (Pad 34 for Grissom, Dealey Plaza); a coarse halftone or a thin strip is dropped (Puthoff's halftone, the GISP2 ice-core strip, the AARO logo); the reader looks at every picture before the hand-over. Batches 11 to 13 (75 stories, batch files drawn) were not started and wait for another session, together with the corpus-wide retell.
