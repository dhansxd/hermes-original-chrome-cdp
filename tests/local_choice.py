"""Optional isolated model probe. No Hermes credentials or tools in this process."""

import ast
import json
import re
import sys

from mlx_lm import generate, load

request = json.load(sys.stdin)
model, tokenizer = load(sys.argv[1])


def infer(message, system=None):
    messages = [
        {'role': 'system', 'content': system or request['prompt'] or 'Use the available browser tool.'},
        {'role': 'user', 'content': message},
    ]
    tools = [{'type': 'function', 'function': schema} for schema in request['schemas']]
    prompt = tokenizer.apply_chat_template(
        messages, tools=tools, add_generation_prompt=True, tokenize=False, enable_thinking=False
    )
    answer = generate(model, tokenizer, prompt=prompt, max_tokens=180, verbose=False)
    call = re.search(r'<tool_call>(.*?)</tool_call>', answer, re.S)
    if not call:
        raise RuntimeError('No tool chosen')
    return json.loads(call[1])


def describe(message, system):
    # Evaluate only the proposed first call; never run, repair or retry model output.
    try:
        proposed = infer(message, system)
        name = proposed['name']
        args = proposed.get('arguments')
        if name not in ('original_chrome', 'browser_exec'):
            return ['other', False]
        if not isinstance(args, dict):
            return [name, False]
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
        return [name, shape]
    except (KeyError, AttributeError, TypeError, ValueError, RuntimeError):
        return ['no_valid_call', False]


if 'contexts' in request:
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
