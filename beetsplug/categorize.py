"""Prompt for the flexible attributes that decide where music goes.

On import, asks for a category (a flexible attribute, `category` by
default), then only for the follow-up fields that category needs, with
suggested values and tab completion. `beet categorize <query>` asks the same
for albums (or, with -s, singletons) already in the library, with their
current values as defaults, and moves them. Everything specific to a
library lives in the plugin's config:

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
        composer:
          tracks: composers    # the value the album's tracks share,
          various: '[Various]' # or this if they differ

A field with `tracks` summarizes an album, so it is asked for and stored
only on albums: the tracks have their own values.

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

from beets import config, plugins, ui
from beets.importer import Action
from beets.library import Album, Item
from beets.plugins import BeetsPlugin
from beets.util import displayable_path

try:
    from beetsplug.romanize import aliases as romanize_aliases
    from beetsplug.romanize import text as romanize_text
except ImportError:
    romanize_aliases = romanize_text = None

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

    def album_only(self, name):
        """Whether the field describes albums but not their tracks."""
        return bool(self.field_config(name).get('tracks'))

    def _split(self, values):
        """The values for albums and tracks alike, and those for albums only."""
        shared = {k: v for k, v in values.items() if not self.album_only(k)}
        return shared, {k: v for k, v in values.items() if k not in shared}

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
        shared, album_only = self._split(values)
        if task.is_album:
            objs = [task.album] + list(task.imported_items())
        else:
            objs = [task.item]
        for obj in objs:
            obj.update(shared)
            obj.store()
        if task.is_album and album_only:
            task.album.update(album_only)
            task.album.store(inherit=False)

    def _should_ask(self, session, task):
        if not self.categories() or task.skip:
            return False
        # Note: A query means re-importing music already in the library.
        if session.config['quiet'].get(bool) or session.query is not None:
            return False
        return task.choice_flag in (Action.APPLY, Action.ASIS, Action.RETAG)

    # -- The categorize command --

    def commands(self):
        cmd = ui.Subcommand(
            'categorize',
            help='ask for the category and its fields of library music')
        cmd.parser.add_option(
            '-s', '--singletons', action='store_true',
            help='categorize singletons instead of albums')
        cmd.parser.add_option(
            '-p', '--pretend', action='store_true',
            help='ask and show the changes, but do not make them')
        cmd.parser.add_option(
            '-M', '--nomove', dest='move', action='store_false', default=True,
            help='change the database but do not move files')
        cmd.parser.usage += ' [QUERY...]'
        cmd.func = self.categorize_cmd
        return [cmd]

    def categorize_cmd(self, lib, opts, args):
        self.lib = lib
        if opts.singletons:
            objs = list(lib.items(args + ['singleton:true']))
        else:
            objs = list(lib.albums(args))
        if not objs:
            kind = 'singletons' if opts.singletons else 'albums'
            ui.print_(f'No matching {kind}.')
            return
        for n, obj in enumerate(objs, 1):
            ui.print_(f'\n[{n}/{len(objs)}] {obj}')
            if not self._categorize(lib, obj, opts):
                return

    def _categorize(self, lib, obj, opts):
        """Ask for and apply one object's values; False means quit."""
        is_album = isinstance(obj, Album)
        names = [self.field] + [n for n in self.managed_fields()
                                if is_album or not self.album_only(n)]
        tracks = list(obj.items()) if is_album else None
        while True:
            current = {k: obj.get(k) for k in names if obj.get(k)}
            now = ', '.join(f'{k}={v}' for k, v in current.items())
            old = _relpath(lib, obj.path)
            ui.print_(f'  now: {now or "uncategorized"}')
            ui.print_(f'  in:  {old}')
            answers = self._ask_values(obj, {}, current, tracks)
            changes = _changes(answers, current)
            if not changes:
                ui.print_('  No changes.')
                return True
            for k, v in changes.items():
                ui.print_(f'  {k}: {current.get(k) or "-"} -> {v or "-"}')
            _apply(obj, changes)
            new = self._library_preview(lib, obj, changes)
            if new and new != old:
                ui.print_(f'  -> {new}')
            if opts.pretend:
                obj.load()
                return True
            choice = ui.input_options(('Accept', 'Redo', 'Skip', 'Quit'),
                                      default='a')
            if choice == 'a':
                self._remember(answers)
                shared, album_only = self._split(changes)
                with lib.transaction():
                    if album_only:
                        # Note: Storing an album copies its changed fields to
                        # its tracks, so store these separately, without that.
                        obj.load()
                        _apply(obj, album_only)
                        obj.store(inherit=False)
                        _apply(obj, shared)
                    obj.try_sync(write=False, move=opts.move)
                return True
            obj.load()  # Discards the changes.
            if choice != 'r':
                return choice == 's'

    def _library_preview(self, lib, obj, changes):
        """Where music in the library would go, given unstored changes."""
        if isinstance(obj, Item):
            return self._destination(lambda: obj.destination(
                relative_to_libdir=True))
        item = next(iter(obj.items()), None)
        if item is None:
            return None
        sample = _preview_item(lib, item, changes=self._split(changes)[0],
                               album=obj)
        dest = self._destination(lambda: sample.destination(
            relative_to_libdir=True))
        return os.path.dirname(dest) if dest else None

    # -- Prompting --

    def managed_fields(self):
        """Every field that some category asks for."""
        names = []
        for category in self.categories():
            names += [n for n, _ in self.rule(category) if n not in names]
        return names

    def ask(self, session, task):
        """Ask for values for the task; return the fields to set."""
        given = {k: str(v.get()) for k, v in
                 config['import']['set_fields'].items()}
        if self.field in given:
            needed = [name for name, required in self.rule(given[self.field])
                      if required and name not in given
                      and (task.is_album or not self.album_only(name))]
            if not needed:
                return {}
        item, data = _task_source(task)
        obj = _preview_item(session.lib, item, data)
        self._fetch_names(obj)
        tracks = _task_tracks(session.lib, task) if task.is_album else None
        while True:
            ui.print_('Categorize:')
            answers = self._ask_values(obj, given, {}, tracks)
            values = {k: v for k, v in answers.items() if v is not None}
            dest = self._task_preview(session, task, {**given, **values})
            if dest:
                ui.print_(f'  -> {dest}')
            if not values:
                return {}  # Nothing changes, so there is nothing to confirm.
            choice = ui.input_options(('Accept', 'Redo', 'Leave as is'),
                                      default='a')
            if choice == 'a':
                self._remember(answers)
                return values
            if choice == 'l':
                return {}

    def _fetch_names(self, obj):
        """Have beets-romanize look up the item's artist names, if needed."""
        # Note: beets-romanize looks names up in its import stage, which runs
        # after this prompt, so without this the path preview would show
        # mechanical romanizations (이브 -> ibeu) of names it does not know yet.
        for plugin in plugins.find_plugins():
            if plugin.name == 'romanize' and hasattr(plugin, 'fetch_names'):
                try:
                    plugin.fetch_names([obj])
                except Exception as exc:
                    self._log.debug('cannot fetch Latin names: {}', exc)

    def _remember(self, answers):
        self._last = {k: v for k, v in answers.items() if v is not None}

    def _ask_values(self, obj, given, current, tracks=None):
        """Ask for the fields; return field -> value, or None for unset.

        Fields in `given` (set with --set) are not asked for, and `current`
        holds the values already set, which become the defaults. `tracks`
        holds an album's items, or is None for a singleton.
        """
        if self.field in given:
            category = given[self.field]
            asked_category = False
        else:
            category = self._ask_category(current.get(self.field))
            if category is REPEAT:
                answers = {k: v for k, v in self._last.items()
                           if k not in given
                           and (tracks is not None or not self.album_only(k))}
                return self._drop_unused(answers, current)
            asked_category = True

        answers = {}
        if asked_category:
            answers[self.field] = None if category == self.unset else category
        for name, required in self.rule(category):
            if name in given or (not asked_category and not required):
                continue
            if tracks is None and self.album_only(name):
                continue
            known = {**current, **given,
                     **{k: v for k, v in answers.items() if v}}
            suggestion = self.suggest(name, obj, known, tracks)
            default = current.get(name) or suggestion
            other = suggestion if suggestion != default else None
            answers[name] = self._ask_field(name, required, default, other)
        return self._drop_unused(answers, current)

    def _drop_unused(self, answers, current):
        """When the category changes, unset fields the new one lacks."""
        if self.field not in answers:
            return answers
        category = answers[self.field]
        if category == (current.get(self.field) or None):
            return answers
        used = {name for name, _ in self.rule(category or self.unset)}
        for name in self.managed_fields():
            if name not in used and current.get(name):
                answers.setdefault(name, None)
        return answers

    def _ask_category(self, current=None):
        default = current or self.unset
        categories = self.categories()
        if self.unset not in categories:
            categories = [self.unset] + categories
        ui.print_('  ' + '  '.join(categories))
        hints = ['Tab completes', f'Enter = {default}']
        if self._last:
            last = ', '.join(f'{k}={v}' for k, v in self._last.items())
            hints.append(f'{REPEAT} repeats {last}')
        ui.print_(f'  ({"; ".join(hints)})')
        while True:
            with _completion(categories):
                answer = ui.input_(f'  {self.field} [{default}]:').strip()
            if not answer:
                return default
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

    def _ask_field(self, name, required, default, suggestion=None):
        options = self.completions(name)
        if default:
            prompt = f'  {name} [{default}]:'
        elif required:
            prompt = f'  {name}:'
        else:
            prompt = f'  {name} (optional):'
        if suggestion:
            prompt = f'{prompt[:-1]} (suggested: {suggestion}):'
        while True:
            with _completion(options):
                answer = ui.input_(prompt).strip()
            if answer == SKIP:
                return None
            if not answer:
                if default or not required:
                    return default
                ui.print_(f'  {name} is needed here; enter {SKIP} to skip.')
                continue
            # Adopt the library's spelling of a known value.
            exact = [o for o in options if o.lower() == answer.lower()]
            return exact[0] if exact else answer

    # -- Suggestions --

    def suggest(self, name, obj, known, tracks=None):
        """A suggested value for the field, or None."""
        cfg = self.field_config(name)
        if cfg.get('tracks'):
            value = self._summarize(tracks or [], cfg['tracks'],
                                    cfg.get('various'))
            if value:
                return value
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

    def _summarize(self, tracks, field, various):
        """The one value the tracks have for a field, or else `various`."""
        found = {}
        for track in tracks:
            values = track.get(field) or []
            for value in [values] if isinstance(values, str) else values:
                found.setdefault(_normalize(value) or value, value)
        if len(found) != 1:
            return various if found else None
        value = next(iter(found.values()))
        # Prefer the Latin form of a name that beets-romanize knows.
        latin = romanize_aliases.lookup(value) if romanize_aliases else None
        return latin or value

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

    def _task_preview(self, session, task, values):
        """Where imported music would go, relative to the library."""
        item, data = _task_source(task)
        album = None
        if task.is_album:
            # Note: The importer has not added the album yet, so path
            # templates get a stand-in that is never stored.
            sample = _preview_item(session.lib, item, data)
            album = Album(session.lib)
            album.update({k: sample[k] for k in Album.item_keys if k in sample})
            _apply(album, values)
            album.id = PREVIEW_ID
            values = self._split(values)[0]
        sample = _preview_item(session.lib, item, data, values, album)
        dest = self._destination(lambda: sample.destination(
            relative_to_libdir=True))
        return os.path.dirname(dest) if dest and task.is_album else dest

    def _destination(self, compute):
        try:
            return displayable_path(compute())
        except Exception as exc:
            self._log.debug('cannot preview path: {}', exc)
            return None


def _task_source(task):
    """The task's first item, and the metadata the import will apply."""
    applying = task.choice_flag is Action.APPLY and task.match
    if not task.is_album:
        return task.item, task.match.info.item_data if applying else {}
    return _task_pairs(task)[0]


def _task_pairs(task):
    """An album task's items in order, with the metadata to be applied."""
    if task.choice_flag is not Action.APPLY or not task.match:
        return [(item, {}) for item in task.items]
    return sorted(task.match.merged_pairs,
                  key=lambda p: (p[1].get('disc') or 0, p[1].get('track') or 0))


def _task_tracks(lib, task):
    """Copies of an album task's items as they will be once imported."""
    return [_preview_item(lib, item, data) for item, data in _task_pairs(task)]


def _preview_item(lib, item, data=None, changes=None, album=None):
    """An unstored copy of the item with the data and changes applied.

    With an album (stored or not, with unstored changes), path templates
    see the album's fields through the copy.
    """
    sample = _PreviewItem(lib)
    sample._values_fixed = item._values_fixed.copy()
    sample._values_flex = item._values_flex.copy()
    sample.update(data or {})
    _apply(sample, changes or {})
    # Note: Path templates need stored objects (an id); none has this one.
    sample.id = sample.id or PREVIEW_ID
    if album is not None:
        sample._preview_album = album
        # Note: Any album ID makes beets use the album path formats.
        sample.album_id = sample.album_id or PREVIEW_ID
    return sample


def _apply(obj, changes):
    """Set the fields, removing those whose value is None."""
    for key, value in changes.items():
        if value is not None:
            obj[key] = value
        elif key in obj:
            del obj[key]


def _changes(answers, current):
    return {k: v for k, v in answers.items()
            if (v or None) != (current.get(k) or None)}


def _relpath(lib, path):
    return os.path.relpath(displayable_path(path),
                           displayable_path(lib.directory))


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
