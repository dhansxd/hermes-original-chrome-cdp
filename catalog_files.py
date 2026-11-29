"""Data format shared by downloaded and locally exported button catalogs."""
import json
from urllib.parse import urlsplit

PUBLIC_CATALOG = 'catalogs/original-chrome-buttons.json'


def read_catalog(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    validate_catalog(data)
    return data


def button_text(value):
    return (isinstance(value, str) and 0 < len(value) <= 100 and value == value.strip()
            and value.isprintable() and '@' not in value and '://' not in value
            and not value.startswith('/') and ' /' not in value)


def matches_target(spec, target):
    if 'card' in spec:
        return True
    name = spec['target'].casefold()
    if 'scope_depth' in spec:
        prefix, suffix = name.split('{item}')
        return target.startswith(prefix) and target.endswith(suffix) and len(target) > len(prefix) + len(suffix)
    return name == target


def origin_name(origin):
    if not isinstance(origin, str) or not origin.isascii() or any(
            char.isspace() or char in '\\%@' for char in origin):
        raise ValueError('A catalog site must be an HTTP(S) origin.')
    site = urlsplit(origin)
    if (site.scheme not in ('https', 'http') or not site.hostname
            or origin != f'{site.scheme}://{site.netloc}' or site.netloc != site.netloc.lower()):
        raise ValueError('A catalog site must be an HTTP(S) origin.')
    # Access .port to validate it before accepting this site.
    site.port
    return site.hostname


def validate_catalog(data):
    if (not isinstance(data, dict) or set(data) != {'version', 'sites'}
            or type(data['version']) is not int or data['version'] != 1
            or not isinstance(data['sites'], dict)):
        raise ValueError('Expected a version 1 Original Chrome button catalog.')
    for origin, buttons in data['sites'].items():
        origin_name(origin)
        if not isinstance(buttons, list):
            raise ValueError('A catalog site must provide a list of buttons.')
        for spec in buttons:
            if (not isinstance(spec, dict) or set(spec) - {'target', 'label', 'link', 'selector', 'opens', 'card', 'title', 'scope_depth'}
                    or not button_text(spec.get('target'))
                    or ('label' not in spec and 'selector' not in spec)
                    or ('label' in spec and not button_text(spec['label']))
                    or ('link' in spec and type(spec['link']) is not bool)
                    or (('title' in spec or 'card' in spec) and not {'title', 'card', 'selector'} <= spec.keys())
                    or ('scope_depth' in spec and (set(spec) != {'target', 'selector', 'scope_depth'}
                        or type(spec['scope_depth']) is not int or spec['scope_depth'] <= 0
                        or spec['target'].count('{item}') != 1 or spec['target'] == '{item}'))
                    or ('opens' in spec and 'selector' not in spec)
                    or any(not isinstance(spec[key], str) or not 0 < len(spec[key]) <= 512
                           or not spec[key].isprintable() for key in {'selector', 'opens', 'card', 'title'} & spec.keys())):
                raise ValueError('A catalog button must contain a target and a valid label or selector.')
    return data['sites']
