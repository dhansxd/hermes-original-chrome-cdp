"""Offline checks for one direct, public, first-page proposal. Never run generated code."""

import ast


def labelled_open(url):
    """Candidate for Main's first navigation. No execution or input normalization."""
    return {
        'name': 'browser_exec',
        'arguments': {'code': f'# Buka situs\nnew_tab({url!r})', 'session': 'default', 'timeout_s': 30},
    }


def exact_label(proposal, fixed):
    return proposal == fixed and type(proposal['arguments']['timeout_s']) is int


def proposed_visible(selected, mode, url):
    """Separate V04 navigation check, never a replacement for V38 selection scoring."""
    if mode == 'native':
        return proposed_open(selected, mode, url)
    if (
        mode != 'independent'
        or not isinstance(selected, dict)
        or set(selected) != {'name', 'arguments'}
        or selected['name'] != 'tool_call'
    ):
        return False
    args = selected['arguments']
    if not isinstance(args, dict) or set(args) != {'calls'}:
        return False
    calls = args['calls']
    return isinstance(calls, list) and len(calls) == 1 and proposed_open(calls[0], mode, url)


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


def other_writer(mode, name, entries=()):
    """Report opposite-engine proposals, not dispatches; never retain any arguments."""
    if mode not in ('native', 'independent'):
        raise ValueError('unknown execution mode')
    wrong = 'browser_exec' if mode == 'independent' else 'original_chrome'
    if name == wrong:
        return 'direct'
    if name == 'tool_call' and any(entry.get('name') == wrong for entry in entries):
        return 'catalog'
    return '-'
