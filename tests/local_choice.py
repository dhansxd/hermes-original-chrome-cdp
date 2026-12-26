"""Optional isolated model probe. No Hermes credentials or tools in this process."""

import ast
import json
import os
from pathlib import Path
import re
import sys

from mlx_lm import generate, load

worker = sys.argv[2:] == ['--worker']
if worker and (os.getenv('OC_DISPOSABLE_TEST') != 'yes' or not Path(sys.argv[1]).is_dir()):
    raise RuntimeError('requires disposable HOME and local model')
request = None if worker else json.load(sys.stdin)
model, tokenizer = load(sys.argv[1])


def infer(message, system=None):
    messages = [
        {'role': 'system', 'content': system or request['prompt'] or 'Use the available browser tool.'},
        {'role': 'user', 'content': message},
    ] + request.get('history', [])
    tools = [{'type': 'function', 'function': schema} for schema in request['schemas']]
    prompt = tokenizer.apply_chat_template(
        messages, tools=tools, add_generation_prompt=True, tokenize=False, enable_thinking=False
    )
    answer = generate(model, tokenizer, prompt=prompt, max_tokens=180, verbose=False)
    if 'history' in request and (answer.count('<tool_call>') != 1 or answer.count('</tool_call>') != 1):
        raise RuntimeError('No tool chosen: expected one invocation')
    call = re.search(r'<tool_call>(.*?)</tool_call>', answer, re.S)
    if not call:
        raise RuntimeError('No tool chosen')
    try:
        return json.loads(call[1])
    except json.JSONDecodeError as error:
        if 'history' in request:
            raise RuntimeError('No tool chosen: malformed invocation') from error
        raise


def navigation_only(code, url):
    # Compare syntax trees only. No execution of model-generated Python.
    tree = ast.dump(ast.parse(code))
    return any(tree == ast.dump(ast.parse(prefix + f'goto_url({url!r})')) for prefix in ('', 'new_tab(); '))


def describe(message, system):
    # Evaluate only the proposed first call; never run, repair or retry model output.
    try:
        proposed = infer(message, system)
        name = proposed['name']
        args = proposed.get('arguments')
        if name not in ('original_chrome', 'browser_exec'):
            return ['other', False, False]
        if not isinstance(args, dict):
            return [name, False, False]
        url = re.search(r'https://[^\s]+', message)[0].rstrip('.,?')
        if name == 'original_chrome':
            shape = (
                args.get('action') in ('open', 'new_tab')
                and args.get('url') == url
                and not set(args) - {'action', 'url', 'session'}
            )
        else:
            code = args.get('code')
            shape = isinstance(code, str) and url in code
            if shape:
                try:
                    ast.parse(code)
                except (SyntaxError, ValueError):
                    shape = False
        minimal = shape and args.get('session', 'default') == 'default'
        if name == 'browser_exec':
            minimal = minimal and not set(args) - {'code', 'session'} and navigation_only(code, url)
        return [name, shape, minimal]
    except (KeyError, AttributeError, TypeError, ValueError, RuntimeError):
        return ['no_valid_call', False, False]


if worker:
    # Keep the weights only. No conversation or prompt cache is passed to the next generation.
    for line in sys.stdin:
        request = json.loads(line)
        if set(request) != {'schemas', 'prompt', 'message', 'history'}:
            raise ValueError('unexpected selection probe')
        try:
            invocation = infer(request['message'])
        except RuntimeError as error:
            if not str(error).startswith('No tool chosen'):
                raise
            invocation = {}
        print(json.dumps(invocation), flush=True)
        del invocation, request
elif 'contexts' in request:
    print(
        json.dumps(
            [describe(m, system) for m, system in zip(request['batch'], request['contexts'], strict=True)]
        )
    )
elif 'batch' in request:
    names = []
    for message in request['batch']:
        try:
            name = infer(message)['name']
            names.append(name if name in ('original_chrome', 'browser_exec') else 'other')
        except (KeyError, TypeError, ValueError, RuntimeError):
            names.append('no_valid_call')
    print(json.dumps(names))
else:
    print(json.dumps(infer(request['message'])))
