When I import a partial album whose files are already tagged by Picard with a
MusicBrainz release ID, beets shows a list of weak candidates (none above
44%) instead of offering to apply the release the files already name.

Example: `~/tagged/Soundtracks/Motoi Sakuraba/Tales of Berseria Original
SoundTrack` has 22 of the 97 tracks. All 22 files carry the same
`mb_albumid` (`bf8f3b69-cecb-4522-a4a6-962996e02059`, a pseudo-release).

## Why it happens

* beets does look up the embedded ID first (`match_by_id` in
  `beets/autotag/match.py`) and finds the right release.
* But that candidate scores 44.0% (distance 0.56). Nearly all of the
  penalty is `missing_tracks`: 75 missing tracks × weight 0.9. The 22
  tracks themselves match well. A small `data_source` penalty also
  applies, because Picard-tagged files have no `data_source`.
* `tag_album` returns the ID match on its own only if its recommendation
  is "strong". The default `match: max_rec: missing_tracks: medium` rules
  that out for every partial album. So the text-search candidates are
  added, they score close to it, and with no clear gap between the top
  candidates (`rec_gap_thresh`) beets shows the whole list instead of an
  "Apply?" prompt.

## Singletons

The same thing happens with `beet import -s`, for a different reason.

Example: `~/tagged/Covers/Various Artists/Forces' Sweethearts_ 23 Songs
From the Heart-Throbs of Word War II (Mono Recordings, 1939-1944)/18 Anne
Shelton - Lili Marlene.mp3`, the only track of its album in the folder.

* In singleton mode beets ignores `mb_albumid`. `tag_item` looks up only
  the embedded recording ID (`mb_trackid`, here
  `3b0ba15c-d34f-4e1c-b05a-851cc3269b1e`), then adds text-search
  candidates from every metadata source.
* The ID match scored only 73.8% (≠ title, artist, data source), because
  MusicBrainz titles the recording "Lilli Marlene (englisch) ℗ 1944" and
  credits "Anne Shelton, Stanley Black & His Orchestra". There is no
  `missing_tracks` penalty here. The text and data-source differences are
  enough to keep it below "strong", so beets lists 15 candidates.
* To tell the ID match apart from the others: it is the only candidate
  without `id` among its differences. beets adds that penalty to any
  candidate whose recording ID differs from `mb_trackid`.
* Pitfall: in ID3 files, Picard writes the recording ID to a `UFID` frame,
  which `mediainfo` does not show. `mediainfo` does show "MusicBrainz
  Release Track Id" (`mb_releasetrackid`), but that ID is a different
  thing. Pasting it at the `I` prompt gives "No matching recordings found".
  Get the recording ID with `beet info -f '$mb_trackid' <file>`.

## Workarounds

* `beet import -S <mb_albumid> <dir>` limits the lookup to that ID. For a
  singleton, `beet import -s -S <mb_trackid> <file>` does the same.
* At the candidate prompt, press `I` and paste the ID (or pick the ID-match
  candidate: for an album, the 44% one, which should be first; for a
  singleton, the one without an `id` difference).

## Possible fixes

### Lower `match: distance_weights: missing_tracks`

The same album's similarity under other weights:

| `missing_tracks` | similarity |
|---|---|
| 0.9 (default) | 44.0% |
| 0.3 | 68.3% |
| 0.1 | 83.7% |
| 0.0 | 94.4% |

At 0.1, the score reaches "medium" (distance ≤ `medium_rec_thresh`, 0.25),
so beets offers to apply the top match. But the weight applies to every
import. It is what tells the 12-track album from the 24-track deluxe
edition when I have 12 tracks and no ID, so lowering it globally seems
risky.

### A plugin that trusts a consensus ID (preferred)

On `import_task_start` (sent just before `lookup_candidates` in
`beets/importer/stages.py`), if every item in the task shares one
`mb_albumid`, limit that task's lookup to that ID, as if `-S` had been
passed. That gives a single candidate, so beets offers "Apply" on it.
Albums with no ID, or with mixed IDs, are unaffected. If the embedded ID
is wrong, `E` still searches by name. For a singleton task, do the same
with the item's `mb_trackid` (`tag_item` takes `search_ids` too).

Catch: beets only takes `search_ids` session-wide
(`session.config["search_ids"]`), so the plugin would have to override
that task's `lookup_candidates`. That hack could break when beets
changes. It could be a standalone plugin or an option of `categorize`.

A cleaner upstream fix: an import option to treat a consensus embedded
ID as authoritative, or to skip text search whenever the ID match is
the best candidate, regardless of `max_rec`.
