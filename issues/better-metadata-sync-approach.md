`beet mbsync` refreshes an item from the one source it was tagged from (its
`data_source`), and `beet import -L` re-matches it. I want to sync *more
generally*: pull metadata from *all* linked sources (see
link-to-cloud-services.md) and merge it.

* How do we mark a field as manually overridden, so that syncs stop
  overwriting it? beets has no general mechanism. (Genres were the worst
  case; that one is solved by turning off MusicBrainz genres. See
  handle-genres-better.md.)
* When sources disagree, which one wins? Prompt, then remember the choice
  for that track?

Note: `beet import -L` removes the old album and items and adds new ones,
so their beets IDs change (by design). The `added` date and flexible
attributes carry over, and paths are unaffected, but anything that
remembers beets IDs (e.g. Beetle URLs) goes stale.
