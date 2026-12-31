"""Profile-local site packages. Installation and lookup never execute extension code."""
import ast
import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from threading import RLock
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .package_lifecycle import STATE_DIRECTORY
else:
    from package_lifecycle import STATE_DIRECTORY


_scope_view = ContextVar('site_package_view', default=None)


def _sites():
    view = _scope_view.get()
    if view is not None:
        return view.root
    return Path(os.environ['HERMES_HOME']) / 'plugin-data' / STATE_DIRECTORY / 'sites'


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]*', value):
        raise ValueError('Invalid package id or version')
    return value


def _origin(value):
    if not isinstance(value, str) or re.search(r'[\s\x00-\x1f\\?#*@%]', value):
        raise ValueError('Expected an HTTP(S) origin')
    url = urlsplit(value)
    if url.scheme not in ('http', 'https') or not url.hostname or url.path not in ('', '/'):
        raise ValueError('Expected an HTTP(S) origin without a route')
    host = url.hostname
    if ':' in host:
        host = f'[{host}]'
    port = url.port
    suffix = '' if port in (None, 443 if url.scheme == 'https' else 80) else f':{port}'
    return f'{url.scheme}://{host}{suffix}'


def _scope(field):
    if (not isinstance(field, dict) or field.keys() != {'selector', 'attribute'}
            or not all(isinstance(s, str) and s.strip() for s in field.values())):
        raise ValueError('Expected a selector and attribute')
    return field['selector'], field['attribute']


def _validate(package):
    required = {'format', 'id', 'version', 'origins'}
    if (not isinstance(package, dict) or not required <= package.keys()
            or type(package['format']) is not int or package['format'] not in (1, 2)):
        raise ValueError('Expected a format 1 or 2 site manifest')
    _identifier(package['id'])
    _identifier(package['version'])
    origins = package['origins']
    if not isinstance(origins, list) or not origins:
        raise ValueError('Origins must be a nonempty list')
    for origin in origins:
        _origin(origin)
    paths = package.get('paths', ['/'])
    if not isinstance(paths, list) or not paths or not all(
            isinstance(p, str) and re.fullmatch(r'/[^?#\s\\]*', p) for p in paths):
        raise ValueError('Expected exact URL pathnames')
    if package['format'] == 2:
        controls = package.get('controls', {})
        jobs = package.get('automations', [])
        if (package.keys() - required - {'paths', 'controls', 'automations'}
                or not isinstance(controls, dict) or not isinstance(jobs, list)
                or not (controls or jobs) or not all(isinstance(j, str) and j.isidentifier() for j in jobs)
                or len(set(jobs)) != len(jobs)):
            raise ValueError('Expected named controls or automation functions')
        selectors = []
        for name, control in controls.items():
            if (not name.strip() or not isinstance(control, dict)
                    or control.keys() - {'selectors', 'account', 'target'}
                    or not isinstance(control.get('selectors'), list) or not control['selectors']
                    or not all(isinstance(s, str) and s.strip() for s in control['selectors'])):
                raise ValueError('Expected a control name and nonempty selector list')
            for scope in ('account', 'target'):
                if scope in control:
                    selectors.append(_scope(control[scope])[0])
            selectors.extend(control['selectors'])
        return selectors
    if 'catalog' not in package or package.keys() - required - {'catalog', 'paths', 'notes', 'observation', 'simulation'}:
        raise ValueError('Expected a format 1 read-only catalog')
    catalog = package['catalog']
    if not isinstance(catalog, dict) or catalog.keys() != {'account', 'item', 'control'}:
        raise ValueError('Expected account, item and control')
    fields = []
    for name in ('account', 'item'):
        fields.extend(_scope(catalog[name]))
    fields.append(catalog['control'])
    if not all(isinstance(value, str) and value.strip() for value in fields):
        raise ValueError('Expected nonempty selectors and attributes')
    if 'observation' in package:
        spec = package['observation']
        required = {'kind', 'parent', 'author', 'next', 'end'}
        if (not isinstance(spec, dict) or spec.keys() - {'standalone'} != required
                or not isinstance(spec.get('standalone', False), bool)
                or not all(isinstance(spec[k], str) and spec[k].strip() for k in required)):
            raise ValueError('Expected observation kind, ID attributes and pagination selectors')
    if 'simulation' in package:
        # Old local catalogs can carry opaque selector metadata. They never supply code.
        controls = package['simulation']
        if ('observation' not in package or not isinstance(controls, dict) or not controls
                or not all(isinstance(s, str) and s.strip() for s in controls.values())
                or any(urlsplit(o).hostname != '127.0.0.1' for o in origins)):
            raise ValueError('Expected local simulation controls for the declared operation')
    return fields


def _check_selectors(js, package):
    selectors = _validate(package)
    if package['format'] == 1:
        selectors = selectors[::2]
    if 'observation' in package:
        selectors.extend(package['observation'][key] for key in ('next', 'end'))
    valid = js("""(() => {
        const root = document.createDocumentFragment();
        try {
            for (const selector of %s) root.querySelector(selector);
            return true;
        } catch { return false; }
    })()""" % json.dumps(selectors))
    if valid is not True:
        raise ValueError('Invalid CSS selector')


def _manifest(root, name, version):
    path = root / _identifier(name) / _identifier(version) / 'manifest.json'
    if any(p.is_symlink() for p in (root, path.parent.parent, path.parent, path)):
        raise ValueError('Unexpected link in site package')
    return path


def _digest(package, module=None):
    digest = hashlib.sha256(json.dumps(package, sort_keys=True).encode())
    if module is not None:
        digest.update(b'\0')
        digest.update(module)
    return digest.hexdigest()


def _module(path, package):
    if package['format'] == 1:
        return None
    module = path.with_name('automation.py')
    if module.is_symlink():
        raise ValueError('Unexpected link in site module')
    if not package.get('automations'):
        if module.exists():
            raise ValueError('Declare the automation functions in the manifest')
        return None
    if not module.is_file():
        raise ValueError('Missing automation.py')
    return module.read_bytes()


def _check_functions(package, module):
    if module is not None:
        try:
            tree = ast.parse(module)
        except SyntaxError as error:
            raise ValueError('Invalid automation.py') from error
        functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
        if not functions.issuperset(package['automations']):
            raise ValueError('Missing declared function in automation.py')


def _load(path):
    package = json.loads(path.read_text(encoding='utf-8'))
    _validate(package)
    if package['id'] != path.parent.parent.name or package['version'] != path.parent.name:
        raise ValueError('Unexpected package identity')
    return package


def _bind(index, package, digest):
    name, version = package['id'], package['version']
    # Retiring a function also retires its launchers, even after a rollback.
    jobs = index.get('jobs', {}).get(name, {})
    for key, binding in list(jobs.items()):
        if binding['job'] not in package.get('automations', ()):
            del jobs[key]
    index['versions'].setdefault(name, {})[version] = digest
    for origin in set(map(_origin, package['origins'])):
        index['origins'].setdefault(origin, []).append([name, version])


def _bindings(origins, origin):
    pairs = origins.get(origin, [])
    if not isinstance(pairs, list) or not all(
            isinstance(pair, list) and len(pair) == 2 and all(isinstance(s, str) for s in pair)
            for pair in pairs):
        raise ValueError('Invalid package binding')
    return pairs


def _index(root):
    file = root / 'index.json'
    if file.is_symlink():
        raise ValueError('Unexpected site index link')
    if file.exists():
        index = json.loads(file.read_text(encoding='utf-8'))
        if not isinstance(index, dict) or not all(isinstance(index.get(k), dict)
                                                 for k in ('versions', 'origins')):
            raise ValueError('Invalid site index')
        return index
    # Stage 1 allowed loose catalogs. Adopt them on the first management operation.
    marker = root / '.install.lock'
    if marker.exists() and marker.stat().st_size:
        raise ValueError('Missing site index')
    index = {'origins': {}, 'versions': {}}
    for path in root.glob('*/*/manifest.json'):
        try:
            package = _load(_manifest(root, path.parent.parent.name, path.parent.name))
            if package['format'] == 1:
                _bind(index, package, _digest(package))
        except (ValueError, OSError):
            continue
    return index


def _publish(path, data, *, first_only=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', delete=False) as tmp:
        try:
            json.dump(data, tmp, sort_keys=True)
            tmp.flush()
            if first_only:
                try:
                    os.link(tmp.name, path)
                except FileExistsError:
                    pass  # Another alias of the same task already selected its versions.
            else:
                os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


@contextmanager
def _change():
    root = _sites()
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError('Unexpected link in site directory')
    if (root / '.install.lock').is_symlink():
        raise ValueError('Unexpected package lock link')
    with (root / '.install.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        index = _index(root)
        file = root / 'index.json'
        if not file.exists():
            # Until publication, even a crashed first install must look like the old state.
            _publish(file, index)
        if not lock.seek(0, os.SEEK_END):
            # Distinguish lost active state from a collection of loose stage 1 files.
            lock.write('index.json\n')
            lock.flush()
        yield root, index
        _publish(file, index)


def _unbind(index, name):
    if _identifier(name) not in index['versions']:
        raise ValueError('Unknown site package')
    for origin, pairs in list(index['origins'].items()):
        remaining = [pair for pair in pairs if pair[0] != name]
        if remaining:
            index['origins'][origin] = remaining
        else:
            del index['origins'][origin]


def _installed_files(root, index, name, version):
    path = _manifest(root, name, version)
    expected = index['versions'].get(name, {}).get(version)
    if not expected:
        raise ValueError('Unknown package version')
    package = _load(path)
    module = _module(path, package)
    if _digest(package, module) != expected:
        raise ValueError('Installed package changed')
    return package, module


def _job_files(root, index, binding):
    name = binding['package']
    for package, version in _bindings(index['origins'], binding['origin']):
        if package != name:
            continue
        manifest, source = _installed_files(root, index, name, version)
        if (binding['origin'] in map(_origin, manifest['origins'])
                and ('paths' not in manifest or binding['route'] in manifest['paths'])
                and binding['job'] in manifest.get('automations', ())):
            return version, source


def _step_active(root, identity):
    """Recheck an invocation across the native interpreter and the Hermes host."""
    try:
        index = _index(root)
        if index['installations'].get(identity['package']) != identity['installation']:
            return False
        files = _job_files(root, index, identity)
        return bool(files and files[0] == identity['version'])
    except (KeyError, OSError, TypeError, ValueError):
        return False


def _installed(root, index, name, version):
    return _installed_files(root, index, name, version)[0]


def _check_directory(root, index, name):
    # On a case-insensitive volume, two ids must never share a removal target.
    folder = root / _identifier(name)
    if folder.is_symlink():
        raise ValueError('Unexpected link in site directory')
    if folder.exists():
        for other in (*index['versions'], *index.get('removing', [])):
            if other != name and other.lower() == name.lower() and folder.samefile(root / other):
                raise ValueError('Site package ids share a directory')


def _finish_removal(root, index, name):
    if name in index.get('removing', []):
        folder = root / _identifier(name)
        if folder.exists():
            shutil.rmtree(folder)
        index['removing'].remove(name)


def install_site(js, path):
    """Install a format 1 JSON file or a local extension directory."""
    source = Path(path)
    manifest = source / 'manifest.json' if source.is_dir() else source
    if source.is_symlink() or manifest.is_symlink():
        raise ValueError('Unexpected link in site package')
    package = json.loads(manifest.read_text(encoding='utf-8'))
    _check_selectors(js, package)
    if package['format'] == 2 and manifest == source:
        raise ValueError('Install a format 2 extension from its directory')
    module = _module(manifest, package)
    _check_functions(package, module)
    digest = _digest(package, module)
    name, version = package['id'], package['version']
    with _change() as (root, index):
        dest = _manifest(root, name, version)
        _check_directory(root, index, name)
        _finish_removal(root, index, name)
        if version in index['versions'].get(name, {}):
            _installed(root, index, name, version)
            if index['versions'][name][version] != digest:
                raise ValueError('Use a new version for changed content')
        elif dest.exists():
            stored = _load(dest)
            if _digest(stored, _module(dest, stored)) != digest:
                raise ValueError('Another manifest occupies this version')
        else:
            folder = dest.parent.parent
            folder.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder) as stage:
                _publish(Path(stage) / 'manifest.json', package)
                if module is not None:
                    (Path(stage) / 'automation.py').write_bytes(module)
                os.replace(stage, dest.parent)
        if name in index['versions']:
            _unbind(index, name)
        else:
            index.setdefault('installations', {})[name] = uuid.uuid4().hex
        _bind(index, package, digest)
    return {'package': name, 'version': version, 'enabled': True}


def disable_site(name):
    """Keep all saved versions and immediately stop selecting this id."""
    with _change() as (_, index):
        _unbind(index, name)
        index.setdefault('revocations', {})[name] = uuid.uuid4().hex
    return {'package': name, 'enabled': False}


def remove_site(name):
    """Revoke the installation before unlinking its versions and monitor bindings."""
    with _change() as (root, index):
        _check_directory(root, index, name)
        if name not in index.get('removing', []):
            _unbind(index, name)
            del index['versions'][name]
            index.get('installations', {}).pop(name, None)
            index.get('jobs', {}).pop(name, None)
            index.setdefault('removing', []).append(name)
            # A failed cleanup must leave the installation revoked, including on retry.
            _publish(root / 'index.json', index)
        _finish_removal(root, index, name)
    return {'package': name, 'removed': True}


def list_sites():
    """List installed versions in this profile, including disabled ones."""
    index = _index(_sites())
    active = {(name, version) for pairs in index['origins'].values() for name, version in pairs}
    return [dict(package=name, version=version, enabled=(name, version) in active)
            for name, versions in index['versions'].items() for version in versions]


def restore_site(js, name, version, *, origins=None):
    """Recheck and activate an installed version."""
    with _change() as (root, index):
        package = _installed(root, index, name, version)
        _check_selectors(js, package)
        _unbind(index, name)
        if origins is not None:
            allowed = {_origin(item) for item in origins}
            if not allowed or not allowed <= {_origin(item) for item in package['origins']}:
                raise ValueError('Restore scope is not present in this version')
            package = dict(package, origins=sorted(allowed))
            index.setdefault('revocations', {})[name] = uuid.uuid4().hex
        _bind(index, package, index['versions'][name][version])
    return {'package': name, 'version': version, 'enabled': True}


def _task_bindings(index, origin):
    view = _scope_view.get()
    if view is not None:
        return view.bindings(index, origin)
    # Native calls run in fresh interpreters. The provider prefix is shared by task aliases.
    current = index['origins']
    task = re.fullmatch(r'(hc-[0-9a-f]{20})-[0-9a-f]{20}', os.environ.get('BU_NAME', ''))
    workspace = os.environ.get('BH_AGENT_WORKSPACE')
    if not task or not workspace:
        return _bindings(current, origin)
    snapshot = Path(workspace) / f'.site-packages-{task[1]}.json'
    if not snapshot.exists():
        if origin not in current:
            return []
        _publish(snapshot, dict(origins=current, installations=index.get('installations', {})), first_only=True)
    saved = json.loads(snapshot.read_text(encoding='utf-8'))
    # Older snapshots contain just the origin map and refer to untagged installations.
    versions = saved.get('origins', saved)
    enabled = {name for pairs in current.values() for name, version in pairs}
    return [(name, version) for name, version in _bindings(versions, origin)
            if name in enabled and saved.get('installations', {}).get(name) == index.get('installations', {}).get(name)]


def site_manifests(origin):
    """Read verified manifests for the task and origin without loading Python code."""
    root = _sites()
    try:
        index = _index(root)
        bindings = _task_bindings(index, origin)
    except (OSError, ValueError, TypeError, AttributeError):
        return
    for name, version in bindings:
        try:
            package = _installed(root, index, name, version)
            if origin not in map(_origin, package['origins']):
                continue
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        yield package


def packages(origin):
    """Read format 1 catalogs independently of named controls."""
    for package in site_manifests(origin):
        if package['format'] != 1:
            continue
        spec = package.get('observation')
        # Older format 1 lists used this name for standalone IDs. Preserve their ledger keys.
        if spec and 'standalone' not in spec and spec['kind'] == 'request':
            spec = dict(spec, standalone=True)
        if 'simulation' in package:
            spec = dict(spec, simulation=package['simulation'])
        yield package['id'], package['version'], _validate(package), package.get('paths'), spec


class PackageView:
    """An explicit task snapshot, shared by aliases, independent of daemon names.

    Reading a manifest checks the digest but does not import its automation.
    A revoked reference never becomes a cache miss that permits another strategy.
    """
    def __init__(self, workspace, *, binding_home=None):
        workspace = Path(workspace)
        if not workspace.is_absolute():
            raise ValueError('An absolute workspace is required')
        self.root = workspace / 'sites'
        self.binding_home = Path(binding_home if binding_home is not None else workspace).resolve()
        self.lock = RLock()
        self._snapshot = None

    @contextmanager
    def activate(self):
        if self.root.is_symlink():
            raise ValueError('Unexpected link in site directory')
        token = _scope_view.set(self)
        try:
            yield self
        finally:
            _scope_view.reset(token)

    def bindings(self, index, origin):
        with self.lock:
            if self._snapshot is None:
                # Snapshot on the first package lookup; do not copy any job inputs.
                self._snapshot = json.loads(json.dumps({
                    key: index.get(key, {}) for key in ('origins', 'installations', 'revocations', 'versions')}))
            saved = self._snapshot
        enabled = {p for pairs in index['origins'].values() for p, _ in pairs}
        result = []
        for name, version in _bindings(saved['origins'], origin):
            if (name not in enabled or any(saved[key].get(name) != index.get(key, {}).get(name)
                                           for key in ('installations', 'revocations'))
                    or saved['versions'].get(name, {}).get(version) != index['versions'].get(name, {}).get(version)):
                raise ValueError('Package revoked during task')
            result.append((name, version))
        return result

    def covers_origin(self, origin):
        """Check for a manual binding without pinning a new package snapshot or running code."""
        if _origin(origin) != origin or self.root.is_symlink():
            raise ValueError('Invalid site origin or catalog')
        return bool(_bindings(_index(self.root)['origins'], origin))

    def packages(self, origin, path):
        origin = _origin(origin)
        with self.activate():
            index = _index(self.root)
            result = []
            for name, version in self.bindings(index, origin):
                package = _installed(self.root, index, name, version)
                if origin not in map(_origin, package['origins']):
                    raise ValueError('Invalid package activation')
                if 'paths' not in package or path in package['paths']:
                    result.append(package)
            return result

    def step(self, origin, path, package, name):
        """Resolve a declared job only when both the pinned and currently active versions agree."""
        matches = [p for p in self.packages(origin, path)
                   if p['id'] == package and name in p.get('automations', ())]
        if len(matches) != 1:
            raise ValueError('Missing or conflicting automation')
        version = matches[0]['version']
        identity = dict(origin=_origin(origin), route=path, package=package, job=name, version=version,
                        installation=self._snapshot['installations'].get(package))
        current = _index(self.root)
        files = _job_files(self.root, current, identity)
        if (not files or files[0] != version or not identity['installation']
                or current.get('installations', {}).get(package) != identity['installation']):
            raise ValueError('Inactive package step')
        return identity, files[1]

    def restore(self, js, name, version, *, origins):
        with self.activate():
            return restore_site(js, name, version, origins=origins)
