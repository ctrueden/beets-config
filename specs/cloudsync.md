# beets-cloudsync: implementation plan

Keep the beets library in sync with cloud music services: link library
items to their remote counterparts, sync playlists (including liked songs)
both ways, and mark library albums as saved on each service. A companion
effort extends beets-ytimport to treat YouTube URLs as an import queue.

Motivating issue: `issues/link-to-cloud-services.md`.

## Use cases

1. **Import from YouTube.** A list of URLs is an import queue. yt-dlp
   downloads the audio; metadata comes from the video description and
   thumbnail; chapters (or a timestamped tracklist in the description)
   split one video into several tracks.
2. **Share playlists.** Upload a local playlist to Spotify, YouTube Music
   or iBroadcast, for myself or for a family member's account.
3. **Reconstruct playlists.** Download a remote playlist to a local M3U.
   Tracks not in the library become placeholders that keep their remote
   identity, and resolve to local paths once imported.
4. **Liked songs and saved albums.** Keep one local "liked" playlist in
   sync with Spotify Liked Songs, YouTube Music likes and iBroadcast
   Thumbs Up; mark library albums as saved on each service.

## Non-goals

- Amazon Music sync. Its Web API is invite-only, and scraping is out.
  Amazon gets a CSV export for manual import with tools like TuneMyMusic.
- Downloading audio from Spotify or any other catalog service.
- Replacing beets-ibroadcast's upload side. Uploading files is specific
  to iBroadcast and stays there.

## Architecture

Three layers with separate jobs:

1. **Acquisition** (beets-ytimport, extended upstream): gets audio into
   the library. Knows nothing about sync.
2. **Linking** (beets-cloudsync core): attaches remote IDs to items and
   albums, by ISRC or fuzzy match, and reports coverage.
3. **Sync** (beets-cloudsync core + adapters): one three-way playlist
   merge engine and one saved-albums engine, talking to services only
   through an adapter interface.

### Packaging

- New repo `ctrueden/beets-cloudsync` at `~/code/music/beets-cloudsync`:
  uv, `src/` layout, pytest, Unlicense (matching beets-ibroadcast).
- One beets plugin, `cloudsync`, with one command, `beet cloud`.
- Service adapters register through the `beets_cloudsync.adapters` entry
  point group. Built-in adapters ship in the package with optional extras:
  `beets-cloudsync[spotify]` (spotipy), `beets-cloudsync[ytmusic]`
  (ytmusicapi).
- beets-ibroadcast later depends on the core and registers its own adapter
  (phase 4). It keeps its `ib-upload` and `ib-playlist` commands.

## Concepts

### Services and remotes

A **service** is a kind of cloud backend (`spotify`, `ytmusic`,
`ibroadcast`). A **remote** is one linked account on a service, named
like a git remote.

- Remote names are `<service>` or `<service>-<account>`:
  `spotify-curtis`, `spotify-kim`, `ibroadcast-curtis`. The service is
  inferred from the prefix, so `service:` is only needed for an unusual
  name.
- Commands take a remote name. A bare service name also works when
  exactly one remote uses that service; otherwise the command fails and
  lists the candidates. `all` means every remote, so no remote may be
  named `all`.

### Catalog services vs. locker services

- **Catalog** services (Spotify, YouTube Music) have global track IDs: a
  Spotify track ID is the same for every account. Linking is done once per
  service and shared by all its remotes.
- **Locker** services (iBroadcast) store the user's own uploads, so track
  IDs belong to one account. Each remote needs its own ID field.

An adapter declares which kind it is. The core names fields accordingly
(see below).

## Data model

### Flexible attributes (in the beets DB)

| Field | Level | Scope | Source |
|---|---|---|---|
| `spotify_track_id` | item | service | Existing beets convention (spotify plugin) |
| `spotify_album_id` | album | service | Existing (spotify plugin, MusicBrainz `external_ids`) |
| `ytmusic_track_id` | item | service | New: linked YouTube video ID |
| `yt_id` | item | service | Existing beets-ytimport field: the video it was downloaded from |
| `ytmusic_album_id` | album | service | New: YouTube Music browse ID |
| `ib_trackid` etc. | item | remote | Existing beets-ibroadcast fields |

- Account-scoped fields get the account as a suffix: `ib_trackid_kim`
  for `ibroadcast-kim`. The per-remote `field_suffix` option overrides
  the suffix, and `field_suffix: ""` keeps the existing unsuffixed names
  for `ibroadcast-curtis`.
- YouTube Music has two video IDs for many songs: the "art track" (audio,
  from a Topic channel) and the official music video. Either may be linked,
  whichever is closer in length. Links go in `ytmusic_track_id`, so they
  never overwrite `yt_id`, which is the fallback, except for tracks split
  from one video (`yt_split`), which all share its ID.
- IDs live in the DB only by default. Writing them to file tags changes
  mtimes, and `beet ib-upload` then re-uploads the tracks and loses their
  play history. Tag writing is an opt-in option, `write_tags: no`.

### Sidecar state (under `~/.config/beets/cloudsync/`)

One directory per remote, plus files shared per service:

```
cloudsync/
  spotify/                # per service (catalog)
    nomatch.json          # "searched, no match" cache, with timestamps
  spotify-curtis/         # per remote
    tokens.json
    playlists.json        # remote playlist ID + last-synced snapshot
    albums.json           # last-synced saved-albums snapshot
  placeholders.json       # remote URL -> artist, title, duration, ISRC, other IDs
```

All of this is gitignored live state, like `ibroadcast-playlists.json`.

## Configuration

```yaml
cloudsync:
  playlist_dir: /quark/music/Playlists   # defaults to playlist: playlist_dir
  write_tags: no
  remotes:
    spotify-curtis:
      liked: Liked.m3u
      library: ""             # album query to save; "" = all, none = off
      playlists: all          # or a list of names
    spotify-kim:
      liked: none
      library: none
      playlists: [Road Trip]  # secondary remotes default to [] (opt-in)
    ytmusic-curtis:
      liked: Liked.m3u
      disliked: Disliked.m3u
      library: ""
      playlists: all
    ibroadcast-curtis:
      field_suffix: ""        # keep ib_trackid etc.
      liked: Liked.m3u        # Thumbs Up
      disliked: Disliked.m3u  # Thumbs Down
      playlists: all
```

- `playlists:` defaults to `all` for a service's first remote and `[]`
  for any further ones, so a first sync never pushes everything to
  someone else's account.
- Credentials (Spotify client ID and secret, Google OAuth client) go
  under service keys, e.g. `cloudsync: spotify: client_id:`, shared by
  all remotes of that service. Each remote authorizes separately.

## Commands

| Command                                                                          | Does                                                         |
|----------------------------------------------------------------------------------|--------------------------------------------------------------|
| `beet cloud remotes`                                                             | List remotes, their service, and whether they are authorized |
| `beet cloud auth <remote>`                                                       | Run the OAuth flow and save tokens                           |
| `beet cloud link <remote> [query]`                                               | Find remote IDs for matching items and albums                |
| `beet cloud coverage <remote...> [-l playlist...]`                               | Per playlist, how many tracks each remote can hold           |
| `beet cloud pl <remote> [--upload\|--download\|--sync] [--delete] [playlist...]` | Sync playlists, including liked and disliked                 |
| `beet cloud lib <remote> [--upload\|--download] [--delete] [album query]`        | Sync saved albums                                            |
| `beet cloud export --csv [playlist...]`                                          | Write playlists as artist/title/album/ISRC CSV               |

All commands that change anything take `-p`/`--pretend`. Deletions on
either side are opt-in with `--delete`, as in `ib-playlist`.

## Linking and matching

Order of attempts, per item:

1. Existing field value: done.
2. ISRC, when the item has `isrc` and the service supports ISRC search
   (Spotify: `isrc:` query). An exact hit is accepted silently.
3. Album context: when the album has a remote album ID (e.g.
   `spotify_album_id` from MusicBrainz `external_ids`), fetch that album's
   tracklist once and match by disc, track number and title. Cheap and
   accurate for whole albums.
4. Fuzzy search on artist, title and duration. Above a high threshold,
   accept; in a middle band, prompt like the beets import UI (accept,
   skip, enter an ID or URL); below it, record in `nomatch.json`.

`link` skips items in `nomatch.json` unless `--redo` is given, or the
entry is older than a configurable age.

Album linking (`spotify_album_id`, `ytmusic_album_id`) uses the same
order with album-level fields (barcode, then artist and album title plus
track count).

## Playlist sync engine

Extracted from beets-ibroadcast's `PlaylistSyncManager`, which already
does the hard parts: M3U discovery, three-way merge against a stored
snapshot, conflict markers written into the M3U for manual resolution,
pretend mode and opt-in deletions.

Generalizing it:

- **Merge space.** The merge runs on remote track IDs, as it does now.
  Each M3U entry maps to a remote ID through the remote's ID field, or is
  a placeholder that already is one.
- **Local-only entries.** Local tracks with no link on this remote can't
  be uploaded. The engine keeps them in the M3U, pinned after the
  neighbor they follow, so a download never drops them. `pl` reports how
  many entries it skipped and suggests `beet cloud link`.
- **Placeholders.** A remote track missing from the library is written
  as its URL, with an `#EXTINF` line for display:

  ```
  #EXTINF:241,Some Artist - Missing Song
  https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC
  ```

  The beets `playlist:` query ignores such lines, and players skip or
  stream them. `placeholders.json` keeps the metadata, so a placeholder
  from Spotify can still be matched on YouTube Music. After the song is
  imported and linked, the next sync replaces the URL with the local
  path. `beet cloud pl --wanted` prints all placeholders as a list of
  missing songs.
- **Special collections.** Liked and disliked songs are ordinary local
  playlists, mapped by config to each remote's special collection. The
  adapter exposes them as playlists with fixed IDs (`@liked`,
  `@disliked`) and the engine treats them like any other playlist, except
  that they are never created or deleted remotely and their order is
  ignored.
- **Per-remote state.** Snapshots are keyed by remote, so syncing
  `spotify-kim` never disturbs the state for `spotify-curtis`.

## Adapter interface

```python
class Adapter(Protocol):
    service: str                 # "spotify"
    scope: Literal["catalog", "locker"]
    capabilities: set[str]       # {"playlists", "liked", "disliked", "albums", "isrc"}
    item_field: str              # "spotify_track_id"; suffixed for lockers
    album_field: str | None

    def __init__(self, remote: str, config, state_dir: Path): ...
    def authorize(self) -> None: ...

    # Playlists, including "@liked" and "@disliked".
    def list_playlists(self) -> list[RemotePlaylist]: ...
    def get_tracks(self, playlist_id: str) -> list[str]: ...
    def create_playlist(self, name: str, public: bool) -> str: ...
    def set_tracks(self, playlist_id: str, track_ids: list[str]) -> None: ...
    def delete_playlist(self, playlist_id: str) -> None: ...

    # Saved albums.
    def get_saved_albums(self) -> set[str]: ...
    def save_albums(self, album_ids: list[str]) -> None: ...
    def unsave_albums(self, album_ids: list[str]) -> None: ...

    # Linking.
    def lookup_isrc(self, isrc: str) -> list[RemoteTrack]: ...
    def search_track(self, artist, title, album, duration) -> list[RemoteTrack]: ...
    def album_tracks(self, album_id: str) -> list[RemoteTrack]: ...
    def track_url(self, track_id: str) -> str: ...
    def parse_url(self, url: str) -> str | None: ...
```

- `set_tracks` replaces the whole list; adapters turn that into the
  service's add/remove/reorder calls and handle batching (Spotify: 100
  tracks per request).
- Methods for capabilities an adapter lacks raise `Unsupported`, and
  commands skip that part with a notice.

## Per-service notes

### Spotify (`spotify`)

- spotipy, authorization-code flow with PKCE, one token file per remote.
- Scopes: `playlist-read-private`, `playlist-modify-private`,
  `playlist-modify-public`, `user-library-read`, `user-library-modify`.
- Since February 2026, a development-mode app works only while its
  owner has Premium (every call is refused with HTTP 403 otherwise), and
  allows 5 users, each listed under User Management. Playlist contents
  moved to `/playlists/{id}/items`, playlists are created with `POST
  /me/playlists`, the several-tracks and several-albums endpoints are
  gone, and search returns at most 10 results. `external_ids` (ISRC, UPC)
  were removed, then restored in March; the `isrc:` search filter works.
  spotipy 2.26 follows these changes.
- Redirect URIs must be HTTPS or a loopback IP: we use
  `http://127.0.0.1:8888/callback`. On a headless machine `auth` prints
  the URL and asks for the address the browser lands on.
- Refresh tokens expire after 6 months (Spotify, June 2026), so each
  remote needs `auth` again twice a year.
- The beets spotify plugin is unaffected by the Premium rule: it reads
  the catalog with the client-credentials flow, through an app the beets
  project registered and every beets user shares. That cannot touch
  playlists, but could do our linking (an opt-in setting, since it shares
  that app's rate limit with all beets users).
- No thumbs down in the API.

### ListenBrainz (`listenbrainz`)

- Playlists are lists of MusicBrainz recordings, so items need no
  linking: `mb_trackid` is the ID, when it is a real MBID (Discogs and
  Spotify items keep their own IDs there). The user token, from the
  ListenBrainz settings page, is the only credential. At most one call a
  second.
- No "replace tracks" call: `set_tracks` deletes all items, then adds
  them, 100 per call.
- `POST /1/playlist/{mbid}/export/spotify` (also `apple_music`,
  `soundcloud`) copies a playlist through the account linked in
  ListenBrainz's settings, with ListenBrainz's own Spotify app, so it
  works without Premium. Two limits, from the listenbrainz-server and
  troi sources (December 2026):
  - troi finds Spotify tracks only by recording MBID, through
    `labs.api.listenbrainz.org/spotify-id-from-mbid`, and drops the rest;
    other identifiers in the JSPF are ignored. Asking that lookup first
    predicts the drops: 21% of 1,197 playlist tracks (December 2026),
    many of them well known ("Moves Like Jagger"). Swapping in the
    canonical recording of the same artist and title (`acr-lookup`)
    recovered only 8 of 256, so cloudsync does not do it.
  - Each export creates a new Spotify playlist; the server never passes
    troi the earlier one to update. So a Spotify link shared from an
    export goes stale at the next export.

### YouTube Music (`ytmusic`)

- ytmusicapi, which is unofficial but maintained, and already used by
  beets-ytimport. The official Data API's quota (about 200 playlist
  inserts a day) rules it out.
- Sign-in is with request headers copied from a browser. YouTube Music has
  refused OAuth tokens since August 2025, and ytmusicapi's planned
  replacement cannot create playlists (sigma67/ytmusicapi#813, December
  2026). Google may tie the cookie to the browser's public IP address
  (#962), so copy it from a browser on the server's network.
- Searching needs no account, so linking and previews work signed out.
- `set_tracks` adds the new tracks, then removes the old ones, so a failure
  in between never leaves a shared playlist empty.
- Matching, on a random 150 of the playlist tracks (December 2026): 85%
  automatic, 4% to confirm, 11% not found, mostly OC ReMixes and
  soundtracks. Other users' uploads are not searched, though they are
  where most of those would be.
- Liked: `get_liked_songs` and `rate_song`. Disliked: `rate_song(...,
  "DISLIKE")`; check whether disliked songs can be listed.
- Saved albums: an album is a playlist; liking it adds it to the library.
- No ISRC search. Linking relies on album context and fuzzy search.

### iBroadcast (`ibroadcast`, in beets-ibroadcast)

- Locker scope: IDs are per remote.
- Thumbs Up is a system playlist, and tracks, albums and artists all
  have a `rating` field. Find out whether Thumbs Up is derived from
  `rating` (so the adapter must set ratings) or can be edited directly,
  and how Thumbs Down is represented.
- Album ratings may be iBroadcast's version of saved albums; decide
  after that check.

### Amazon Music

- `beet cloud export --csv`, for manual import with a third-party tool.
  The adapter interface leaves room for a real adapter if Amazon opens
  its API.

## YouTube import (beets-ytimport contributions)

beets-ytimport already downloads arbitrary URLs and URL files with yt-dlp,
splits chapters into tracks, groups split tracks as albums, skips known
URLs, records `yt_id`, and syncs YouTube Music likes. `--set` values
(`category`, `franchise`, ...) reach the imported items.

Done (November 2026), on the `music-metadata` branch of
`~/code/music/beets-ytimport`, not yet offered upstream:

- Artist, title, album and release date come from YouTube Music (or
  yt-dlp's parse of the art-track description) for art tracks and
  official videos, so the autotagger finds the right release. Before, the
  channel name was the artist, and the upload date the year.
- Art tracks get YouTube Music's square album art at full size (1400px),
  not the padded 16:9 video thumbnail.
- No more junk `genre` ("Music") or `language` ("eng") tags, and dates
  are no longer misread as years like 20011031.
- Album playlists (`OLAK5uy_...`) import as an album, with track numbers
  and the album's own artist, not as singletons (December 2026).

Not needed: YouTube and yt-dlp already turn timestamped description
tracklists into chapters (every such video in a sample of 50 had them).

Still open:

- Album videos from user uploads: artist and album come from parsing the
  video title, which can't tell "Artist - Album" from "Album - Artist"
  (OC ReMix uses the latter). Fix those at the import prompt.
- Offer the branch upstream (needs a fork under ctrueden). If upstream is
  unresponsive, keep the fork. Either way, imported tracks carry `yt_id`,
  so they are already linked for `ytmusic` remotes.

## Phases

Each phase ends usable on its own. The first goal is sharing: a public
playlist on one's own account can be shared with anyone, so one remote per
service is enough until phase 5. Linking is driven by playlists (about
1,260 distinct tracks across 83 M3Us in December 2026), not the whole
library (59,000 items).

1. **YouTube import.** The ytimport contributions above. Mostly done;
   tested on an art track, an official music video and an album video
   with chapters.
2. **ISRC backfill.** Only 4% of items had an `isrc` in the DB (December
   2026), though 97% have a MusicBrainz recording ID. `bin/backfill-isrc`
   fills it in from file tags, then MusicBrainz, DB only (no file writes),
   starting with playlist tracks.
3. **Core and Spotify upload.** Done (December 2026), but Spotify refuses
   every call until the app's owner has Premium (see Per-service notes).
   - Scaffold beets-cloudsync: plugin, config, remote resolution, state
     directory, entry point loading.
   - Spotify adapter: auth, linking (ISRC, album context, fuzzy),
     playlist create and replace.
   - Commands: `remotes`, `auth`, `link`, `coverage`, and `pl --upload`
     as a one-way push that replaces the remote playlist's tracks and
     prints its share URL. Unlinked tracks are skipped and reported.
   - `link` accepts `-l playlist`, and `pl --upload` links the playlist's
     unlinked tracks first.
   - ListenBrainz adapter (done): `pl listenbrainz --upload --export
     spotify` reaches Spotify without Premium, minus the tracks
     ListenBrainz cannot map, which it lists. `export --jspf` writes JSPF
     files for the ListenBrainz website.
4. **YouTube Music upload.** Written and tested against a fake service,
   with live searches (December 2026). Uploading is still to be tried on a
   real account.
5. **Two-way sync.**
   - Port the merge engine from beets-ibroadcast, with placeholders,
     local-only entries and special collections. Test it against an
     in-memory fake adapter: this is where most of the tests go.
   - `pl --download` and `--sync`, liked songs, `lib` (saved albums).
   - Secondary remotes (a family account), tried on small test
     playlists before real ones.
6. **iBroadcast on the core.** Answer the Thumbs Up question, then
   replace `PlaylistSyncManager` with the shared engine and an
   iBroadcast adapter. Migrate `ibroadcast-tokens.json` and
   `ibroadcast-playlists.json` into `cloudsync/ibroadcast-curtis/`.
   `ib-playlist` stays as an alias for `beet cloud pl ibroadcast-curtis`.
7. **Export.** `beet cloud export --csv` for Amazon Music and anything
   else without an API.

Linking only stores remote IDs. Pulling metadata from linked sources and
merging it is a separate, later effort
(`issues/better-metadata-sync-approach.md`).

## Open questions

- Should `link` run automatically on import (an `auto` option, as in
  beets-ibroadcast) or stay manual? Linking is rate-limited and sometimes
  interactive, so manual is the safer default.
- Do placeholder URLs break any consumer of `/quark/music/Playlists`?
  Check Jellyfin's M3U handling and Beetle.
- Can the ListenBrainz MBID-to-Spotify mapping be improved from our side
  (say, by adding Spotify links to MusicBrainz releases), or only by
  MetaBrainz? Ask on the MetaBrainz forums, with the list of misses.
- JSPF as the format for reconstructed playlists: an XSPF track may hold
  several identifiers and locations (a `file://` path, the MusicBrainz
  recording, the Spotify track, the YouTube video), which is what the
  M3U placeholders plus `placeholders.json` approximate. M3U stays the
  source of truth, since Jellyfin and beets' `playlist:` query read it.
- Should the playlist engine live in beets-cloudsync, or in a small
  library both plugins depend on? Starting inside beets-cloudsync is
  simpler; split it out only if it gets in the way.
