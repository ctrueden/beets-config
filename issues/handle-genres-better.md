Genres are stored in beets' multi-valued `genres` field (beets 2.7+) and
filled by whatlastgenre (Discogs and Last.fm; it stays, since the built-in
`lastgenre` is Last.fm only). MusicBrainz genres are off
(`musicbrainz: genres: no`), so `beet mbsync` no longer replaces them.

In November 2026, 344 items and albums were normalized to the library's
spellings (`rock` → `Rock`, `Drum and Bass` → `Drum & Bass`, junk like
`genre` and DJ website URLs dropped). That was in the database only: not
yet written to files.

Still open:

* **Multiple genres on iBroadcast.** iBroadcast reads genres from the
  uploaded file (beets-ibroadcast doesn't send them). It has a
  `genres_additional` list, but doesn't split ID3 multi-values: an MP3 with
  one ID3v2.4 `TCON` frame of four values shows as the single genre
  `Rock/Alternative/Alternative Rock/Grunge` (tested 2026-11-02). Most of
  the 842 tracks that do have `genres_additional` are Ogg Vorbis or M4A.
  Next: test one Ogg file with several `GENRE` fields. Note that writing
  genres to files changes mtimes, so `beet ib-upload` re-uploads them.
* **Questionable genres:** `Misc`/`Miscellaneous`, `canadian`,
  `Popular music`, and OC ReMix's franchise names as genres (`God of War`).

Per-genre usertags (`g-*`) for iBroadcast were tried and dropped: they
cluttered the curated tags, and are removed both locally and on iBroadcast.
`.local/genres-ok.txt` is an old list of genres judged worth tagging.
