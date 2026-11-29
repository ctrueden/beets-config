"""Prompt for the flexible attributes that decide where music goes.

On import, asks for a category (a flexible attribute, `category` by
default), then only for the follow-up fields that category needs, with
suggested values and tab completion. Everything specific to a library lives
in the plugin's config:

    categorize:
      field: category          # the attribute that picks the rule
      unset: Artists           # the choice that leaves the field unset
      datadir: ../data         # mapping files; relative to the config dir
      categories:              # category -> fields to ask for, in order
        Artists: {optional: [nationality]}
        Soundtracks: {required: [franchise, avmedia], optional: [subcategory]}
        Comedy: {}
      fields:
        franchise:
          match: album         # look the album title up in franchise.txt
        avmedia:               # most common value for the same franchise,
          like: [franchise, category]  # else for the same category
        nationality:
          from: script         # map another field's value (a missing
          map: {Jpan: Japanese, Kore: Korean}  # script is guessed)

A mapping file is named after the field it suggests (`franchise.txt`), with
one `text :: value` entry per line. A title matches an entry when it
contains the entry's text as whole words, ignoring case, punctuation and
accents; the longest match wins. Values already in the library count as
entries too.
"""

import os
import re
from collections import Counter
from contextlib import contextmanager

from unidecode import unidecode

from beets import config, ui
from beets.importer import Action
from beets.library import Album, Item
from beets.plugins import BeetsPlugin
from beets.util import displayable_path

try:
    from beetsplug.romanize import text as romanize_text
except ImportError:
    romanize_text = None

REPEAT = '='
MIN_MATCH = 4
PREVIEW_ID = -1
SKIP = '-'


class CategorizePlugin(BeetsPlugin):
    def __init__(self):
        super().__init__()
        self.config.add({
            'field': 'category',
            'unset': '(none)',
            'datadir': None,
            'categories': {},
            'fields': {},
        })
        self._last = None
        self._mappings = {}
        self.lib = None
        self.early_import_stages = [self.import_stage]
        self.register_listener('import_begin', self.import_begin)
        self.register_listener('import_task_choice', self.task_choice)

    # -- Configuration --

    @property
    def field(self):
        return self.config['field'].as_str()

    @property
    def unset(self):
        return self.config['unset'].as_str()

    def categories(self):
        return list(self.config['categories'].keys())

    def rule(self, category):
        """The (field, required) pairs to ask for, given a category."""
        if category not in self.config['categories'].keys():
            return []
        view = self.config['categories'][category]
        rule = []
        for key, required in (('required', True), ('optional', False)):
            if view[key].exists():
                rule += [(f, required) for f in view[key].as_str_seq()]
        return rule

    def field_config(self, name):
        view = self.config['fields'][name]
        return view.get(dict) if view.exists() else {}

    def mapping(self, name):
        """Normalized text -> value from the field's mapping file, if any."""
        if name not in self._mappings:
            self._mappings[name] = _read_mapping(self._mapping_path(name))
        return self._mappings[name]

    def _mapping_path(self, name):
        cfg = self.field_config(name)
        path = cfg.get('file')
        datadir = self.config['datadir'].get()
        if not path:
            if not datadir:
                return None
            path = os.path.join(datadir, f'{name}.txt')
        path = os.path.expanduser(path)
        if not os.path.isabs(path):
            # Note: Resolve symlinks first, so that a symlinked config dir
            # (like ~/.config/beets -> repo/config) finds the repo's data.
            path = os.path.join(os.path.realpath(config.config_dir()), path)
        return os.path.normpath(path)

    # -- Import hooks --

    def import_begin(self, session):
        self.lib = session.lib

    def task_choice(self, session, task):
        # Note: This event fires in the stage that talks to the user, so
        # prompting here cannot interleave with beets' own prompts.
        if self._should_ask(session, task):
            task.categorize_values = self.ask(session, task)

    def import_stage(self, session, task):
        if (not session.config['autotag'].get(bool)
                and self._should_ask(session, task)):
            # Note: Without autotagging, no stage talks to the user, so
            # this stage is the only one prompting.
            task.categorize_values = self.ask(session, task)
        values = getattr(task, 'categorize_values', None)
        if not values:
            return
        if task.is_album:
            objs = [task.album] + list(task.imported_items())
        else:
            objs = [task.item]
        for obj in objs:
            obj.update(values)
            obj.store()

    def _should_ask(self, session, task):
        if not self.categories() or task.skip:
            return False
        # Note: A query means re-importing music already in the library.
        if session.config['quiet'].get(bool) or session.query is not None:
            return False
        return task.choice_flag in (Action.APPLY, Action.ASIS, Action.RETAG)

    # -- Prompting --

    def ask(self, session, task):
        """Ask for values for the task; return the fields to set."""
        given = {k: str(v.get()) for k, v in
                 config['import']['set_fields'].items()}
        if self.field in given:
            needed = [name for name, required in self.rule(given[self.field])
                      if required and name not in given]
            if not needed:
                return {}
        while True:
            values = self._ask_values(session, task, given)
            dest = self.preview(session, task, {**given, **values})
            if dest:
                ui.print_(f'  -> {dest}')
            if not values:
                return {}  # Nothing changes, so there is nothing to confirm.
            choice = ui.input_options(('Accept', 'Redo', 'Leave as is'),
                                      default='a')
            if choice == 'a':
                self._last = values
                return values
            if choice == 'l':
                return {}

    def _ask_values(self, session, task, given):
        obj = self._sample_item(session, task)
        ui.print_('Categorize:')
        if self.field in given:
            category = given[self.field]
            asked_category = False
        else:
            category = self._ask_category()
            if category is REPEAT:
                return {k: v for k, v in self._last.items() if k not in given}
            asked_category = True

        values = {}
        if asked_category and category != self.unset:
            values[self.field] = category
        for name, required in self.rule(category):
            if name in given or (not asked_category and not required):
                continue
            known = {**given, **values}
            suggestion = self.suggest(name, obj, known)
            value = self._ask_field(name, required, suggestion)
            if value:
                values[name] = value
        return values

    def _ask_category(self):
        categories = self.categories()
        if self.unset not in categories:
            categories = [self.unset] + categories
        ui.print_('  ' + '  '.join(categories))
        hints = ['Tab completes', f'Enter = {self.unset}']
        if self._last:
            last = ', '.join(f'{k}={v}' for k, v in self._last.items())
            hints.append(f'{REPEAT} repeats {last}')
        ui.print_(f'  ({"; ".join(hints)})')
        while True:
            with _completion(categories):
                answer = ui.input_(f'  {self.field} [{self.unset}]:').strip()
            if not answer:
                return self.unset
            if answer == REPEAT and self._last:
                return REPEAT
            matches = _prefix_matches(answer, categories)
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                ui.print_(f'  Ambiguous: {", ".join(matches)}')
                continue
            if ui.input_yn(f'  New {self.field} "{answer}"? (y/n)'):
                return answer

    def _ask_field(self, name, required, suggestion):
        options = self.completions(name)
        if suggestion:
            prompt = f'  {name} [{suggestion}]:'
        elif required:
            prompt = f'  {name}:'
        else:
            prompt = f'  {name} (optional):'
        while True:
            with _completion(options):
                answer = ui.input_(prompt).strip()
            if answer == SKIP:
                return None
            if not answer:
                if suggestion or not required:
                    return suggestion
                ui.print_(f'  {name} is needed here; enter {SKIP} to skip.')
                continue
            # Adopt the library's spelling of a known value.
            exact = [o for o in options if o.lower() == answer.lower()]
            return exact[0] if exact else answer

    # -- Suggestions --

    def suggest(self, name, obj, known):
        """A suggested value for the field, or None."""
        cfg = self.field_config(name)
        source = cfg.get('from')
        if source:
            key = obj.get(source) or ''
            if source == 'script' and not key:
                key = _guess_script(obj)
            value = cfg.get('map', {}).get(str(key))
            if value:
                return value
        like = cfg.get('like') or []
        for other in [like] if isinstance(like, str) else like:
            if known.get(other):
                value = self._most_common(name, other, known[other])
                if value:
                    return value
        match = cfg.get('match')
        if match:
            return self._match(name, _titles(obj, match))
        return None

    def completions(self, name):
        cfg = self.field_config(name)
        values = set(self._library_values(name))
        values.update(self.mapping(name).values())
        values.update(cfg.get('map', {}).values())
        return sorted(values, key=str.lower)

    def _match(self, name, titles):
        """The value of the longest entry whose text appears in a title."""
        entries = {_normalize(v): v for v in self._library_values(name)}
        entries.update(self.mapping(name))
        best = None
        for title in titles:
            text = f' {_normalize(title)} '
            for key, value in entries.items():
                # Note: Short keys (like "Go") match too many titles.
                if len(key) >= MIN_MATCH and f' {key} ' in text:
                    if best is None or len(key) > len(best[0]):
                        best = (key, value)
        return best[1] if best else None

    def _library_values(self, name):
        rows = []
        with self.lib.transaction() as tx:
            for table in ('album_attributes', 'item_attributes'):
                rows += tx.query(
                    f'SELECT DISTINCT value FROM {table} WHERE key = ?',
                    (name,))
        return {row[0] for row in rows if row[0]}

    def _most_common(self, name, like, value):
        counts = Counter()
        with self.lib.transaction() as tx:
            for table in ('album_attributes', 'item_attributes'):
                rows = tx.query(
                    f'SELECT b.value, COUNT(*) FROM {table} a '
                    f'JOIN {table} b ON a.entity_id = b.entity_id '
                    'WHERE a.key = ? AND a.value = ? AND b.key = ? '
                    'GROUP BY b.value', (like, value, name))
                counts.update({row[0]: row[1] for row in rows})
        return counts.most_common(1)[0][0] if counts else None

    # -- Path preview --

    def _sample_item(self, session, task, values=None):
        """A copy of the task's first item with the chosen metadata.

        For an album, the copy belongs to a stand-in album that is never
        stored, so path templates see album-level fields as they will be.
        """
        if task.is_album:
            if task.choice_flag is Action.APPLY and task.match:
                pairs = sorted(task.match.merged_pairs,
                               key=lambda p: (p[1].get('disc') or 0,
                                              p[1].get('track') or 0))
                item, data = pairs[0]
            else:
                item, data = task.items[0], {}
        else:
            item = task.item
            data = (task.match.info.item_data
                    if task.choice_flag is Action.APPLY and task.match
                    else {})
        sample = _PreviewItem(session.lib)
        sample._values_fixed = item._values_fixed.copy()
        sample._values_flex = item._values_flex.copy()
        sample.update(data)
        sample.update(values or {})
        # Note: Path templates need stored objects (an id), but nothing
        # stored has this one; the importer has not added the music yet.
        sample.id = sample.id or PREVIEW_ID
        if task.is_album:
            album = Album(session.lib)
            album.update({k: sample[k] for k in Album.item_keys if k in sample})
            album.update(values or {})
            album.id = PREVIEW_ID
            sample._preview_album = album
            # Note: Any album ID makes beets use the album path formats.
            sample.album_id = sample.album_id or PREVIEW_ID
        return sample

    def preview(self, session, task, values):
        """Where the music would go, relative to the library directory."""
        sample = self._sample_item(session, task, values)
        try:
            dest = displayable_path(sample.destination(relative_to_libdir=True))
        except Exception as exc:
            self._log.debug('cannot preview path: {}', exc)
            return None
        return os.path.dirname(dest) if task.is_album else dest


class _PreviewItem(Item):
    """An item whose album is a stand-in, for previewing paths."""

    _preview_album = None

    @property
    def _cached_album(self):
        return self._preview_album

    @_cached_album.setter
    def _cached_album(self, album):
        pass


def _titles(obj, field):
    """The field's value, plus its Latin form when it differs."""
    titles = [str(obj.get(field) or '')]
    if romanize_text:
        try:
            latin = romanize_text.latin_field(obj, field, f'{field}_transl')
            if latin and latin not in titles:
                titles.append(latin)
        except Exception:
            pass
    return [t for t in titles if t]


# Characters that identify a script (ISO 15924 codes, as in beets' script).
SCRIPTS = [
    ('Jpan', re.compile('[\u3040-\u30ff]')),  # kana
    ('Kore', re.compile('[\u1100-\u11ff\uac00-\ud7af]')),  # hangul
    ('Thai', re.compile('[\u0e00-\u0e7f]')),
    ('Hani', re.compile('[\u4e00-\u9fff]')),  # CJK ideographs alone
]


def _guess_script(obj):
    """The script of the item's text, for music whose tags lack it."""
    text = ' '.join(str(obj.get(f) or '') for f in
                    ('albumartist', 'album', 'artist', 'title'))
    for script, chars in SCRIPTS:
        if chars.search(text):
            return script
    return ''


def _normalize(s):
    return re.sub(r'[^a-z0-9]+', ' ', unidecode(str(s)).lower()).strip()


def _read_mapping(path):
    entries = {}
    if not path or not os.path.isfile(path):
        return entries
    with open(path, encoding='utf-8') as f:
        for line in f:
            text, sep, value = line.partition('::')
            if sep and value.strip():
                entries[_normalize(text)] = value.strip()
    return entries


def _prefix_matches(answer, options):
    exact = [o for o in options if o.lower() == answer.lower()]
    if exact:
        return exact
    return [o for o in options if o.lower().startswith(answer.lower())]


@contextmanager
def _completion(options):
    """Tab-complete whole answers from the options while prompting."""
    try:
        import readline
    except ImportError:
        yield
        return
    matches = []

    def complete(text, state):
        if state == 0:
            matches[:] = [o for o in options
                          if o.lower().startswith(text.lower())]
        return matches[state] if state < len(matches) else None

    old_completer = readline.get_completer()
    old_delims = readline.get_completer_delims()
    readline.set_completer(complete)
    readline.set_completer_delims('')
    readline.parse_and_bind('tab: complete')
    try:
        yield
    finally:
        readline.set_completer(old_completer)
        readline.set_completer_delims(old_delims)
