"""Two fresh Hermes requests with a scripted model and real native Chrome actions."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hermes_cli._launchers import runtime_command
from pm.environments import project_python
from pm.paths import repo_root
from tests.fakes.fake_llm_provider import FakeLLMServer, Text, ToolCall, write_hermes_home

from live_site_packages import CONTROL_PAGES, control_sites
from live_site_reader import stop_test_gateway
from native_host import PLUGIN, Task, test_host
from native_windows import verify_cleanup, window_keys


CONFIG = f"""
browser:
  cloud_provider: {PLUGIN}
  auto_local_for_private_urls: false
  allow_private_urls: true
plugins:
  enabled: [{PLUGIN}]
"""
IMPORTS = f"""
import os, sys
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
sys.path.insert(0, str(home / 'plugins' / {PLUGIN!r}))
"""


class ControlChat(unittest.TestCase):
    def setUp(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        self.python = project_python(repo_root())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'profile'
        source = Path(__file__).resolve().parents[1]
        with test_host(self.home, source), patch.dict(os.environ, HERMES_HOME=str(self.home)):
            plugin = self.home / 'plugins' / PLUGIN
            plugin.mkdir(parents=True)
            for src in [*source.glob('*.py'), source / 'plugin.yaml']:
                shutil.copy2(src, plugin)
            shutil.copytree(source / 'skills', plugin / 'skills')
            self.sites = control_sites(self, self.home)
            setup = Task(self.home)
            try:
                setup.run(IMPORTS + """
from site_packages import install_site
for site in ('riset', 'pesanan'):
    install_site(js, home / site)
""")
            finally:
                setup.end()
        self.env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LANG', 'TMPDIR', 'USER') if k in os.environ}
        self.env.update(HERMES_HOME=str(self.home), HERMES_INSTALL_STATE_DIR=str(self.home / 'install-state'),
                        NO_PROXY='127.0.0.1,localhost')
        self.addCleanup(stop_test_gateway, self.home)

    def chat(self, site):
        query = f"{CONTROL_PAGES[site][2]} di {self.sites[site].origin}/"
        args = ['chat', '--cli', '--oneshot', '-t', 'browser,terminal,skills', '-q', query]
        command = runtime_command(repo_root(), args, python=self.python)
        return subprocess.run(command, cwd=self.home, env=self.env, capture_output=True,
                              text=True, timeout=150, stdin=subprocess.DEVNULL)

    def test_named_controls_from_two_requests(self):
        # The model is programmed. This proves the tool path, not spontaneous discovery.
        def respond(request):
            messages = request['body']['messages']
            if messages[-1]['role'] == 'tool':
                receipts.append(messages[-1]['content'])
            if len(receipts) == 3:
                return Text('Verified.')
            if not receipts:
                tool, args = 'skill_view', {'name': PLUGIN + ':chrome-profiles'}
            elif len(receipts) == 1:
                tool, args = 'browser_exec', {'code': IMPORTS + f"""
from site_reader import list_controls
goto_url({url!r})
assert wait_for_element('h1')
print('CATALOG', list_controls(js))
"""}
            else:
                tool, args = 'browser_exec', {'code': IMPORTS + f"""
from site_reader import resolve_control
hit = resolve_control(js, {site!r}, {name!r}, target={target!r})
assert hit['status'] == 'matched', hit
click_at_xy(*hit['point'])
assert js('document.querySelector("h1").textContent') == {heading!r}
print('VERIFIED', hit['name'])
"""}
            tools = {t['function']['name'] for t in request['body']['tools']}
            if tool in tools:
                return ToolCall(tool, args)
            return ToolCall('tool_call', {'calls': [{'name': tool, 'arguments': args}]})

        model = self.enterContext(FakeLLMServer(respond))
        write_hermes_home(self.home, model.base_url, extra_config=CONFIG)
        for site, name, target, heading in [('riset', 'hasil_terbaru', None, 'Hasil paling baru'),
                                           ('pesanan', 'rincian_pesanan', 'A17', 'Rincian pesanan A17')]:
            url = self.sites[site].origin + '/'
            receipts = []
            result = self.chat(site)
            self.assertEqual(result.returncode, 0, (result.stderr + result.stdout)[-800:])
            self.assertEqual(len(receipts), 3)
            self.assertIn('list_controls(js)', receipts[0])
            self.assertIn('CATALOG', receipts[1], receipts[1][-500:])
            self.assertIn(name, receipts[1])
            self.assertIn('VERIFIED ' + name, receipts[2], receipts[2][-500:])
            self.assertEqual(self.sites[site].effects, [CONTROL_PAGES[site][-1]])
        self.assertEqual(len(model.main_requests()), 8)
