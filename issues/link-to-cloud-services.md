I want each item linked to its counterparts on cloud services (Spotify,
YouTube Music, iBroadcast...), so I can assemble shareable playlists on
whichever service has most of a local playlist's tracks, and pull extra
metadata from them.

beets tags an item from one source only. Spotify-sourced items even store
Spotify IDs in the `mb_*` fields (beets' design), though the spotify plugin
also records them as `spotify_album_id`, `spotify_artist_id` and
`spotify_track_id`. Background: beetbox/beets#4220 and #4708.

What exists now (beets 2.14):

* The musicbrainz plugin's `external_ids` option (enabled) records an
  album's Spotify, Discogs, Bandcamp, Deezer, Beatport and Tidal IDs from
  MusicBrainz URL relations, as `spotify_album_id` etc. Album level only,
  and only for albums tagged from MusicBrainz; existing albums get them on
  their next `beet mbsync`.
* `beet mbsync` refreshes each item from its own `data_source`.
* Tracks imported with `beet ytimport` keep their YouTube video ID as
  `yt_id`.
* Nothing records track-level IDs from several sources, or links items
  that aren't on MusicBrainz.
* ISRCs, the exact way to find a track on Spotify, were missing from 96%
  of items in the DB. `bin/backfill-isrc` fills them in from file tags
  and MusicBrainz without writing files.

The rest is the job of beets-cloudsync (`beet cloud`), which links items
and albums, uploads playlists, and will sync them both ways. How it works,
what is planned, and notes on each service's API are in its
`docs/design.md` (`~/code/music/beets-cloudsync`). Here is only what
concerns this library.

The first goal is sharing: a public playlist on my own account can be
shared with anyone, so one remote per service is enough for now. Linking is
driven by playlists (about 1,260 distinct tracks across 83 M3Us in December
2026), not the whole library (59,000 items).

Status of my remotes (December 2026):

* `listenbrainz`: works, and can copy playlists on to Spotify without
  Premium, but drops the tracks its mapping lacks (about a fifth).
* `spotify-curtis`: blocked until the Spotify app's owner has Premium.
* `ytmusic`: uploading is not yet tried on a real account.

Still to do here:

* Finish the ISRC backfill, starting with playlist tracks. The script is to
  become a beets-cloudsync subcommand; delete `bin/backfill-isrc` then.
* Before two-way sync, check that placeholder URLs in M3Us don't break any
  consumer of `/quark/music/Playlists`: Jellyfin and Beetle.
* Try secondary remotes (a family account) on small test playlists before
  real ones.
* When beets-ibroadcast moves onto the cloudsync core, name the remote
  `ibroadcast-curtis` with `field_suffix: ""`, to keep `ib_trackid` etc., and
  migrate `ibroadcast-tokens.json` and `ibroadcast-playlists.json` into
  `config/cloudsync/ibroadcast-curtis/`.
