"""Local learning overlay. Stores structural positions and hashes, never DOM text or values."""

import json
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager

from .effects import key

_LOCATOR = re.compile(
    r'(?:[a-z]{1,18}:nth-of-type\([1-9][0-9]{0,3}\)>){0,16}[a-z]{1,18}:nth-of-type\([1-9][0-9]{0,3}\)'
)
_ACTION = re.compile(r'[a-z][a-z_.-]{1,47}')
CHROME = 'application:chrome'


def _locator(site, value):
    if site == CHROME:
        return re.fullmatch(r'(press|menu|fill|scroll):[a-f0-9]{64}', value)
    return _LOCATOR.fullmatch(value)


def safe_action(name):
    return (
        isinstance(name, str)
        and bool(_ACTION.fullmatch(name))
        and not re.search('password|secret|token|auth|otp|passkey|sandi|credential', name)
    )


def scope(page, action, role, label, area):
    # Paths are never reconstructed; route parameters and account data cannot enter selectors.
    return key(
        page['origin'],
        page['path'],
        page['language'],
        page['layout'],
        page['frame'],
        *([page.get('parent'), page.get('section')] if 'parent' in page or 'section' in page else []),
        action,
        role,
        label,
        area,
    )


class Catalog:
    def __init__(self, workspace, *, clock=time.time):
        self.path = workspace / 'catalog.sqlite3'
        self.clock = clock

    @contextmanager
    def db(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise ValueError('Unexpected catalog link')
        with closing(sqlite3.connect(self.path, timeout=6)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA trusted_schema=OFF')
            db.executescript("""
                CREATE TABLE IF NOT EXISTS site_extensions (
                    site TEXT, id TEXT NOT NULL, version INTEGER, manifest TEXT NOT NULL,
                    PRIMARY KEY(site,version));
                CREATE TABLE IF NOT EXISTS policy (
                    site TEXT PRIMARY KEY, paused INTEGER NOT NULL, generation INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS controls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT, variant TEXT, action TEXT, locator TEXT,
                    state TEXT, first_document TEXT, successes INTEGER, last_seen INTEGER, source TEXT);
                CREATE INDEX IF NOT EXISTS by_variant ON controls(site,variant,state);
                CREATE TABLE IF NOT EXISTS control_choice (
                    site TEXT, variant TEXT, control_id INTEGER, PRIMARY KEY(site,variant));
                CREATE TABLE IF NOT EXISTS recipes (
                    site TEXT, fingerprint TEXT, steps TEXT, first_task TEXT, state TEXT,
                    PRIMARY KEY(site,fingerprint));
            """)
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def _policy(db, site):
        row = db.execute('SELECT paused,generation FROM policy WHERE site=?', (site,)).fetchone()
        return tuple(row) if row else (0, 0)

    def policy(self, site):
        with self.db() as db:
            return self._policy(db, site)

    @staticmethod
    def _latest(db, site):
        return db.execute(
            'SELECT * FROM site_extensions WHERE site=? ORDER BY version DESC LIMIT 1', (site,)
        ).fetchone()

    @classmethod
    def _publish(cls, db, site, last):
        # Store references, not another copy of the controls, text or arguments.
        # Counters, timestamps and repeated visits are not new versions.
        controls = [
            tuple(row) for row in db.execute(
                'SELECT c.id,c.state FROM controls c JOIN control_choice x '
                'ON c.site=x.site AND c.variant=x.variant AND c.id=x.control_id '
                'WHERE c.site=? ORDER BY c.id', (site,)
            )
        ]
        recipes = [tuple(row) for row in db.execute(
            "SELECT fingerprint,state FROM recipes WHERE site=? AND state!='observed' ORDER BY fingerprint",
            (site,),
        )]
        manifest = json.dumps(dict(controls=controls, recipes=recipes), separators=(',', ':'))
        if last and last['manifest'] == manifest:
            return last
        identifier = last['id'] if last else 'local-' + secrets.token_hex(12)
        version = last['version'] + 1 if last else 1
        db.execute('INSERT INTO site_extensions VALUES (?,?,?,?)', (site, identifier, version, manifest))
        return cls._latest(db, site)

    def extension(self, site, *, create=False):
        if not site.startswith(('http://', 'https://')):
            return None
        with self.db() as db:
            row = self._latest(db, site)
            paused, _ = self._policy(db, site)
            if not row and create and not paused:
                # Adopt pre-versioned local choices using the existing lookup policy.
                for variant, in db.execute("SELECT DISTINCT variant FROM controls WHERE site=?", (site,)):
                    prior = self._current(db, site, variant)
                    if prior:
                        self._choose(db, site, variant, prior['id'])
                row = self._publish(db, site, None)
            return self._info(row, site, paused)

    @staticmethod
    def _info(row, site, paused):
        if row:
            return dict(id=row['id'], version=str(row['version']), origin=site,
                        source='learned', paused=bool(paused))

    @contextmanager
    def _edit(self, site):
        with self.db() as db:
            yield db
            if db.total_changes:
                last = self._latest(db, site)
                if last:
                    self._publish(db, site, last)

    def restore_extension(self, site, identifier, version):
        # Re-select only previously proven controls. No code, job or grant is restored.
        # Keep later additions; a disable or deletion takes precedence over history.
        with self._edit(site) as db:
            row = db.execute(
                'SELECT manifest FROM site_extensions WHERE site=? AND id=? AND version=?',
                (site, identifier, version),
            ).fetchone()
            if not row:
                raise ValueError('Unknown site extension version')
            manifest = json.loads(row[0])
            choices = [i for i, state in manifest['controls'] if state == 'active']
            if not choices:
                raise ValueError('No validated controls in this version')
            for control_id in choices:
                prior = db.execute(
                    "SELECT variant,locator FROM controls WHERE site=? AND id=? AND state='active'",
                    (site, control_id),
                ).fetchone()
                if not prior or not _locator(site, prior['locator']):
                    raise ValueError('Unavailable control version')
                current = self._current(db, site, prior['variant'])
                if not current or current['state'] in ('disabled', 'quarantined'):
                    raise ValueError('Control choice revoked')
                self._choose(db, site, prior['variant'], control_id)
            # Steps are immutable by fingerprint. Restore their recorded readiness
            # with the controls, never by importing code or past arguments.
            for fingerprint, state in manifest['recipes']:
                recipe = db.execute('SELECT steps FROM recipes WHERE site=? AND fingerprint=?',
                                    (site, fingerprint)).fetchone()
                if not recipe or state not in ('draft', 'ready'):
                    raise ValueError('Unavailable recipe version')
                steps = json.loads(recipe[0])
                if key(steps) != fingerprint or (state == 'ready' and not self._usable(db, site, steps)):
                    raise ValueError('Unavailable recipe controls')
                db.execute('UPDATE recipes SET state=? WHERE site=? AND fingerprint=?', (state, site, fingerprint))
            paused, generation = self._policy(db, site)
            db.execute('INSERT OR REPLACE INTO policy VALUES (?,?,?)', (site, paused, generation + 1))

    def configure(self, site, operation, identifier=None):
        with self._edit(site) as db:
            paused, generation = self._policy(db, site)
            if operation == 'forget' and identifier is not None:
                row = db.execute('SELECT variant FROM controls WHERE site=? AND id=?', (site, identifier)).fetchone()
                if not row:
                    raise ValueError('Unknown control')
                current = self._current(db, site, row['variant'])
                if current and current['id'] == identifier:
                    # Retain the choice, not the deleted data. Never select an older copy implicitly.
                    self._choose(db, site, row['variant'], identifier)
                db.execute('DELETE FROM controls WHERE site=? AND id=?', (site, identifier))
            elif operation == 'forget':
                db.execute('DELETE FROM control_choice WHERE site=?', (site,))
                db.execute('DELETE FROM controls WHERE site=?', (site,))
                db.execute('DELETE FROM recipes WHERE site=?', (site,))
                db.execute('DELETE FROM site_extensions WHERE site=?', (site,))
                paused = 1
            elif operation in ('pause', 'resume'):
                paused = int(operation == 'pause')
            else:
                raise ValueError('Unknown catalog operation')
            db.execute('INSERT OR REPLACE INTO policy VALUES (?,?,?)', (site, paused, generation + 1))

    @staticmethod
    def _current(db, site, variant):
        # Preference is independent of validation state. Resolve the chosen ID
        # before filtering by state so a revocation cannot expose an older copy.
        # Existing catalogs without a choice retain their prior lookup order.
        return db.execute(
            "SELECT * FROM controls WHERE site=? AND variant=? AND state!='inactive' "
            "AND id=coalesce((SELECT control_id FROM control_choice WHERE site=? AND variant=?),id) "
            "ORDER BY state IN ('active','candidate') DESC, id DESC LIMIT 1",
            (site, variant, site, variant),
        ).fetchone()

    @staticmethod
    def _choose(db, site, variant, identifier):
        db.execute('INSERT OR REPLACE INTO control_choice VALUES (?,?,?)', (site, variant, identifier))

    def lookup(self, site, variant):
        with self.db() as db:
            row = self._current(db, site, variant)
            if row and row['state'] in ('active', 'candidate') and _locator(site, row['locator']):
                return dict(row)

    def navigation_choices(self, site):
        # Only current choices, never a disabled control's older copy.
        with self.db() as db:
            return db.execute(
                'SELECT c.action,c.variant FROM controls c JOIN control_choice x '
                'ON c.site=x.site AND c.variant=x.variant AND c.id=x.control_id '
                "WHERE c.site=? AND c.state IN ('candidate','active')", (site,)
            ).fetchall()

    @staticmethod
    def _position(db, site, variant, locator):
        return db.execute(
            'SELECT * FROM controls WHERE site=? AND variant=? AND locator=? '
            "AND state NOT IN ('inactive','stale') ORDER BY id DESC LIMIT 1",
            (site, variant, locator),
        ).fetchone()

    def blocked(self, site, variant, locator=None):
        with self.db() as db:
            row = self._current(db, site, variant)
            if row and row['state'] in ('disabled', 'quarantined'):
                return True
            if locator is None or (row and row['locator'] == locator):
                return False
            row = self._position(db, site, variant, locator)
            return row is not None and row['state'] in ('disabled', 'quarantined')

    def mark(self, site, identifier, status, *, generation=None):
        if status not in ('quarantined', 'stale', 'disabled'):
            raise ValueError('Invalid control state')
        with self._edit(site) as db:
            # A late DOM observation must not overwrite a newer disable, forget,
            # or restore. Policy check and state change share BEGIN IMMEDIATE.
            if status != 'disabled':
                if generation is None or self._policy(db, site)[1] != generation:
                    return False
                return (
                    db.execute(
                        "UPDATE controls SET state=? WHERE site=? AND id=? AND state IN ('candidate','stale')",
                        (status, site, identifier),
                    ).rowcount
                    == 1
                )
            count = db.execute(
                'UPDATE controls SET state=? WHERE site=? AND id=?', (status, site, identifier)
            ).rowcount
            if count != 1:
                raise ValueError('Unknown control')
            paused, generation = self._policy(db, site)
            db.execute('INSERT OR REPLACE INTO policy VALUES (?,?,?)', (site, paused, generation + 1))
            return True

    def restore(self, site, identifier):
        with self._edit(site) as db:
            prior = db.execute('SELECT * FROM controls WHERE site=? AND id=?', (site, identifier)).fetchone()
            if not prior or not _locator(site, prior['locator']):
                raise ValueError('Unknown control')
            # Revalidate the selected version in-page without demoting its siblings.
            db.execute(
                "UPDATE controls SET state=CASE WHEN state='active' THEN state ELSE 'candidate' END, "
                "last_seen=? WHERE id=?",
                (int(self.clock()), identifier),
            )
            self._choose(db, site, prior['variant'], identifier)
            db.execute(
                'INSERT OR REPLACE INTO policy VALUES (?,?,?)',
                (site, self._policy(db, site)[0], self._policy(db, site)[1] + 1),
            )

    def record(self, site, variant, action, locator, document, generation):
        if not safe_action(action) or not isinstance(locator, str) or not _locator(site, locator):
            return
        with self._edit(site) as db:
            if self._policy(db, site) != (0, generation):
                return
            row = self._current(db, site, variant)
            if row and row['state'] in ('disabled', 'quarantined'):
                return
            if not row or row['locator'] != locator or row['state'] == 'stale':
                row = self._position(db, site, variant, locator)
                if row and row['state'] in ('disabled', 'quarantined'):
                    return
            if row:
                state = (
                    'active'
                    if row['first_document'] and key(document) != row['first_document']
                    else row['state']
                )
                db.execute(
                    'UPDATE controls SET state=?, successes=successes+1, last_seen=?, '
                    'first_document=coalesce(first_document,?) WHERE id=?',
                    (state, int(self.clock()), key(document), row['id']),
                )
                self._choose(db, site, variant, row['id'])
                return state
            cursor = db.execute(
                'INSERT INTO controls VALUES(NULL,?,?,?,?,?,?,?,?,?)',
                (site, variant, action, locator, 'candidate', key(document), 1, int(self.clock()), 'local'),
            )
            self._choose(db, site, variant, cursor.lastrowid)
            return 'candidate'

    def list(self, site):
        with self.db() as db:
            return [
                dict(r)
                for r in db.execute(
                    'SELECT id,action,state,successes,last_seen,source FROM controls '
                    'WHERE site=? ORDER BY id',
                    (site,),
                )
            ]

    def export(self, site):
        return self.export_bundle(site)['controls']

    def export_bundle(self, site):
        # The label and payload must belong to the same commit even with two writers.
        with self.db() as db:
            controls = [
                dict(r)
                for r in db.execute(
                    'SELECT variant,action,locator FROM controls WHERE site=? '
                    "AND state='active' AND source='local' AND id=coalesce(("
                    'SELECT control_id FROM control_choice WHERE site=controls.site '
                    'AND variant=controls.variant),id) ORDER BY id',
                    (site,),
                )
            ]
            info = self._info(self._latest(db, site), site, self._policy(db, site)[0])
            exported = {(item['action'], item['variant']) for item in controls}
            recipes = [steps for steps in self._ready(db, site).values()
                       if all((s['action'], s['variant']) in exported for s in steps)]
            return dict(controls=controls, recipes=recipes, site_extension=info)

    def suggest(self, site, items, *, source='import', recipes=None):
        if source not in ('import', 'correction') or not isinstance(items, list) or len(items) > 256:
            raise ValueError('Invalid suggestion batch')
        if recipes is not None and (source != 'import' or not isinstance(recipes, list)):
            raise ValueError('Invalid recipe batch')
        with self._edit(site) as db:
            for item in items:
                if (
                    not isinstance(item, dict)
                    or set(item) != {'variant', 'action', 'locator'}
                    or not safe_action(item['action'])
                    or not isinstance(item['variant'], str) or not isinstance(item['locator'], str)
                    or not re.fullmatch('[a-f0-9]{64}', item['variant'])
                    or not _locator(site, item['locator'])
                ):
                    raise ValueError('Invalid suggestion')
                if db.execute(
                    "SELECT 1 FROM controls WHERE site=? AND variant=? AND action=? AND locator=? "
                    "AND source=? AND state='inactive'",
                    (site, item['variant'], item['action'], item['locator'], source),
                ).fetchone():
                    continue
                db.execute(
                    'INSERT INTO controls VALUES(NULL,?,?,?,?,?,?,?,?,?)',
                    (
                        site,
                        item['variant'],
                        item['action'],
                        item['locator'],
                        'inactive',
                        None,
                        0,
                        int(self.clock()),
                        source,
                    ),
                )
            imported = {(item['action'], item['variant']) for item in items}
            for steps in recipes or ():
                if not isinstance(steps, list) or len(steps) < 2:
                    raise ValueError('Invalid recipe')
                clean = []
                for step in steps:
                    if (not isinstance(step, dict) or set(step) != {'action', 'variant'}
                            or not all(isinstance(v, str) for v in step.values())
                            or (step['action'], step['variant']) not in imported):
                        raise ValueError('Invalid recipe step')
                    clean.append(dict(action=step['action'], variant=step['variant']))
                # A suggestion cannot override local validation or run on import.
                db.execute('INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?)',
                           (site, key(clean), json.dumps(clean), None, 'draft'))

    def repair_recipes(self, site, old, new, generation):
        """Derive a new local version. Never edit the sequence a caller is running."""
        with self._edit(site) as db:
            if self._policy(db, site) != (0, generation):
                return
            replacement = self._current(db, site, new)
            if not replacement or replacement['state'] not in ('candidate', 'active'):
                return
            for plan in self._ready(db, site).values():
                matches = [i for i, step in enumerate(plan)
                           if step['variant'] == old and step['action'] == replacement['action']]
                if len(matches) != 1:
                    continue
                i, = matches
                plan[i] = dict(plan[i], variant=new)
                # An unconfirmed variant still needs an independent observation.
                state = 'ready' if self._usable(db, site, plan) else 'draft'
                db.execute('INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?)',
                           (site, key(plan), json.dumps(plan), None, state))

    def sequence(self, site, task, names, *, variants=None, generation=None):
        """Store only action names and structural hashes, never prior call parameters."""
        if len(names) < 2 or not all(safe_action(n) for n in names):
            return
        steps = names
        if variants is not None:
            if len(variants) != len(names) or not all(re.fullmatch('[a-f0-9]{64}', v) for v in variants):
                raise ValueError('Invalid recipe variant')
            steps = [dict(action=n, variant=v) for n, v in zip(names, variants)]
        fingerprint = key(steps)
        with self._edit(site) as db:
            paused, current = self._policy(db, site)
            if paused or (generation is not None and current != generation):
                return
            db.execute(
                'INSERT OR IGNORE INTO recipes VALUES(?,?,?,?,?)',
                (site, fingerprint, json.dumps(steps), key(task), 'observed'),
            )
            db.execute(
                "UPDATE recipes SET state='draft' WHERE site=? AND fingerprint=? AND first_task<>? AND state='observed'",
                (site, fingerprint, key(task)),
            )
            if variants and self._usable(db, site, steps):
                db.execute("UPDATE recipes SET state='ready' WHERE site=? AND fingerprint=? AND state='draft'",
                           (site, fingerprint))

    @classmethod
    def _usable(cls, db, site, steps):
        for step in steps:
            row = cls._current(db, site, step['variant'])
            if not row or row['state'] not in ('active', 'candidate') or row['action'] != step['action']:
                return False
            if row['state'] == 'candidate' and not db.execute(
                "SELECT 1 FROM controls WHERE site=? AND action=? AND variant=? AND state='active'",
                (site, step['action'], step['variant']),
            ).fetchone():
                return False
        return True

    @classmethod
    def _ready(cls, db, site):
        result = {}
        for row in db.execute("SELECT fingerprint,steps FROM recipes WHERE site=? AND state='ready'", (site,)):
            steps = json.loads(row['steps'])
            if cls._usable(db, site, steps):
                result[row['fingerprint']] = steps
        return result

    def recipes(self, site):
        with self.db() as db:
            return self._ready(db, site)

    def drafts(self, site):
        with self.db() as db:
            return [
                [dict(action=name if isinstance(name, str) else name['action'], parameter='step_' + str(i))
                 for i, name in enumerate(json.loads(r[0]))]
                for r in db.execute("SELECT steps FROM recipes WHERE site=? AND state='draft'", (site,))
            ]
