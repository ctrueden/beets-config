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

## Workarounds

* `beet import -S <mb_albumid> <dir>` limits the lookup to that ID.
* At the candidate prompt, press `I` and paste the ID (or pick the 44%
  candidate, which should be first).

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
is wrong, `E` still searches by name.

Catch: beets only takes `search_ids` session-wide
(`session.config["search_ids"]`), so the plugin would have to override
that task's `lookup_candidates`. That hack could break when beets
changes. It could be a standalone plugin or an option of `categorize`.

A cleaner upstream fix: an import option to treat a consensus embedded
ID as authoritative, or to skip text search whenever the ID match is
the best candidate, regardless of `max_rec`.
