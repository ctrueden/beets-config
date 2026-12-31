# beets-ytimport: music metadata

Treat a list of YouTube URLs as an import queue: yt-dlp downloads the
audio, metadata comes from YouTube Music or the video description, and
chapters split one video into several tracks.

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
  so they are already linked for beets-cloudsync's `ytmusic` remotes.

Tested on an art track, an official music video and an album video with
chapters.
