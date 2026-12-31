My [beets](https://beets.io/) configuration.

## Installation

```
./setup.sh
```

This clones the needed plugin sources into `~/code/music`, then installs
`beet` as a [uv](https://docs.astral.sh/uv/) tool: a pinned beets release
from PyPI, plus editable installs of ctrpaths and the third-party plugins.

To upgrade beets, back up `config/library.db` first (new versions may migrate
the database schema), bump `beets_version` in `setup.sh`, then:

```
uv tool uninstall beets && ./setup.sh
```

## My flexible attributes

- category: Primary directory override
- subcategory: Secondary directory override
- subtitle: disambiguating string after title, in brackets
- prefix: string at beginning of filename, in brackets

For soundtracks:
- avmedia: Animation, TV, Video Games, Musicals, Movies
- franchise: Final Fantasy

For world music:
- nationality: Japanese

For holiday music:
- holiday: Halloween (a tag only; it does not affect the path)

Naming schemes:
- `A Cappella/<artist>/...`
- `Anthems/<subcategory>/...`
- `Artists/<artist>/...`
- `Children/<subcategory>/...`
- `Classical/<composer>/...`
- `Comedy/<artist>/...`
- `Covers/<title>/...` (albums: `Covers/[Various Songs]/...`; `subcategory` overrides)
- `Crap/<artist>/...`
- `Holidays/<title>/...` (albums: `Holidays/[Various Songs]/...`; `subcategory` overrides)
- `Meditation/<artist>/...`
- `Soundtracks/<franchise>/...`

See `ctrpaths` logic for full details.

## Importing

The `categorize` plugin (`beetsplug/categorize.py`) asks for the category
after you pick a match, then only for the fields that category needs (see
`categorize:` in `config.yaml`):

```
Categorize:
  Artists  A Cappella  Anthems  Children  Classical  Comedy  ...  Soundtracks
  (Tab completes; Enter = Artists; = repeats category=Soundtracks, ...)
  category [Artists]: so
  franchise [Castlevania]:
  avmedia [Video Games]:
  subcategory (optional):
  -> Soundtracks/Castlevania/(1993) Konami - Akumajo Dracula X_ Rondo of Blood Original Soundtrack
➜ [A]ccept, Redo, Leave as is?
```

- Enter accepts the suggestion in brackets, `-` leaves a field unset, and
  Tab completes values already in the library. A unique prefix picks a
  category (`so`).
- `=` repeats the previous album's answers, for a batch of similar albums.
- Franchises are suggested from `data/franchise.txt` (title :: franchise)
  and existing franchises; `avmedia` and `holiday` from other albums with
  the same franchise or category; `nationality` from the script; `composer`
  (for Classical albums) from the tracks' `composers`, or `[Various]` if they
  differ.
- `composer` is where to file the album, not a credit, so it is stored only on
  the album, and later metadata corrections do not change it.
  `beets-checkup` lists albums whose `composer` no track has.
- Fields given with `--set` are not asked for. Nothing is asked with `-q`
  or when re-importing with `-L`.

To re-categorize music already in the library, `beet categorize <query>`
asks the same questions for each matching album (or singleton, with `-s`),
with its current values as defaults. It shows the changes and the new path,
then moves the files once you accept. Switching to another category unsets
the fields the new category does not use. `-p` only shows the changes, and
`-M` changes the database without moving files. It does not write tags, so
iBroadcast does not re-upload anything.

## Import examples

```
beet import -s --set=category=Soundtracks --set=avmedia='Video Games' --set=franchise='Final Fantasy' Due-Recompense.opus
```

From YouTube, with [beets-ytimport](https://github.com/mgoltzsche/beets-ytimport):
downloads go to `~/Downloads/ytimport`, videos with chapters are split into
album tracks, and each track keeps its video ID as `yt_id`. Videos over 15
minutes without chapters are skipped (and under 1 minute); raise the limit
for long pieces such as symphonies. Album playlists from YouTube Music (IDs
starting with `OLAK5uy_`) import as one album, whatever their tracks' lengths;
other playlists import as singletons.

```
beet ytimport --set=category=Soundtracks --set=avmedia='Video Games' 'https://www.youtube.com/watch?v=PXK2dqjFSPE'
beet ytimport --url-file=urls.txt
beet ytimport OLAK5uy_lFhUH75TNO5U2sAqWQ5VsclLgz8DqqRos
beet ytimport --max-length-nochapter=3600 'https://www.youtube.com/watch?v=jv2WJMVPQi8'
```

Official uploads (art tracks, artists' own videos) are tagged from YouTube
Music and usually match on Spotify or MusicBrainz. User uploads get artist
and title from the video title ("Artist - Title", or the uploader as
artist), so expect to fix them at the import prompt (`eDit`) or import them
as-is.

## FAQ

### A track or album ended up in the wrong place. How do I fix it?

Set the fields that drive `ctrpaths`, and beets moves the files to match.
`beet categorize album:'Final Fantasy VI'` asks for them; or set them
directly:

```
beet modify -a album:'Final Fantasy VI' category=Soundtracks avmedia='Video Games' franchise='Final Fantasy'
```

Use `-a` for album-level fields (as set by `beet import --set`), or omit it to
change individual tracks. `beet modify` moves files by default (since
`import.move` is on); pass `-M` to skip that, and run `beet move <query>`
later. To preview what would move without moving anything, use
`beet move -p <query>`.

### A track has wrong metadata. How do I fix it?

- To refresh from the source it was tagged from, run `beet mbsync <query>`;
  it uses each item's `data_source` (MusicBrainz, Spotify, ...).
- To match it to a different release, run `beet import -L <query>` and pick
  (or enter the ID of) the right one. Note that this replaces the album and
  items in the library: their beets IDs change, though the `added` date and
  flexible attributes are kept.
- For one-off fixes, `beet modify <query> field=value`, or `beet edit
  <query>` to edit in a text editor.

Then `beet write <query>` to write the changes to the files' tags.

### How do I add Spotify, Discogs and other IDs to tracks already imported?

For albums tagged from MusicBrainz, `beet mbsync -W <query>` records the
album's IDs on other services (`spotify_album_id`, `discogs_album_id`...)
from MusicBrainz URL relations, via the `external_ids` option. `-W` updates
the database only, so no file mtimes change and iBroadcast doesn't
re-upload anything. For track-level IDs, use `beet cloud link <remote> <query>`,
from [beets-cloudsync](https://github.com/ctrueden/beets-cloudsync).

### How are non-ASCII names transliterated for paths?

With `asciify_paths: yes`, beets transliterates paths with `unidecode`.
Before that, ctrpaths romanizes names and titles with the
[beets-romanize](https://github.com/ctrueden/beets-romanize) plugin, which:

1. Applies the overrides in the `romanize: overrides:` section of
   `config.yaml`, which map original text to its Latin form. Use these to fix
   anything that comes out wrong, in names or titles.
2. For artist names, uses Latin names from MusicBrainz (English aliases or
   sort names): 矢井田瞳 -> `Hitomi Yaida`. These are kept in
   `config/romanize-names.json`.
3. For album and track titles, uses Latin titles from MusicBrainz
   pseudo-releases: 硝子の夢 -> `Dream of Glass` (English translation) or
   `Glass no Yume` (romaji), stored in the database as `album_transl` and
   `title_transl`. This config prefers a transliteration, then an
   English translation.
4. Maps symbols that unidecode drops or mangles to readable ASCII:
   ♥ -> `(heart)`, ☆☆ -> `(stars)`, ・ -> `.`, ℗ -> `(P)`, etc.
5. Romanizes remaining Japanese with cutlet:
   この誰もいない部屋で -> `Kono dare mo inai heya de`. Kanji are read as
   Japanese unless the item's `script`/`language` is Chinese or Korean; to
   fix a misread release, set those fields, e.g.
   `beet modify -a album:… script=Hant language=zho`.

Names and titles are looked up automatically on import. Run `beet romanize`
to look up any that are missing (e.g. after rebuilding the setup), or
`beet romanize -f <query>` to refresh. See the beets-romanize README for
details.

Preview the effect of any change with `beet move -p <query>`.
