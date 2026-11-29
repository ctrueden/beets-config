Right now, I import music with a `beet` command line call, specifying the
appropriate custom attributes for correct file naming in the collection.

Example:

```shell
beet import --set=category=Soundtracks --set=avmedia='Video Games' --set=franchise='Vampire Survivors' Vampire\ Survivors\ The\ Original\ Soundtrack
```

But for family members who are not me, a GUI would be much more accessible.

The closest thing to a solution I've found is beets-flask, which has a
UI-driven import process. But it needs support for flexible attribute fields:
`category`, `subcategory`, `avmedia`, `franchise`, ...

And probably other things, pending testing on real-world to-be-imported music.

## Status

On the command line, the `categorize` plugin (`beetsplug/categorize.py`)
now asks for these fields during import, so they no longer need to be
remembered and passed with `--set`. A GUI could read the same
`categorize:` rules from `config.yaml`.

Still to do:

- `beet categorize <query>`: the same prompts for music already in the
  library, prefilled with the current values, showing the old and new
  paths. It must update the items too, not only the album: imports set the
  fields on both, and an item's own value wins over its album's.
- `beet categorize --check`: report inconsistencies for `beets-checkup`,
  such as Soundtracks without a franchise, `avmedia` outside Soundtracks,
  and franchise spellings that differ from `data/franchise.txt` (which
  says `Super Smash Bros.` and `Mana` where the library has
  `Super Smash Bros` and `Seiken Densetsu`).
- Presets for recurring imports, such as OC ReMix singletons
  (`subcategory=OC-ReMix`, `prefix=OCR0xxxx`).
