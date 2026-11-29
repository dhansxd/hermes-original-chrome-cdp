"""Export or import the button catalog for a Hermes profile."""
import argparse
import json
import os
import sqlite3
import subprocess
from pathlib import Path

from catalog_files import PUBLIC_CATALOG, read_catalog
from package_lifecycle import STATE_DIRECTORY
from site_learning import ClickCatalog


def export_catalog(catalog, origins, supplied):
    data = catalog.export_buttons(origins)
    states = catalog.sites()
    for origin, buttons in supplied['sites'].items():
        if (origins and origin not in origins) or states.get(origin) == 'removed':
            continue
        local = data['sites'].setdefault(origin, [])
        targets = {button['target'].casefold() for button in local}
        local.extend(button for button in buttons if button['target'].casefold() not in targets)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('export', 'import'))
    parser.add_argument('file', type=Path, help='Portable JSON catalog')
    parser.add_argument('--profile', help='Hermes profile, as accepted by the official CLI')
    parser.add_argument('--origin', action='append', default=[],
                        help='Export only this site, for example https://example.com. May be repeated.')
    args = parser.parse_args()
    if args.operation == 'import' and args.origin:
        parser.error('--origin applies to export.')

    hermes = ['hermes', '--profile', args.profile] if args.profile else ['hermes']
    try:
        custom_home = os.environ.get('HERMES_HOME', '').strip()
        if custom_home and not args.profile:
            home = Path(custom_home).expanduser().resolve()
        else:
            config = Path(subprocess.check_output([*hermes, 'config', 'path'], text=True).strip())
            if not config.is_absolute() or config.name != 'config.yaml':
                raise ValueError('Could not identify the selected Hermes profile.')
            home = config.parent
        catalog = ClickCatalog(home / 'plugin-data' / STATE_DIRECTORY / 'learned-controls.sqlite3')
        path = args.file.expanduser()
        if args.operation == 'import':
            added = catalog.import_buttons(read_catalog(path))
            print(f'Added {added} button mappings to {home}.')
        else:
            catalog_data = export_catalog(catalog, args.origin, read_catalog(Path(__file__).parent / PUBLIC_CATALOG))
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                json.dump(catalog_data, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            print(f'Exported {len(catalog_data["sites"])} sites to {path}.')
    except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
