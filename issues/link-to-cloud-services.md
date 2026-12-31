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

`specs/cloudsync.md` plans the rest: a beets-cloudsync plugin that links
items and albums to Spotify, YouTube Music and iBroadcast (one or more
accounts each), and syncs playlists, liked songs and saved albums. It
starts with one-way upload of local playlists, for sharing. Done so far:
upload to Spotify (blocked until the Spotify app's owner has Premium) and
to ListenBrainz, which can copy playlists on to Spotify without Premium,
but drops the tracks its mapping lacks (about a fifth). Upload to YouTube
Music is written, but not yet tried on a real account.
