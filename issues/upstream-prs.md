# Upstream bug reports and PRs to file

Found while upgrading to beets 2.14.1 (November 2026). Line numbers are for
beets master at 27e390ce9. None of these had an existing issue when checked.

Filed so far:

- web: serve embedded album art (beetbox/beets#7223, from `ctrueden/beets:qol`).
  Beetle depends on it.

## beets

### 1. inline: item fields can't see album-level values (one-line fix)

`beetsplug/inline.py`, `_dict_for()` (line ~103):

```python
for key in obj.keys(computed=False):
    ...
    out[key] = obj._get(key)
```

For an item, `obj.keys()` includes the album's field names, but `_get()` reads
only the item's own fields, so album-only attributes (e.g. a flexible attribute
set with `beet modify -a category=Classical`) come through as `None`. The fix is
`obj.get(key)`, which falls back to the album.

Repro: set an album-only flexible attribute, use it in an item-level inline
field, and run `beet ls -f '$myfield'` on the album's tracks. It prints nothing.

Workaround here: ctrpaths takes `db_obj` (inline passes it since 2.10) and calls
`obj.get()` itself.

### 2. Upgrade from pre-2.7 to 2.13+ loses the instrumental-lyrics flag

`beets/library/migrations.py`:

- `LyricsMetadataInFlexFieldsMigration` (2.7) parses each lyric with
  `Lyrics.from_legacy_text()`. `Lyrics.__post_init__` calls
  `handle_instrumental()`, which turns the text `[Instrumental]` into
  `text=""` and `instrumental=True`. The migration then writes `full_text`
  (now empty) back to the table. Its `lyr_fields` list is backend, url,
  language and translation_language, so `instrumental` is never stored.
- `InstrumentalLyricsInFlexFieldMigration` (2.13) looks for
  `lyrics == '[Instrumental]'`, but those rows are already empty, so nothing is
  flagged.

The result: every instrumental track (1,648 of them here) loses its marker
silently. Fix: include `instrumental` in the 2.7 migration's flex rows (store
`lyrics_instrumental=1` when true). Users who already upgraded can recover the
flags from the `library.db-before-items-lyrics_metadata_in_flex_fields.bak`
backup (that's how I restored them here).

### 3. New built-in fields silently hide custom attributes of the same name

2.11.0 added a built-in `subtitle` field (ID3 `TIT3`, commit 7eadc5e1d). Any
library that already had a flexible attribute called `subtitle` keeps the old
values in `item_attributes`, but beets now reads the new, empty, built-in
column instead. Nothing warns the user, and paths using `$subtitle` change.

Ask for at least one of:
- A changelog note under 2.11.0 that a flexible `subtitle` is now hidden.
- A migration that copies a flexible attribute into a new built-in column of
  the same name when the column is NULL (and removes the flex row).
- A general warning at startup when a flex attribute shadows a fixed field.

Workaround here: copied the 36 values into the built-in field by hand.

### 4. Migrations create `:memory:-before-*.bak` files

`beets/dbcore/db.py`, `Migration._before_migration_backup()` (line ~1065):

```python
dest = os.fsdecode(self.db.path) + f"-before-{table}-{self.name}.bak"
```

For `Library(":memory:")`, this writes 11 files named
`:memory:-before-items-multi_genre_field.bak` etc. to the current directory.
That affects any plugin test or script that uses an in-memory library. Fix:
skip the backup when the path is `:memory:` (or the database is new and has no
rows).

### 5. mbpseudo: doesn't work with mbsync; can't prefer romaji over English

Found testing `mbpseudo` with `custom_tags_only: yes` (2.14.1):

- **mbsync finds nothing.** mbsync looks up the source plugin by the album's
  `data_source`, which is "MusicBrainz" (mbpseudo even rewrites it to that on
  import). But mbpseudo's own `data_source` is derived from its class name,
  "MusicBrainzPseudoRelease", and the `musicbrainz` plugin must be disabled, so
  `get_metadata_source("MusicBrainz")` returns None and every album logs
  "Release ID ... not found". Fix: have `MusicBrainzPseudoReleasePlugin` set
  `data_source = "MusicBrainz"`. With that one-line patch, mbsync fills
  `title_transl` etc. correctly (tested on two albums).
- **No choice between translation and transliteration.** A release can have
  several Latin-script pseudo-releases, e.g. an English translation
  (language `eng`) and a romaji transliteration (language `jpn`). mbpseudo
  takes the first one listed. Feature: a `languages` preference (or prefer
  the pseudo-release whose language matches the official release's).
  Example: Heart of Air "Blue Flow" (fced703c-f4bf-47ed-9b2d-57dc8a6596e8)
  gets "Dream of Glass" where the romaji pseudo-release has "Glass no Yume".

### 6. musicbrainz: "writer" credits are ignored

See musicbrainz-writer-credits.md for the proposed `writer_as_composer` option.

## whatlastgenre

`plugin/beets/beetsplug/wlg.py` imports `beets.ui.decargs`, which is
deprecated and will be removed in beets 3.0 (line 100:
`lib.albums(decargs(args))` → `lib.albums(args)`). A one-line PR; upstream
merged the `genres` list port in March 2026, so it is still maintained.

## beets-filetote

Version 1.3.7. `path_utils.discover_artifacts()` treats a file as music only
if its extension is a key of `mediafile.TYPES`. But those keys are format
names (`mp3`, `aac`, `alac`, `asf`, `aiff`...), not extensions. filetote
patches in `m4a`, `wma` and `wave` (`_register_pluginload_handling`), but
`.mp4`, `.aif`, `.oga` and (without the audible plugin) `.m4b` tracks are
still taken for artifacts. With `extensions: .*`, a beets-imported `.mp4`
track is queued as an artifact; in move mode it is already gone, so the log
says "Artifact `04 The Blurb.mp4` no longer exists". Worse, a skipped track
gets moved into the album folder, and copy mode copies the track twice.

Fix: skip files that are items of the import task, rather than guessing
from the extension (or at least add `mp4`, `aif`, `oga`, `m4b`).
Workaround here: `filetote: exclude: extensions:` in `config.yaml`.
