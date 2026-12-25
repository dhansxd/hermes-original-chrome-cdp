"""Optional isolated model probe. No Hermes credentials or tools in this process."""

import json
import re
import sys

from mlx_lm import generate, load

request = json.load(sys.stdin)
model, tokenizer = load(sys.argv[1])


def infer(message):
    messages = [
        {'role': 'system', 'content': request['prompt'] or 'Use the available browser tool.'},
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


if 'batch' in request:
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
