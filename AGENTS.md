# beets-config: agent guide

Curtis's "home base" for [beets](https://beets.io): the live config, the
`ctrpaths` path logic, and `setup.sh`, which rebuilds the whole beets setup
from scratch if it breaks. See `README.md` for flexible attributes, naming
schemes and the FAQ on fixing locations, metadata and romanization.

## Layout

- `config/` is the live beets config directory: `~/.config/beets` is a
  symlink to it. Only `config.yaml` is tracked. The gitignored rest is live
  state: `library.db` (with dated backups like `library.db.20261107`),
  `romanize-names.json`, OAuth tokens and `state.pickle`. Never commit them.
  `cloudsync.json` holds credentials (`config.yaml` pulls it in with
  `include:`), and `cloudsync/` holds beets-cloudsync's tokens and state.
- `ctrpaths/__init__.py` holds the inline path fields (`topdir`, `subdir`,
  `albumdir`, `safetitle`, `safeartist`, `disc_and_track`...) that
  `config.yaml` wires up under `album_fields`/`item_fields`. It is installed
  editable by `setup.py`. All romanization is delegated to beets-romanize
  (`beetsplug.romanize.text`).
- `beetsplug/categorize.py` is the `categorize` plugin: on import, and
  for library music with `beet categorize <query>`, it asks for `category`
  and that category's follow-up fields, per `categorize:` in
  `config.yaml`. It is meant to be general (no library knowledge in the
  code) so it can be published later. `data/<field>.txt` files map titles
  to suggested values. It is installed with ctrpaths; `beetsplug` is a
  namespace package, so it must never get an `__init__.py`.
- `issues/` holds Curtis's writeups of open problems and ideas. Keep them
  current: when a change resolves (part of) an issue, update or delete that
  file in the same commit. `issues/upstream-prs.md` lists bugs found in beets
  and plugins that still need filing upstream.
- `specs/` holds implementation plans for larger efforts, such as
  `specs/ytimport.md` (better metadata for YouTube imports).
- `bin/` has ad-hoc tidying scripts (`beets-checkup` is the top-level one).
  `data/` has the genre list and categorize's mapping files. `beets-flask/` has config for a
  beets-flask container, which has not been used in a long time.
- `.local/` (gitignored) is Curtis's local-only scratch: notes, specs, TSVs.
  Read it if relevant, but do not move it into the repo.

## Related repositories (all in `~/code/music`)

- `beets-romanize`: Curtis's plugin (github.com/ctrueden/beets-romanize, on
  PyPI) that gives Latin-script paths (and, with `tags: yes`, tags) while
  the DB keeps the original scripts. It grew out of ctrpaths. Read its
  README for overrides, the `beet romanize` command, pseudo-release
  lookup and tag mode. Changes to romanization behavior belong there, not
  in ctrpaths. The live install uses its PyPI release, so a fix there
  reaches the library only after a release and a bump of
  `romanize_version` in `setup.sh`.
- `beets`: a clone of beetbox/beets (Curtis's fork is ctrueden/beets, with a
  `qol` branch). It is **not** what runs: hacking on it must not touch the
  live library.
- `beets-ibroadcast`, `ibroadcast-python`: Curtis's own; upload the library
  to iBroadcast.
- `beets-cloudsync`: Curtis's own (ctrueden/beets-cloudsync, not yet on
  GitHub or PyPI); the `cloudsync` plugin (`beet cloud`) that links items
  to Spotify and YouTube Music and uploads playlists there and to
  ListenBrainz. Its design, roadmap and notes on each service are in its
  `docs/design.md`, and belong there; only what concerns this library goes
  in `issues/link-to-cloud-services.md`.
  Installed editable.
- `beets-ytimport`: third-party (mgoltzsche), installed editable from the
  `music-metadata` branch, which has our metadata fixes (see
  `specs/ytimport.md`).
- `whatlastgenre`, `beets-artistcountry`: third-party plugins, installed
  editable.
- `beetle`: a third-party web UI (Svelte, `qol` branch), not part of the
  beets install.

## How beets is installed

`setup.sh` installs `beet` as a uv tool: **pinned PyPI releases** of
beets (`beets_version`, currently 2.14.1) and beets-romanize
(`romanize_version`, currently 0.1.0), plus editable installs of this repo
and the other plugins above. Third-party plugins are found through the
`beetsplug` namespace package, so there is no `pluginpath`.
The tool's Python is `$(uv tool dir)/beets/bin/python`. To pick up a new
dependency, reinstall: `uv tool uninstall beets && ./setup.sh`.

Upgrading beets can migrate the DB schema irreversibly: back up
`config/library.db` first. Past migrations had bugs (see
`issues/upstream-prs.md`).

## The live library

- Music lives at `/quark/music` (a NAS share). About 58,000 items in 3,100
  albums, including many Japanese releases.
- Jellyfin scans it and writes `album.nfo`/`artist.nfo` and `.lrc` files
  next to the music. `clutter` and `filetote` are configured around that.
- `beet ib-upload` re-uploads every track whose mtime changed, losing its
  iBroadcast play history. So writing tags to many files is costly.
- Older imports have tags in the files that the DB lacks (MusicBrainz
  artist IDs, `albumtypes`, barcodes, ISRCs, OC ReMix subtitles). A
  library-wide `beet write` would erase them. Backfill or `beet mbsync` first.

## Working rules

- **Dry-run first, and let Curtis run the real thing.** Preview path
  changes with `beet move -p <query>`, diff the result, and categorize what
  changes. Curtis runs the real `beet move`, mass `beet write`, `beet
  romanize` on the whole library, and other library-wide operations, unless
  they ask you to. A full dry run takes about 40 minutes. Run it with
  `PYTHONUNBUFFERED=1` and strip ANSI codes from the output.
- Path stability matters. Any change to ctrpaths, beets-romanize, overrides
  or the asciify behavior can rename folders across the library. Measure the
  blast radius with a dry run before calling a change done.
- `romanize-names.json` works like a lockfile, not a cache. Regenerating
  it can rename folders if MusicBrainz changed. Back it up with a dated
  copy, as with `library.db`.
- Fix wrong romanizations with `romanize: overrides:` in `config.yaml`,
  grouped and commented by reason (bad MusicBrainz alias, credited to the
  wrong artist, and so on).
- `romanize: prefer: transliteration` is deliberate (Curtis's wife prefers
  romaji over English translations). Do not flip it.
- MusicBrainz allows about 1 request per second. Lookups for the whole
  library are slow, so prefer targeted queries.

## Known beets quirks

- The `inline` plugin does not give item fields the album's flexible
  attributes. ctrpaths works around this by taking `db_obj` and calling
  `obj.get()`, which falls back to the album. Keep it that way, or
  `beet move` stops honoring album-level `category=` and similar.
- Since beets 2.9, items have plural list fields (`composers`, `lyricists`,
  `arrangers`, `remixers`, `genres`). The singular `composer` is deprecated
  and warns. Albums may still have a legacy `composer` flexible attribute.
- `subtitle` is a built-in field since 2.11 (ID3 `TIT3`), so it is no
  longer a custom flexible attribute.
- beets ignores MusicBrainz "writer" credits (see
  `issues/musicbrainz-writer-credits.md`).
- MusicBrainz genres are off (`musicbrainz: genres: no`), because
  whatlastgenre (`wlg`) manages genres and `mbsync` would overwrite them.
- Never enable `copyartifacts`: it corrupted filenames in the past.
  `filetote` replaces it.

## Conventions

Commits go straight to `main`, in the imperative mood with no trailing
period. Prefix them with `romanize:` or `ctrpaths:` when they touch only
that area. Do not push unless asked.
