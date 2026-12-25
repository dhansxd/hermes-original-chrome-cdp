"""V38: first tool selection in Main with no generated action execution."""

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
    elif corpus != 'original':
        raise ValueError('unknown corpus')
    batch = [case + subject + '.' for case in cases for subject in subjects]
    with (
        TemporaryDirectory() as tmp,
        test_host(
            Path(tmp) / 'host', Path(__file__).resolve().parents[1], settings=dict(execution_mode=mode)
        ),
    ):
        sections = get_plugin_manager().render_system_prompt_sections({})
        assert len([s for s in sections if s.id == 'original-chrome.mode']) == 1
        prompt = '\n'.join(s.content for s in sections if s.id == 'original-chrome.mode')
        schemas = [
            registry.get_entry(n).schema for n in ('browser_exec', 'original_chrome') if registry.get_entry(n)
        ]
        result = subprocess.run(
            [python, '-I', '-B', Path(__file__).with_name('local_choice.py'), model],
            input=json.dumps(dict(prompt=prompt, schemas=schemas, batch=batch)),
            text=True,
            capture_output=True,
            check=True,
            timeout=360,
        )
        chosen = json.loads(result.stdout)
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
                )
            )
        )


if __name__ == '__main__':
    run(*sys.argv[1:])
