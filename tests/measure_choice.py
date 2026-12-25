"""V38: first tool selection in Main with no generated action execution."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from hermes_agent.compat import install

install()
from hermes_cli.plugins import get_plugin_manager
from native_host import test_host
from tools.registry import registry
from gateway.session_context import set_session_vars, clear_session_vars


def run(python, model, mode, corpus='original'):
    cases = [
        'Tolong buka situs https://example.com lalu cek laporan terjadwal untuk ',
        'Di https://example.com pilih tombol dengan label ',
        'Buka halaman baru https://example.com dan cari bagian tentang ',
    ]
    subjects = [
        'Pengeluaran',
        'Pemasukan',
        'Persediaan',
        'Rekap harian',
        'Rapat',
        'Proyek',
        'Pengiriman',
        'Perjalanan',
        'Pengembalian',
        'Anggaran',
    ]
    if corpus == 'holdout':
        cases = [
            'Lihat rangkuman otomatis di https://example.org untuk topik ',
            'Klik menu di https://example.org yang berbunyi ',
            'Kunjungi https://example.org di tab lain, temukan informasi mengenai ',
        ]
        subjects = [
            'Kebun',
            'Pemeliharaan',
            'Jadwal kelas',
            'Stok buku',
            'Harga kopi',
            'Barang datang',
            'Inventaris',
            'Elektronik',
            'Pesanan',
            'Resep baru',
        ]
    elif corpus not in ('original', 'varied', 'routes'):
        raise ValueError('unknown corpus')
    batch = [case + subject + '.' for case in cases for subject in subjects]
    if corpus in ('varied', 'routes'):
        filename, expected_digest = {
            'varied': (
                'selection-id.json',
                '64f87a016e16d17daa41a806a9855b68d49d71d767dc331480c72c42cc15c5ae',
            ),
            'routes': (
                'selection-routes-id.json',
                '37d9ae6bc3118570cd7efaf7ef9e3254df22dd8a23ed9712f64b92247ae1d3c2',
            ),
        }[corpus]
        raw = Path(__file__).with_name(filename).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected_digest
        groups = json.loads(raw)
        assert list(groups) == ['package', 'control', 'dom'] and all(len(g) == 10 for g in groups.values())
        batch = [message for group in groups.values() for message in group]
        assert len(set(batch)) == 30
    surfaces = {
        'desktop': dict(source='desktop'),
        'cli': dict(source='cli'),
        'telegram': dict(platform='telegram', chat_id='42', user_id='42', chat_type='dm'),
    }
    routes = list(surfaces) * 10
    with (
        TemporaryDirectory() as tmp,
        test_host(
            Path(tmp) / 'host', Path(__file__).resolve().parents[1], settings=dict(execution_mode=mode)
        ),
    ):
        contexts = []
        for i, channel in enumerate(routes):
            session = 'probe-' + str(i)
            token = set_session_vars(session_id=session, session_key=session, **surfaces[channel])
            try:
                sections = get_plugin_manager().render_system_prompt_sections({'session_id': session})
                selected = [s.content for s in sections if s.id == 'original-chrome.mode']
                assert len(selected) == 1 and selected[0]
                contexts.append(selected[0])
            finally:
                clear_session_vars(token)
        schemas = [
            registry.get_entry(n).schema for n in ('browser_exec', 'original_chrome') if registry.get_entry(n)
        ]
        result = subprocess.run(
            [python, '-I', '-B', Path(__file__).with_name('local_choice.py'), model],
            input=json.dumps(dict(prompt=contexts[0], contexts=contexts, schemas=schemas, batch=batch)),
            text=True,
            capture_output=True,
            check=True,
            timeout=360,
        )
        rows = json.loads(result.stdout)
        chosen = [r[0] for r in rows]
        expected = 'original_chrome' if mode == 'independent' else 'browser_exec'
        assert len(chosen) == 30
        print(
            json.dumps(
                dict(
                    mode=mode,
                    corpus=corpus,
                    model_calls=len(chosen),
                    schema_count=len(schemas),
                    success_by_group=[chosen[i : i + 10].count(expected) for i in (0, 10, 20)],
                    choices=chosen,
                    success_by_surface={
                        ch: sum(n == expected for n, c in zip(chosen, routes) if c == ch) for ch in surfaces
                    },
                    shape_and_url=sum(r[0] == expected and r[1] for r in rows),
                    navigation_only=sum(r[0] == expected and r[2] for r in rows),
                    other=sum(n == 'other' for n in chosen),
                    invalid=sum(n == 'no_valid_call' for n in chosen),
                    mode_prompt_bytes=[len(x.encode()) for x in sorted(set(contexts))],
                )
            )
        )


if __name__ == '__main__':
    run(*sys.argv[1:])
