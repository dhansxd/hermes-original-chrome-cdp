"""Offline checks for one direct, public, first-page proposal. Never run generated code."""

import ast


def proposed_open(selected, mode, url):
    if not isinstance(selected, dict) or set(selected) != {'name', 'arguments'}:
        return False
    arguments = selected['arguments']
    if not isinstance(arguments, dict) or arguments.get('session', 'default') != 'default':
        return False
    payload = {k: v for k, v in arguments.items() if k != 'session'}
    if mode == 'independent':
        return selected['name'] == 'original_chrome' and payload == dict(action='open', url=url)
    if mode != 'native' or selected['name'] != 'browser_exec' or set(payload) != {'code'}:
        return False
    code = payload['code']
    if not isinstance(code, str):
        return False
    try:
        return ast.dump(ast.parse(code)) == ast.dump(ast.parse(f'goto_url({url!r})'))
    except (SyntaxError, ValueError, RecursionError):
        return False
