"""Public Main adapter for a single independent browser writer."""

import json
from pathlib import Path

if __package__:
    from .original_engine.harness import EngineError
    from .original_engine.task import Identity, Task
    from .original_engine.cards import Cards
    from .original_engine.channels import Channels
    from .original_engine.continuity import MAX_WAIT, bound_wait
    from .original_engine.distribution import Distribution
    from .original_engine.jobs import review, scheduled
    from .standalone import open_task
else:
    from original_engine.harness import EngineError
    from original_engine.task import Identity, Task
    from original_engine.cards import Cards
    from original_engine.channels import Channels
    from original_engine.continuity import MAX_WAIT, bound_wait
    from original_engine.distribution import Distribution
    from original_engine.jobs import review, scheduled
    from standalone import open_task

TOOL = 'original_chrome'
NATIVE_GUIDE = (
    'Untuk menjelajah dengan Original Chrome, nama alat selalu browser_exec. '
    'Hanya browser_exec yang menerima perintah. new_tab, goto_url, js dan wait_for_load adalah fungsi '
    'Python dalam parameter code, bukan alat. Tab tugas sudah disediakan oleh provider. '
    'Navigasi pertama ke situs yang belum terbuka harus memakai goto_url di tab tugas. '
    'Salin URL publik yang diminta secara persis. Jangan menambahkan langkah situs sebelum hasil navigasi diperiksa. '
    'Jika pengguna meminta tab lain, jalankan new_tab() dahulu di dalam code yang sama. '
    'Jangan sertakan kredensial dalam kode atau keluaran.\n'
    """Bentuk panggilan: {"name":"browser_exec","arguments":{"code":"# Buka situs\\ngoto_url('https://situs.invalid')"}}. """
    'Ganti alamat contoh dengan URL dari permintaan.'
)
PROMPT = (
    'Satu alat untuk semua tugas browser di Original Chrome: original_chrome. '
    'Jika situs belum terbuka, panggil original_chrome untuk membuka URL pengguna dahulu. '
    'Contoh: {"name":"original_chrome","arguments":{"action":"open","url":"https://docs.example/"}}. '
    'Salin URL asli secara persis, jangan gunakan alamat contoh. Gunakan action=new_tab jika diminta tab lain. '
    'Panggilan pertama hanya menyertakan action dan url. Tunggu hasilnya. Tombol, laporan dan pencarian ditangani dalam panggilan berikutnya. '
    'Untuk halaman yang sudah terbuka gunakan inspect, lalu capabilities. Gunakan act dengan origin, '
    'label dan bukti hasil yang tepat. Jangan menebak kontrol, mengulangi aksi yang belum pasti '
    'atau beralih alat saat gagal. Tangani dialog terlebih dahulu sesuai preferensi pengguna. '
    'Gunakan private_input hanya untuk kolom kosong yang diminta pada halaman HTTPS. '
    'Kolom terisi belum berarti berhasil masuk. Jangan masukkan nilai privat ke dalam argumen alat. '
    'Gunakan wait_for dengan proof untuk menunggu hasil verifikasi, tanpa mengirim ulang.'
)
SCHEMA = {
    'name': TOOL,
    'description': 'Browse websites in the selected original Chrome. Primary browser in independent mode.',
    'parameters': {
        'type': 'object',
        'properties': {
            'action': {
                'type': 'string',
                'enum': [
                    'open',
                    'new_tab',
                    'inspect',
                    'capabilities',
                    'act',
                    'catalog',
                    'private_input',
                    'wait_for',
                ],
            },
            'url': {
                'type': 'string',
                'description': 'Public HTTP(S) address, required for open and new_tab.',
            },
            'target': {'type': 'string', 'description': 'Owned tab ID for inspect.'},
            'proof': {
                'type': 'object',
                'description': 'For wait_for or automatic verification after private_input. Same HTTPS site and account; match an expected heading or status.',
                'properties': {
                    **{k: {'type': 'string'} for k in ('origin', 'expect', 'account')},
                    'seconds': {'type': 'integer', 'minimum': 1, 'maximum': MAX_WAIT},
                },
                'required': ['origin', 'expect'],
                'additionalProperties': False,
            },
            'private': {
                'type': 'object',
                'description': 'Public destination metadata only. Never put a secret value here.',
                'properties': {
                    **{
                        k: {'type': 'string'}
                        for k in ('origin', 'field', 'confirmation', 'account', 'label', 'project')
                    },
                    'kind': {
                        'type': 'string',
                        'enum': ['password', 'otp', 'pin', 'passphrase', 'api_key', 'token'],
                    },
                    'purpose': {
                        'type': 'string',
                        'enum': ['login', 'signup', 'verification', 'document', 'settings'],
                    },
                },
                'required': ['origin', 'field', 'kind', 'purpose'],
                'additionalProperties': False,
            },
            'intent': {
                'type': 'object',
                'description': 'For act: a public, non-private site goal. Never supply credentials.',
                'properties': {
                    **{
                        k: {'type': 'string'}
                        for k in (
                            'origin',
                            'action',
                            'label',
                            'expect',
                            'area',
                            'account',
                            'object',
                            'event',
                            'frame',
                        )
                    },
                    'role': {'type': 'string', 'enum': ['button', 'link']},
                    'effect': {'type': 'string', 'enum': ['navigate', 'draft', 'submit']},
                },
                'required': ['origin', 'action', 'label', 'expect'],
                'additionalProperties': False,
            },
            'catalog': {
                'type': 'object',
                'description': 'Manage local learning for this origin only on explicit request.',
                'properties': {
                    'origin': {'type': 'string'},
                    'identifier': {'type': 'integer'},
                    'operation': {
                        'type': 'string',
                        'enum': [
                            'pause',
                            'resume',
                            'restore',
                            'disable',
                            'forget',
                            'export',
                            'import',
                            'correction',
                        ],
                    },
                    'suggestions': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {k: {'type': 'string'} for k in ('variant', 'action', 'locator')},
                        },
                    },
                },
                'required': ['origin', 'operation'],
                'additionalProperties': False,
            },
            'session': {'type': 'string', 'description': 'Optional task alias.'},
        },
        'required': ['action'],
        'additionalProperties': False,
    },
}


def _delivery_surface(ctx, read, session_id):
    """Resolve a Main client without using tool arguments or mistaking a chat for the local UI."""
    platform = read('HERMES_SESSION_PLATFORM', '')
    source = read('HERMES_SESSION_SOURCE', '')
    surface = ctx.session_surface()
    current = read('HERMES_SESSION_ID', '')
    if (current and current != session_id) or read('HERMES_CRON_SESSION', ''):
        return ''
    if platform not in ('', 'local'):
        return platform if surface in ('', platform) else ''
    local = ('cli', 'tui', 'desktop')
    if surface in local:
        return surface
    if surface not in ('', 'local') or not current:
        return ''
    return source if source in local else ''


def runtime(ctx):
    root = ctx.get_config('engine_runtime')
    if not root:
        root = ctx.state.data_dir / 'engine'
    return Distribution(root)


def register_independent(ctx, provider):
    def setup(parser):
        parser.add_argument('operation', choices=['install', 'status', 'rebuild', 'rollback'])
        parser.add_argument('--wheelhouse', type=Path, help='Offline pinned wheels only')

    def manage(args):
        try:
            release = runtime(ctx)
            if args.operation in ('install', 'rebuild'):
                status = release.install(offline=args.wheelhouse, rebuild=args.operation == 'rebuild')
            elif args.operation == 'rollback':
                status = release.rollback()
            else:
                status = release.status()
        except EngineError as error:
            raise SystemExit(str(error)) from None
        except Exception:
            raise SystemExit('runtime_operation_failed') from None
        print(json.dumps({'engine': status}))
        if status not in ('installed', 'already_current', 'ready', 'rolled_back'):
            raise SystemExit(1)

    ctx.register_cli_command(
        'original-chrome-engine', 'Manage this plugin’s independent runtime', setup, manage
    )

    def scope_options(parser):
        parser.add_argument('package')
        parser.add_argument('job')
        parser.add_argument('origin')
        parser.add_argument('path')
        parser.add_argument('effect', choices=['navigate', 'draft', 'submit', 'scheduled', 'revoke'])
        parser.add_argument('--model-field', action='append', default=[])

    def scope_action(args):
        try:
            review(
                ctx.state.data_dir,
                args.origin,
                args.path,
                args.package,
                args.job,
                args.effect,
                fields=args.model_field,
            )
        except Exception:
            raise SystemExit('site_contract_not_updated') from None
        print(json.dumps({'status': 'updated'}))

    ctx.register_cli_command(
        'original-chrome-scope', 'Review one installed site operation', scope_options, scope_action
    )

    mode = ctx.get_config('execution_mode')

    def instructions(info):
        from hermes_cli.config import load_config_readonly

        selected = load_config_readonly().get('browser', {}).get('cloud_provider')
        if selected != provider.name or not provider.is_available():
            return ''
        return PROMPT if mode == 'independent' else NATIVE_GUIDE

    ctx.register_system_prompt_section('original-chrome.mode', instructions)
    if mode != 'independent':
        return

    def run_bound_job(kind, package, identifier, binding, attempt, complete, track):
        import os

        workspace = ctx.state.data_dir
        who = Identity(workspace, attempt, attempt, binding['device'], binding['profile'])
        provider.require_device(who.device)
        with open_task(
            who,
            runtime(ctx).root,
            provider.data,
            desktop=provider.desktop(who.device),
            selected_device=provider.default_device,
        ) as task:
            return scheduled(
                task,
                kind,
                package,
                identifier,
                binding,
                home=os.environ['HERMES_HOME'],
                complete=complete,
                track=track,
            )

    provider.run_bound_job = run_bound_job

    channels = Channels(lambda: ctx.get_config('private_telegram'), ctx.post_message)
    ctx.on_unload(channels.close)

    def execute(args, task_id='', session_id='', **kwargs):
        try:
            if 'url' in args:
                from tools.url_safety import is_safe_url

                if not isinstance(args['url'], str) or not is_safe_url(args['url']):
                    raise EngineError('host_url_refused')
            name = args.get('session')
            with provider.lock:
                choice = provider.profile_choices.get(provider.profile_routes.get(name))
                if (
                    provider.unloading
                    or not task_id
                    or not session_id
                    or not choice
                    or choice.finished
                    or choice.switching
                    or choice.parked
                    or choice.writer != TOOL
                    or choice.browser_name != name
                    or name in provider.finishing
                    or provider.owners.get(name) != choice.owner
                    or choice.owner[:2] != (task_id, session_id)
                ):
                    raise EngineError('task_not_admitted')
                if provider.waiting.get(session_id):
                    raise EngineError('task_waiting')
                provider.require_device(choice.device)
                task = provider.independent.get(name)
                if task is None:
                    python = runtime(ctx).python()
                    identity = Identity(
                        ctx.state.data_dir, session_id, name, choice.device, choice.profile.id
                    )
                    session = provider.allocate_independent(choice)
                    task = provider.independent[name] = Task(identity, python, session)
                task.router.dialog_preferences = ctx.get_config('dialog_preferences') or {}
                limit = ctx.get_config('site_wait_seconds')
                if limit is not None:
                    task.engine.dialog_wait = limit if type(limit) is int and 1 <= limit <= MAX_WAIT else 0
            # A frozen page can thaw after the host's last wait event. Only a new
            # admitted check can release that hold; do not retry a previous operation.
            if task.phase == 'waiting' and not provider.resume_waiter(task):
                raise EngineError('task_waiting')
            if args.get('action') in ('private_input', 'wait_for'):
                from gateway.session_context import get_session_env

                observe = args['action'] == 'wait_for'
                field = 'proof' if observe else 'private'
                if set(args) - {'action', field, 'session', 'proof'} or (
                    'proof' in args and not isinstance(args['proof'], dict)
                ):
                    raise EngineError('invalid_private_request')
                proof = args.get('proof')
                if observe or proof is not None:
                    proof = bound_wait(proof, ctx.get_config('site_wait_seconds'))
                return json.dumps(
                    channels.run(
                        task,
                        proof if observe else args.get(field),
                        observe=observe,
                        proof=None if observe else proof,
                        platform=_delivery_surface(ctx, get_session_env, session_id),
                        actor=get_session_env('HERMES_SESSION_ACTOR_ID', ''),
                        chat_id=get_session_env('HERMES_SESSION_CHAT_ID', ''),
                        chat_type=get_session_env('HERMES_SESSION_CHAT_TYPE', ''),
                    )
                )
            result = task.perform(
                args.get('action'),
                url=args.get('url'),
                target=args.get('target'),
                intent=args.get('intent'),
                catalog=args.get('catalog'),
            )
        except EngineError as error:
            result = dict(success=False, executor='independent', error=str(error))
        except Exception:
            result = dict(success=False, executor='independent', error='execution_unconfirmed')
        return json.dumps(result)

    ctx.register_tool(
        name=TOOL, toolset='browser', schema=SCHEMA, handler=execute, check_fn=provider.is_available
    )

    provider.private_cards = Cards()
    ctx.register_sdk_button(Cards.prefix, provider.private_cards.press)
    ctx.on_unload(provider.private_cards.close)
