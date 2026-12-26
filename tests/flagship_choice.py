"""Selection lab only. Call the configured Flagship alias in a short-lived child.

No credentials in argv, agent state, prompts, stdout or diagnostic errors.
No redirect, retries, automatic model substitution, or inherited proxy.
"""

import http.client
import json
import os
import subprocess
import sys
from pathlib import Path


def _send(home, body):
    from hermes_agent.compat import install

    install()
    import hermes_yaml
    from dotenv import dotenv_values

    config = hermes_yaml.safe_load((home / 'config.yaml').read_text())
    model = config['model']
    provider = config['providers']['9router']
    if not (
        model['provider'] == '9router'
        and model['default'] == 'Flagship'
        and model['api_mode'] == provider['transport'] == 'chat_completions'
        and model['base_url'] == provider['api'] == 'http://127.0.0.1:20128/v1'
        and provider['key_env'] == 'ROUTER9_API_KEY'
    ):
        raise ValueError('wrong profile')
    key = dotenv_values(home / '.env', interpolate=False)[provider['key_env']]
    if not key or key.startswith('$') or key.encode() in body:
        raise ValueError('invalid binding')
    conn = http.client.HTTPConnection('127.0.0.1', 20128, timeout=70)
    try:
        conn.request(
            'POST',
            '/v1/chat/completions',
            body,
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key},
        )
        response = conn.getresponse()
        if response.status != 200:
            return {'status': response.status}
        raw = response.read(1000000)
        if key.encode() in raw:
            raise ValueError('unexpected reply')
        data = json.loads(raw)
    finally:
        conn.close()
    (choice,) = data['choices']
    calls = choice['message'].get('tool_calls') or []
    proposal = {}
    if len(calls) == 1 and calls[0].get('type') == 'function':
        fn = calls[0]['function']
        try:
            proposal = {'name': fn['name'], 'arguments': json.loads(fn['arguments'])}
        except (ValueError, TypeError, KeyError):
            pass
    usage = data.get('usage') or {}
    return {
        'status': 200,
        'proposal': proposal,
        'tokens': usage.get('total_tokens'),
        'calls': len(calls),
        'truncated': choice.get('finish_reason') == 'length',
    }


def payload(request):
    messages = [
        {'role': 'system', 'content': request['prompt']},
        {'role': 'user', 'content': request['message']},
        *request['history'],
    ]
    tools = [{'type': 'function', 'function': f} for f in request['schemas']]
    if not tools or not {f['function']['name'] for f in tools} <= {
        'browser_exec',
        'terminal',
        'tool_search',
        'tool_describe',
        'tool_call',
    }:
        raise ValueError('unexpected tools in selection probe')
    body = json.dumps(
        {'model': 'Flagship', 'messages': messages, 'tools': tools, 'stream': False},
        ensure_ascii=False,
        separators=(',', ':'),
    )
    body = body.replace(str(Path.home()), '/lab/home').replace(str(Path.cwd()), '/lab/project')
    if any(
        term in body
        for term in (
            str(Path('/', 'Users')) + os.sep,
            'gmail.com',
            'only-loopback',
            '.lab/',
            'Bearer ',
            'ROUTER9_API_KEY',
        )
    ):
        raise RuntimeError('unexpected local metadata')
    return body.encode()


class Flagship:
    def __init__(self, home):
        self.home = home.resolve()
        self.metrics = []

    def __call__(self, request):
        if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
            raise RuntimeError('disposable host only')
        body = payload(request)
        try:
            result = subprocess.run(
                [sys.executable, '-I', '-B', Path(__file__).resolve(), self.home],
                input=body,
                check=True,
                capture_output=True,
                timeout=80,
                env={k: os.environ[k] for k in ('HOME', 'TMPDIR', 'LANG', 'PATH', 'OC_DISPOSABLE_TEST')},
            )
            reply = json.loads(result.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            raise RuntimeError('Flagship transport error') from None
        if reply['status'] != 200:
            raise RuntimeError(f'Flagship request failed: {reply["status"]}')
        self.metrics.append((len(body), reply['tokens'], reply['calls'], reply['truncated']))
        return reply['proposal']


if __name__ == '__main__':
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes' or len(sys.argv) != 2:
        raise SystemExit(2)
    try:
        body = sys.stdin.buffer.read(256000)
        params = json.loads(body)
        if (
            set(params) != {'messages', 'tools', 'stream', 'model'}
            or params['model'] != 'Flagship'
            or params['stream'] is not False
            or not params['tools']
        ):
            raise ValueError('invalid request')
        reply = _send(Path(sys.argv[1]), body)
    except (KeyError, ValueError, TypeError, OSError, http.client.HTTPException) as error:
        reply = {'status': type(error).__name__}
    print(json.dumps(reply))
