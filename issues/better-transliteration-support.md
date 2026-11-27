Romanization of paths and tags is solved by
[beets-romanize](https://github.com/ctrueden/beets-romanize): MusicBrainz
names and pseudo-release titles, cutlet for the rest of the Japanese text,
overrides in `config.yaml`, and tag mode (`romanize: tags: yes`, about 9,700
files written in November 2026). The README FAQ explains how it works.

Still open:

* Kanji-only text in a Chinese release with no Chinese `script`/`language`
  metadata is misread as Japanese. In tags, kanji that UniDic doesn't know
  are kept as they are, which catches most such text, but paths still get
  unidecode's Mandarin readings for them. Workaround: set `script` and
  `language` on the album (see the README).
* About 60 names with no MusicBrainz entry or relationship still come from
  cutlet, in Japanese order (`Kami Takaji Mi` for 上高治巳). They need
  overrides by someone who knows their readings.

`.local/languages/` has track titles from the library grouped by script,
handy as test input.
