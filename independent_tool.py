"""Public Main adapter for a single independent browser writer."""

import json
from pathlib import Path

if __package__:
    from .relay import RetainedTargetLost
    from .original_engine.harness import EngineError
    from .original_engine.task import Identity, Task
    from .original_engine.channels import Channels
    from .original_engine.telegram_private import TelegramButtons
    from .original_engine.continuity import MAX_WAIT, bound_wait, wait_for
    from .original_engine.distribution import Distribution
    from .original_engine.jobs import review, scheduled
    from .standalone import open_task
else:
    from relay import RetainedTargetLost
    from original_engine.harness import EngineError
    from original_engine.task import Identity, Task
    from original_engine.channels import Channels
    from original_engine.telegram_private import TelegramButtons
    from original_engine.continuity import MAX_WAIT, bound_wait, wait_for
    from original_engine.distribution import Distribution
    from original_engine.jobs import review, scheduled
    from standalone import open_task

TOOL = 'original_chrome'
SESSION_HELP = (
    'Use the same session in chrome_profiles and original_chrome. Default: default. '
    'For a new task use an alias of 1–64 ASCII letters, digits, underscores or hyphens, no spaces. '
    'For a retained window use the exact session ID returned by list_windows.'
)
NATIVE_GUIDE = (
    'Untuk menjelajah dengan Original Chrome, gunakan browser_exec. '
    'new_tab dan goto_url adalah fungsi Python di dalam code, bukan nama alat. '
    'Untuk URL pengguna pada navigasi pertama sesi baru, termasuk permintaan tab baru, '
    'ikuti format ini persis (label UI lalu satu perintah): '
    """{"name":"browser_exec","arguments":{"code":"# Buka situs\\nnew_tab('URL')","session":"default","timeout_s":30}}. """
    'Ganti hanya URL dengan alamat lengkap dari permintaan sebagai string Python yang di-escape. '
    'Pertahankan nama sesi jika ditentukan. Jangan buka tab kosong terpisah. '
    'Tunggu hasil. Pada panggilan berikutnya, periksa halaman dengan wait_for_load() sebelum langkah lain. '
    'Untuk sesi yang sudah berjalan, gunakan goto_url pada tab aktif atau new_tab(url) jika diminta tab lain. '
    'Jangan sertakan kredensial dalam kode atau keluaran.'
)
PROMPT = (
    'Hanya gunakan original_chrome untuk aksi halaman. Jangan beralih ke mesin lain jika gagal. '
    'Untuk setup atau kendala konfigurasi, baca skill_view(name="original-chrome-default:chrome-profiles", '
    'file_path="references/setup.md"). '
    'Panggil original_chrome langsung bila tersedia sebagai fungsi. Bila ada di katalog, gunakan tool_call '
    'dengan calls=[{"name":"original_chrome","arguments":{"action":"open","url":"https://docs.example/"}}]. '
    'Gunakan tool_search bila nama alat belum terlihat, tool_describe bila parameternya belum diketahui. '
    'Jika alat tidak tersedia, berhenti dan laporkan. '
    'Salin URL asli secara persis, jangan gunakan alamat contoh. Gunakan action=new_tab jika diminta tab lain. '
    'Langkah navigasi hanya menyertakan action dan url. Tunggu hasilnya. Tombol, laporan dan pencarian ditangani dalam panggilan berikutnya. '
    'Untuk menunggu bukti di tab aktif, kirim action=wait_for dan objek proof saja '
    '(origin, expect, opsional seconds dan account). Jangan sertakan target atau url. Pertahankan session bila bernama. '
    'Untuk menutup jendela tugas biasa cukup akhiri giliran, tanpa close_window. '
    'Bila diminta tetap terbuka atau menunggu langkah pengguna, panggil chrome_profiles action=keep_window '
    'pada sesi yang sama sebelum menjawab. Periksa hasilnya. Untuk jendela tersimpan, gunakan chrome_profiles '
    'action=list_windows lalu pakai ID session hasilnya untuk original_chrome action=inspect saat melanjutkan '
    'atau chrome_profiles action=close_window bila diminta menutup. '
    'Gunakan inspect untuk memeriksa tab. Katalog tab aktif cukup '
    '{"action":"capabilities"}. Untuk kontrol aplikasi Chrome (bukan halaman), gunakan act dengan '
    'intent={"surface":"chrome","action":"read_controls"} pada sesi tugas. Pakai label persis: press untuk tombol, '
    'menu untuk jalur menu, fill dengan parameters.value nonprivat untuk bidang, atau scroll dengan '
    'parameters.direction untuk area gulir. Periksa hasil di jendela yang sama. '
    'Pada capabilities dan act, target opsional untuk memastikan tab yang sama, bukan berpindah tab. '
    'Jika sesi bernama, tambahkan session yang sama. Untuk baca publik langsung gunakan origin dari hasil terbaru '
    '(state.origin atau origin), atau capabilities jika belum ada. Setelah pengalihan, baca tujuan tanpa klik ulang. '
    'Automations adalah deklarasi; '
    'cocokkan interactive_effects sebelum menjalankan otomasi. Gunakan otomasi atau kontrol yang cocok langsung. '
    'Untuk rangkaian terverifikasi, gunakan recipe dari capabilities dan parameters per langkah. '
    'Jika belum cukup, kirim steps lengkap. Jangan ulangi langkah yang sudah selesai. '
    'Untuk melihat kolom, editor, tombol dan tautan publik, gunakan act dengan intent.action=read_controls, '
    'effect=read dan origin. Tambahkan label untuk menyaring nama. compact=true memberi ref tombol/tautan '
    'untuk navigasi dan snapshot untuk since. Bila acuan usang, periksa pilihan baru. '
    'point=[x,y] adalah titik terlihat di viewport '
    'saat ini (piksel CSS), untuk helper CLI click_at_xy atau scroll. Baca ulang setelah gulir atau perubahan tampilan. '
    'Untuk mengetik teks biasa dengan type_text, pastikan focused pada bidang yang dituju dan periksa hasilnya. '
    'Untuk klik navigasi lewat act, isi intent '
    'dengan origin, action, effect=navigate, role (button atau link) dan label yang terlihat, tanpa selector atau helper. '
    'Saat menjelajah tanpa tahu hasilnya, hilangkan expect, klik sekali lalu periksa read_page atau read_controls. '
    'Jangan menebak: judul yang sudah tampil membuat klik dilewati. Jika tahu hasil tujuan, isi expect dengan judul atau status baru. '
    'Bila hasilnya kontrol yang muncul, isi expect dengan nama persisnya '
    'dan expect_role dengan link atau button. Jika menu tampil di depan, baca kontrolnya tanpa mengeklik ulang. '
    'Cek kondisi terkini, lewati langkah yang sudah selesai. Untuk membaca isi publik: act dengan intent.effect=read, '
    'expect=ready, action=read_page. read_controls bukan daftar lengkap. '
    'Untuk perintah Browser Use CLI langsung, '
    'pakai act dengan intent.cli saja (helper beserta args/kwargs atau code Python; print hasil). '
    'Tidak perlu membuka situs, mendaftarkan tombol, menebak hasil atau memasang paket lebih dulu. '
    'Untuk dialog JavaScript gunakan page_info dan CDP pada tab yang memunculkannya. '
    'executed berarti perintah selesai, bukan bukti hasil situs. Jangan ulangi aksi yang belum pasti. '
    'Untuk aksi terpantau, sertakan efek dan bukti situs sesuai permintaan. '
    'Jika diminta melihat jendela agent di Telegram, gunakan action=live_browser.'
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
                    'live_browser',
                    'wait_for',
                ],
            },
            'url': {
                'type': 'string',
                'description': 'Chrome navigation URL for open or new_tab, including browser pages and local files.',
            },
            'target': {
                'type': 'string',
                'description': 'Owned tab ID for inspect, capabilities or act.',
            },
            'proof': {
                'type': 'object',
                'description': 'For wait_for. Match the expected heading, status, or account menu with the exact account on the same HTTPS site.',
                'properties': {
                    **{k: {'type': 'string'} for k in ('origin', 'expect', 'account')},
                    'seconds': {'type': 'integer', 'minimum': 1, 'maximum': MAX_WAIT},
                },
                'required': ['origin', 'expect'],
                'additionalProperties': False,
            },
            'intent': {
                'type': 'object',
                'description': 'For named controls use origin, action and label. For Browser Use CLI, cli alone suffices. Optional expect checks an observable result.',
                'properties': {
                    'surface': {
                        'type': 'string', 'enum': ['page', 'chrome'],
                        'description': 'Default page. For Chrome application UI use chrome: read_controls lists buttons (press), fields (fill), scroll_areas (scroll) and menus (menu). Exact label or menu path; same session, no site origin.',
                    },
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
                    'name': {'type': 'string', 'description': 'Public account name for a two-tab check. On surface chrome only: stable action name for an app control or menu shortcut, without personal text. Supply the exact label first; after confirmation reuse the name without a label.'},
                    'profile_target': {
                        'type': 'string',
                        'description': 'For a two-tab read or draft, the separate same-site profile tab of this task. Include account and name.',
                    },
                    'role': {'type': 'string', 'description': 'Use button or link with its visible label for direct navigation, even without a site package. For CLI use the upstream role.'},
                    'expect_role': {'enum': ['link', 'button'], 'type': 'string', 'description': 'Only for public navigation or interaction: expect names a visible control instead of a heading or status.'},
                    'compact': {'type': 'boolean', 'description': 'Optional read_controls snapshot with short refs for visible public buttons and links.'},
                    'columns': {
                        'type': 'object', 'additionalProperties': {'type': 'string'},
                        'description': 'Optional public read projection on a JSON record or list from read_page, CLI or JSON from an installed step. Map field names to string, integer, number, boolean, array, object or null. Append ? to allow null. Check complete and issues.',
                    },
                    'since': {'type': 'string', 'description': 'Prior snapshot from the same read_controls query. If delta=true, merge changed rows by zero-based index. Otherwise use the new list.'},
                    'ref': {'type': 'string', 'description': 'Current snapshot ref instead of label for a named public navigation in this tab, frame and area. On stale_reference inspect fresh controls; never replay an uncertain action.'},
                    'cli': {
                        'type': 'object',
                        'description': 'On this task tab use either code or a helper with its original arguments. Never replay uncertain actions.',
                        'properties': {
                            'code': {'type': 'string', 'description': 'Python as accepted by Browser Use CLI. Helpers are preloaded. Use print for output.'},
                            'helper': {'type': 'string', 'description': 'Upstream helper name, e.g. scroll, fill_input, press_key, js, upload_file. Check cli_parameters from capabilities for the installed signature.'},
                            'args': {'type': 'array', 'items': {}},
                            'kwargs': {'type': 'object'},
                        },
                        'additionalProperties': False,
                    },
                    'package': {'type': 'string', 'description': 'Explicit installed site step: package ID from capabilities, action is its declared function. Supply the actual effect.'},
                    'parameters': {'type': 'object', 'description': 'Requested public arguments of an installed workflow, such as file paths. For Chrome fill: value (text). For Chrome scroll: direction (up/down/left/right) and optional amount (positive integer, default 1). Never include credentials. Do not attach files for readiness checks.'},
                    'recipe': {'type': 'string', 'description': 'Ready ID or unique name from capabilities. For public navigation supply parameters.step_0, step_1, ... with fresh expected headings or {expect, expect_role, frame, area}. For Chrome supply only fill/scroll parameters per step. Full steps remain supported.'},
                    'steps': {'type': 'array', 'items': {'type': 'object'}, 'description': 'With origin or surface=chrome, supply fresh complete intents in order. No CLI code or nested recipes.'},
                    'effect': {
                        'type': 'string',
                        'enum': ['navigate', 'draft', 'submit', 'read', 'interact', 'transfer'],
                        'description': 'For content or a reviewed package check use read; expect ready or verified. For draft, submit and transfer across jobs use account, object, original event ID and expect. Direct CLI runs the supplied command once per call; check the result before retrying.',
                    },
                },
                'additionalProperties': False,
            },
            'catalog': {
                'type': 'object',
                'description': 'Manage local learning for this origin or application:chrome on explicit request.',
                'properties': {
                    'origin': {'type': 'string'},
                    'identifier': {'type': 'integer', 'description': 'Control ID for restore, disable or forget. Omit for forget only when explicitly asked to forget the entire origin.'},
                    'path': {'type': 'string', 'description': 'Local installed source directory or format 1 file for install_site.'},
                    'package': {'type': 'string', 'description': 'Site package ID for management or job bindings.'},
                    'job': {'type': 'string', 'description': 'Installed automation name or requested monitor name.'},
                    'url': {'type': 'string', 'description': 'Start URL on this origin. Defaults to the current path.'},
                    'account': {'type': 'string', 'description': 'Account for bind_monitor in this Chrome profile.'},
                    'inputs': {'type': 'object', 'description': 'Non-secret job parameters; use the same inputs for list and set.'},
                    'profiles': {'description': 'Complete selection of Chrome profile IDs, all, or [] to pause.',
                                 'oneOf': [{'type': 'array', 'items': {'type': 'string'}}, {'enum': ['all']}]},
                    'accounts': {'type': 'object', 'additionalProperties': {'type': 'string'}},
                    'version': {'type': 'string', 'description': 'Learned extension version for restore, or installed package version for restore_site.'},
                    'origins': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Requested origin subset for restore_site.'},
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
                            'list_sites',
                            'install_site',
                            'restore_site',
                            'disable_site',
                            'remove_site',
                            'bind_monitor',
                            'list_automation_profiles',
                            'set_automation_profiles',
                        ],
                    },
                    'suggestions': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {k: {'type': 'string'} for k in ('variant', 'action', 'locator')},
                        },
                    },
                    'recipes': {
                        'type': 'array',
                        'description': 'On import only: exported sequences of action/variant pairs referencing suggestions. Imported as drafts.',
                        'items': {'type': 'array', 'items': {'type': 'object'}},
                    },
                },
                'required': ['origin', 'operation'],
                'additionalProperties': False,
            },
            'session': {'type': 'string', 'description': SESSION_HELP},
        },
        'required': ['action'],
        'additionalProperties': False,
    },
}


def action_error(args):
    """Reject a malformed envelope before it acquires a task, even without host schema validation."""
    action = args.get('action') if isinstance(args, dict) else None
    if not isinstance(action, str) or action not in SCHEMA['parameters']['properties']['action']['enum']:
        return 'unsupported_action'
    field = {
        'open': 'url',
        'new_tab': 'url',
        'act': 'intent',
        'catalog': 'catalog',
        'wait_for': 'proof',
    }.get(action)
    allowed = {'action', 'session'}
    if field:
        allowed.add(field)
        expected = str if field == 'url' else dict
        if not isinstance(args.get(field), expected) or not args[field]:
            return 'invalid_browser_arguments'
    if action in ('inspect', 'capabilities', 'act'):
        allowed.add('target')
    if set(args) - allowed or ('session' in args and not isinstance(args['session'], str)):
        return 'invalid_browser_arguments'
    if 'target' in args and (not isinstance(args['target'], str) or not args['target'].strip()):
        return 'invalid_browser_arguments'
    return None


def admission_error(args, provider):
    """Check before taking ownership and again before dispatch. Never cache a URL decision."""
    if error := action_error(args):
        return error
    if args['action'] == 'act':
        cli = args['intent'].get('cli')
        if isinstance(cli, dict) and cli.get('helper') in ('goto_url', 'new_tab'):
            positional, named = cli.get('args', []), cli.get('kwargs', {})
            if not isinstance(positional, list) or not isinstance(named, dict):
                return 'invalid_browser_arguments'
            address = positional[0] if positional else named.get('url')
            if address is not None:
                return admission_error(dict(action='open', url=address), provider)
    if 'url' in args:
        try:
            # Apply the selected host's policy once, for local pages and web URLs alike.
            decision = provider.check_navigation(args['url'])
            if decision['error'] is None and decision['url']:
                return None
        except Exception:
            # A pre-tool exception may let the host run the handler. Refuse
            # explicitly and never include URL or resolver output in the result.
            pass
        return 'host_url_refused'
    return None


def can_start_task(args):
    """Called only after envelope validation. A supplied target is not a grant."""
    return (args['action'] in ('open', 'new_tab')
            or (args['action'] in ('inspect', 'capabilities') and 'target' not in args)
            or (args['action'] == 'act' and 'target' not in args
                and isinstance(args.get('intent'), dict) and bool(args['intent'].get('cli'))))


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


def _mini_app_setup(settings):
    """Report configuration only. Do not open listeners, read keys or expose settings."""
    if not settings:
        return {'state': 'not_configured'}
    if not isinstance(settings, dict):
        return {'state': 'invalid_settings'}
    tls = settings.get('tls_termination', 'local')
    if tls not in ('local', 'proxy'):
        return {'state': 'invalid_tls_termination'}
    required = ['bot_id', 'bot_username', 'origin', 'listen']
    if tls == 'local':
        required += ['certificate', 'private_key']
    missing = [name for name in required if not settings.get(name)]
    info = {'state': 'incomplete' if missing else 'settings_present', 'tls_termination': tls}
    if missing:
        info['missing'] = missing
    info['ice'] = ('cloudflare_turn' if settings.get('cloudflare_turn') else
                   'ice_servers' if settings.get('ice_servers') else 'direct')
    return info


def register_independent(ctx, provider, *, mode=None):
    def setup(parser):
        parser.add_argument('operation', choices=['install', 'update', 'status', 'rebuild', 'rollback'])
        parser.add_argument('engine_version', nargs='?', help='Upstream version for update (default: latest)')
        parser.add_argument('--wheelhouse', type=Path, help='Offline pinned wheels only')

    def manage(args):
        try:
            release = runtime(ctx)
            if args.operation == 'update':
                status = release.install(version=args.engine_version or 'latest', offline=args.wheelhouse)
            elif args.engine_version is not None:
                raise EngineError('version_requires_update')
            elif args.operation in ('install', 'rebuild'):
                status = release.install(offline=args.wheelhouse, rebuild=args.operation == 'rebuild')
            elif args.operation == 'rollback':
                status = release.rollback()
            else:
                status = release.status()
        except EngineError as error:
            raise SystemExit(str(error)) from None
        except Exception:
            raise SystemExit('runtime_operation_failed') from None
        result = {'engine': status}
        if args.operation == 'status':
            result['setup'] = {
                'provider_selected': selected(),
                'execution_mode': mode if mode in ('independent', 'native') else 'unknown',
                'live_telegram': _mini_app_setup(ctx.get_config('live_telegram')),
            }
        if status in ('installed', 'already_current', 'ready', 'rolled_back'):
            result['version'] = release.version()
        print(json.dumps(result))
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
        parser.add_argument('effect', choices=['navigate', 'draft', 'submit', 'read', 'transfer', 'scheduled', 'revoke'])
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

    if mode is None:
        mode = provider.execution_mode()

    def selected():
        from hermes_cli.config import load_config_readonly

        try:
            browser = load_config_readonly().get('browser', {})
            return (browser.get('cloud_provider') or '').strip().lower() == provider.name
        except Exception:
            return False

    def instructions(info):
        if mode not in ('independent', 'native') or not selected() or not provider.is_available():
            return ''
        return PROMPT if mode == 'independent' else NATIVE_GUIDE

    ctx.register_system_prompt_section('original-chrome.mode', instructions)
    if mode != 'independent':
        return

    provider.independent_selected = lambda: selected() and provider.execution_mode() == 'independent'
    provider.check_navigation = lambda url: ctx.policy.check_navigation(url)

    def run_bound_job(kind, package, identifier, binding, attempt, complete, track):
        import os

        workspace = ctx.state.data_dir

        def selected_device():
            if not provider.independent_selected():
                raise EngineError('provider_changed')
            return provider.default_device()

        who = Identity(workspace, attempt, attempt, binding['device'], binding['profile'])
        provider.require_device(who.device)
        with open_task(
            who,
            runtime(ctx).root,
            provider.data,
            desktop=provider.desktop(who.device),
            selected_device=selected_device,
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
                selected=provider.independent_selected,
            )

    provider.run_bound_job = run_bound_job

    channels = Channels(TelegramButtons(ctx))
    ctx.on_unload(channels.close)

    def admitted(name, task_id, session_id):
        # Caller holds provider.lock.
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
        return choice, provider.independent.get(name)

    def channel_context(read, session_id):
        return dict(
            platform=_delivery_surface(ctx, read, session_id),
            actor=read('HERMES_SESSION_ACTOR_ID', ''),
            chat_id=read('HERMES_SESSION_CHAT_ID', ''),
            chat_type=read('HERMES_SESSION_CHAT_TYPE', ''),
        )

    def pending_write(task):
        return task.phase == 'unconfirmed' and task.router.outstanding is not None

    def execute(args, task_id='', session_id='', **kwargs):
        task = None
        try:
            if error := admission_error(args, provider):
                raise EngineError(error)
            if args['action'] == 'live_browser':
                from gateway.session_context import get_session_env

                if (not task_id or not session_id or provider.unloading
                        or get_session_env('HERMES_SESSION_ID', '') != session_id):
                    raise EngineError('task_not_admitted')
                return json.dumps(channels.live(provider, ctx.get_config('live_telegram'),
                                                **channel_context(get_session_env, session_id)))
            name = args.get('session')
            with provider.lock:
                choice, task = admitted(name, task_id, session_id)
                if task is None:
                    if choice.attachment and args['action'] != 'inspect' and not (
                            (provider.windows.can_select_tab(choice.attachment) or choice.attachment['manual'])
                            and args['action'] in ('open', 'new_tab', 'capabilities', 'act')):
                        raise EngineError('inspect_window_first')
                    if not can_start_task(args) and not choice.attachment:
                        raise EngineError('open_site_first')
                    release = runtime(ctx)
                    release.ensure_installed()
                    python = release.python()
                    identity = Identity(
                        ctx.state.data_dir, session_id, name, choice.device, choice.profile.id
                    )
                    session = provider.allocate_independent(choice)
                    task = Task(identity, python, session, admit_navigation=lambda request: admission_error(request, provider))
                    task.router.profile_list = provider.profile_list
                    if choice.attachment:
                        record = choice.attachment
                        try:
                            session.reconnect(record, selected=args.get('target') if args['action'] == 'inspect' else None,
                                              picker=choice if record['manual'] else None)
                            with session.ledger.reattach(session, record):
                                task.engine.target = session.kept_target
                                # The relay already matched the Chrome process, window and tab.
                                # A CLI call does not need an HTML document or a running JS timer.
                                if (not record['manual'] and not args.get('intent', {}).get('cli')
                                        and not task.engine.resumable(session.kept_target, reconnect=record)):
                                    raise EngineError('window_not_resumable')
                                session.manual_window = session.detach_only = record['manual']
                                task.resume_pages(record)
                                if session.kept_target != record['target']:
                                    choice.requested_target = session.kept_target
                                choice.attachment = None
                        except Exception:
                            session.detach_only = True
                            task.stop()
                            session.close()
                            for key, candidate in provider._browser_sessions(name):
                                if candidate is session:
                                    provider.sessions.pop(key)
                                    provider.independent_names.pop(key)
                            raise
                    from gateway.session_context import get_session_env

                    # Use the host's actor, never a tool-supplied Telegram ID.
                    if get_session_env('HERMES_SESSION_PLATFORM', '') == 'telegram':
                        task.telegram_actor = get_session_env('HERMES_SESSION_ACTOR_ID', '')
                    provider.independent[name] = task
                task.router.dialog_preferences = ctx.get_config('dialog_preferences') or {}
            # A frozen page can thaw after the host's last wait event. Only a new
            # admitted check can release that hold; do not retry a previous operation.
            if task.phase == 'waiting' and not provider.resume_waiter(task):
                raise EngineError('task_waiting')
            relay = task.engine.relay
            if args['action'] == 'wait_for':
                proof = bound_wait(args['proof'], ctx.get_config('site_wait_seconds'))
                interrupted_read = False
                try:
                    result = wait_for(task, proof)
                    interrupted_read = (task.engine.target
                                        and result.pop('interrupted_target', None) == task.engine.target)
                finally:
                    # A deadline can retire the lease during a public wait.
                    # Checkpoint the recovered page, not the expired window.
                    if (not interrupted_read and provider.windows and relay.window_key
                            and not relay.private_residue and not relay.private_phase and not pending_write(task)):
                        provider.windows.mark(relay, 'public')
                if not interrupted_read:
                    return json.dumps(result)
            action = args['action']
            # Only inspect selects. Reject stale requests before recovery or marking a write.
            expected = args.get('target') if action in ('act', 'capabilities') else None
            if expected is not None and expected != task.engine.target:
                raise EngineError('target_lost')
            selected = args.get('target') if action == 'inspect' else None
            recovered = task.recover_page(selected) if provider.windows and choice.device == 'local' else None
            if recovered and recovered['window_replaced']:
                with provider.lock:
                    choice.requested_target = choice.kept_title = None
            elif recovered and choice.requested_target and choice.requested_target not in task.engine.relay.owned_pages:
                choice.requested_target = task.engine.target
            # Restoring a page completes an inspection, not an outstanding read.
            # Use the normal router to verify the replacement before reading.
            intent = args.get('intent') or {}
            reading = action == 'capabilities' or (
                action == 'act' and intent.get('effect') == 'read' and not intent.get('recipe')
            )
            if action == 'wait_for':
                if not recovered:
                    return json.dumps(result)
                result.update(recovered=True, window_replaced=recovered['window_replaced'],
                              target=recovered['target'], guidance=recovered['guidance'])
                progress = 'recovered'
            elif recovered and (not reading or recovered['state'].get('interruption')
                                or (expected is not None and expected != recovered['target'])):
                result = recovered
                if action != 'inspect':
                    result = dict(recovered, success=False, status='not_dispatched')
                progress = 'recovered'
            else:
                if (provider.windows and relay.window_key and not relay.private_residue
                        and action in ('open', 'new_tab', 'act', 'catalog')):
                    provider.windows.mark(relay, 'pending')
                result = task.perform(action, url=args.get('url'), target=args.get('target'),
                                      intent=args.get('intent'), catalog=args.get('catalog'))
                if recovered:
                    result.update(recovered=True, window_replaced=recovered['window_replaced'],
                                  target=recovered['target'])
                # An inspection never confirms an earlier action.
                progress = action if result.get('success') and task.phase != 'unconfirmed' else 'unconfirmed'
            relay = task.engine.relay
            if provider.windows and relay.window_key and not relay.private_residue:
                if action in ('inspect', 'open', 'new_tab'):
                    state = result.get('state')
                    public = result.get('success') and isinstance(state, dict) and not state.get('interruption')
                    relay.public_title = (task.engine.target, state.get('title') if public else None)
                provider.windows.checkpoint(
                    relay, target=result.get('target') if result.get('status') == 'tab_closed' else task.engine.target,
                    progress=progress,
                    navigation=task.recovery_addresses() if progress != 'unconfirmed' else None,
                )
        except RetainedTargetLost:
            result = dict(success=False, executor='independent', error='window_not_resumable',
                          status='not_dispatched')
        except EngineError as error:
            result = dict(success=False, executor='independent', error=str(error))
        except Exception:
            result = dict(success=False, executor='independent', error='execution_unconfirmed')
        if result.get('error') == 'native_dialog_pending' or (
            isinstance(result.get('state'), dict) and result['state'].get('interruption') == 'native_dialog_pending'
        ):
            result['guidance'] = (
                'Inspect the pending Chrome dialog and recheck the site before repeating any action.'
            )
        return json.dumps(result)

    ctx.register_tool(
        name=TOOL, toolset='browser', schema=SCHEMA, handler=execute, check_fn=provider.is_available
    )
