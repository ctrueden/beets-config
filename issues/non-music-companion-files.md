Companion files (art, scans, `.lrc`, cue/log, notes) must follow the music
on `beet import` and `beet move`, and never vanish.

[beets-filetote](https://github.com/gtronset/beets-filetote) 1.3.7, the
maintained successor to copyartifacts, is installed and enabled. On a
scratch library with copies of real albums, it handled import, path-changing
`beet modify`, `beet move` and singletons correctly. Jellyfin's
`album.nfo`/`artist.nfo` are `clutter`, so beets deletes them and Jellyfin
regenerates them at the new location.

Remaining:

* Confirm on the next real import (none since November 2, 2026), then
  close this issue.
* `beet remove -d` leaves companion files behind.

The pre-filetote `beet move` of 2026-11-02 left files in 125 old folders;
they were moved by hand, logged in
`.local/move-2026-11-02-companion-files.tsv`.
