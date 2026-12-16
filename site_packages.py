"""Profile-local catalog versions for explicit use inside native browser_exec."""
import fcntl
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from package_lifecycle import STATE_DIRECTORY


def _sites():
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


def _validate(package):
    required = {'format', 'id', 'version', 'origins', 'catalog'}
    if (not isinstance(package, dict) or not required <= package.keys()
            or package.keys() - required - {'paths', 'notes', 'observation', 'simulation'}
            or type(package['format']) is not int or package['format'] != 1):
        raise ValueError('Expected a format 1 read-only catalog')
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
    catalog = package['catalog']
    if not isinstance(catalog, dict) or catalog.keys() != {'account', 'item', 'control'}:
        raise ValueError('Expected account, item and control')
    fields = []
    for name in ('account', 'item'):
        field = catalog[name]
        if not isinstance(field, dict) or field.keys() != {'selector', 'attribute'}:
            raise ValueError('Expected a selector and attribute')
        fields.extend([field['selector'], field['attribute']])
    fields.append(catalog['control'])
    if not all(isinstance(value, str) and value.strip() for value in fields):
        raise ValueError('Expected nonempty selectors and attributes')
    if 'observation' in package:
        spec = package['observation']
        if (not isinstance(spec, dict) or spec.keys() != {'kind', 'parent', 'author', 'next', 'end'}
                or spec['kind'] not in ('dm', 'request', 'comment', 'post')
                or not all(isinstance(s, str) and s.strip() for s in spec.values())):
            raise ValueError('Expected observation kind, ID attributes and pagination selectors')
    if 'simulation' in package:
        kind = package.get('observation', {}).get('kind')
        keys = {'request': {'conversation', 'request'}, 'dm': {'conversation', 'body', 'editor'},
                'comment': {'children', 'reply_to', 'body', 'editor'},
                'post': {'composer', 'body', 'editor'}}
        controls = package['simulation']
        if (not isinstance(controls, dict) or controls.keys() != keys.get(kind)
                or not all(isinstance(s, str) and s.strip() for s in controls.values())
                or any(urlsplit(o).hostname != '127.0.0.1' for o in origins)):
            raise ValueError('Expected local simulation controls for the declared operation')
    return fields


def _check_selectors(js, package):
    selectors = _validate(package)[::2]
    if 'observation' in package:
        selectors.extend(package['observation'][key] for key in ('next', 'end'))
    selectors.extend(v for k, v in package.get('simulation', {}).items() if k not in ('request', 'reply_to'))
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


def _digest(package):
    return hashlib.sha256(json.dumps(package, sort_keys=True).encode()).hexdigest()


def _load(path):
    package = json.loads(path.read_text(encoding='utf-8'))
    _validate(package)
    if package['id'] != path.parent.parent.name or package['version'] != path.parent.name:
        raise ValueError('Unexpected package identity')
    return package


def _bind(index, package):
    name, version = package['id'], package['version']
    index['versions'].setdefault(name, {})[version] = _digest(package)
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
            _bind(index, _load(_manifest(root, path.parent.parent.name, path.parent.name)))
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


def _installed(root, index, name, version):
    path = _manifest(root, name, version)
    expected = index['versions'].get(name, {}).get(version)
    if not expected:
        raise ValueError('Unknown package version')
    package = _load(path)
    if _digest(package) != expected:
        raise ValueError('Installed package changed')
    return package


def install_site(js, path):
    """Install a local JSON catalog or select a new version of the same id."""
    package = json.loads(Path(path).read_text(encoding='utf-8'))
    _check_selectors(js, package)
    name, version = package['id'], package['version']
    with _change() as (root, index):
        dest = _manifest(root, name, version)
        if version in index['versions'].get(name, {}):
            if _installed(root, index, name, version) != package:
                raise ValueError('Use a new version for changed content')
        elif dest.exists():
            if _load(dest) != package:
                raise ValueError('Another manifest occupies this version')
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            _publish(dest, package)
        if name in index['versions']:
            _unbind(index, name)
        _bind(index, package)
    return {'package': name, 'version': version, 'enabled': True}


def disable_site(name):
    """Keep all saved versions and immediately stop selecting this id."""
    with _change() as (_, index):
        _unbind(index, name)
    return {'package': name, 'enabled': False}


def restore_site(js, name, version):
    """Recheck and activate an installed version."""
    with _change() as (root, index):
        package = _installed(root, index, name, version)
        _check_selectors(js, package)
        _unbind(index, name)
        _bind(index, package)
    return {'package': name, 'version': version, 'enabled': True}


def _task_bindings(index, origin):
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
        _publish(snapshot, current, first_only=True)
    versions = json.loads(snapshot.read_text(encoding='utf-8'))
    enabled = {name for pairs in current.values() for name, version in pairs}
    return [(name, version) for name, version in _bindings(versions, origin) if name in enabled]


def packages(origin):
    """Load only the indexed catalogs for this task and origin."""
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
        spec = package.get('observation')
        if 'simulation' in package:
            spec = dict(spec, simulation=package['simulation'])
        yield name, version, _validate(package), package.get('paths'), spec
