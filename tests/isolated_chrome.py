"""Integration-only: installed Chrome binary, disposable data, headless unless explicitly selected."""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from websockets.sync.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from relay import ChromeSession, Connection, close_task_targets

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'


class TestSession(ChromeSession):
    def __init__(self, lab):
        super().__init__(lab.data, 'Default')
        self.lab = lab

    def _open_seed(self):
        self.seed_url = 'about:blank#' + secrets.token_hex(18)
        self.lab.control.call('Target.createTarget', dict(url=self.seed_url, newWindow=True))
        return connect(self.lab.ws, proxy=None, logger=self.logger, max_size=64*1024*1024)

    def _identity(self):
        return None

    def _recover_mac_cleanup(self):
        return not close_task_targets(self.lab.control, lambda: self._inventory(self.lab.control))


class Lab:
    def __init__(self, data, ws):
        self.data, self.ws = data, ws
        self.control = Connection(connect(ws, proxy=None), lambda e: None)

    def pages(self):
        return {t['targetId'] for t in self.control.call('Target.getTargets')['targetInfos']
                if t['type'] == 'page'}

    @contextmanager
    def task(self):
        session = TestSession(self)
        try:
            yield session
        finally:
            if not session.close():
                raise RuntimeError('task cleanup failed')


@contextmanager
def different_profile(lab):
    """Replace only the throwaway profile, leaving the Chrome instance running."""
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host required')
    data = lab.data.resolve()
    assert data.name == 'data' and data.parent.name.startswith('oc-chrome-')
    assert data.parent.parent == Path('/tmp').resolve()
    path = data / 'Default'
    assert path.is_dir() and not path.is_symlink()
    before = path.stat().st_ino
    with tempfile.TemporaryDirectory(dir=data.parent) as folder:
        old = Path(folder) / 'original'
        path.rename(old)
        try:
            path.mkdir(mode=0o700)
            assert path.stat().st_ino != before
            yield
        finally:
            if path.exists():
                path.rename(Path(folder) / 'replacement')
            old.rename(path)
        assert path.stat().st_ino == before


@contextmanager
def browser(*, initialized=False, public_example=False, public_iana=False, public_selenium=False,
            public_metadata=False, local_cert_pin=None, profile=None,
            paired=False, after_close=None, recover=None, abrupt=False, graceful=False, visible=False,
            reopen_pair=None):
    if reopen_pair is not None and (not callable(reopen_pair) or not visible or not local_cert_pin
                                    or not graceful or not callable(after_close)):
        raise ValueError('Paired restart requires a local TLS test and two clean shutdown audits')
    if visible and (not __debug__ or sys.platform != 'darwin' or not paired
                    or public_iana or public_selenium or public_metadata or (public_example and local_cert_pin)
                    or recover is not None or abrupt or (reopen_pair is None and (after_close or graceful))):
        raise ValueError('Visible test requires two fresh Mac profiles, loopback or example.com only')
    if public_metadata and (public_selenium or public_example or public_iana or local_cert_pin
                            or initialized or profile or paired or recover or after_close):
        raise ValueError('File analysis requires its own fresh test profile')
    if public_selenium and (public_example or public_iana or local_cert_pin or profile or paired or recover):
        raise ValueError('Use a separate fresh profile for the public file-selection test')
    if graceful and (not __debug__ or not callable(after_close) or recover is not None or abrupt):
        raise ValueError('Graceful audit requires a disposable after-close probe only')
    if abrupt and recover is None:
        raise ValueError('Abrupt exit requires a recovery probe')
    if recover is not None and (not __debug__ or sys.platform != 'darwin' or not callable(recover)
                                or not initialized or public_example or public_iana or paired or profile):
        raise ValueError('Recovery requires a local-only disposable Chrome')
    if paired and (initialized or profile):
        raise ValueError('Paired test requires two fresh test profiles')
    if profile not in (None, 'Default', 'Profile 1'):
        raise ValueError('Unexpected test profile')
    if not os.environ.get('OC_DISPOSABLE_TEST') == 'yes':
        raise RuntimeError('Set OC_DISPOSABLE_TEST=yes in a disposable HOME only')
    with tempfile.TemporaryDirectory(prefix='oc-chrome-', dir='/tmp') as directory:
        home = Path(directory).resolve()
        data = home / 'data'
        def launch(current=profile, *, restore=False):
            return subprocess.Popen([
                CHROME, '--user-data-dir=' + str(data),
                # Prepare profiles headlessly. Only their restored test process can be visible.
                *([] if visible and restore else ['--headless=new']), '--remote-debugging-port=0',
                *(['--profile-directory='+current] if current else []),
                *(['--ignore-certificate-errors-spki-list='+local_cert_pin] if local_cert_pin else []),
                '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-extensions',
                '--disable-background-networking', '--disable-component-update', '--disable-crash-reporter',
                '--disable-default-apps', '--use-mock-keychain', '--password-store=basic',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'
                + (', EXCLUDE example.com' if public_example else '')
                + (', EXCLUDE www.iana.org' if public_iana else '')
                + (', EXCLUDE www.selenium.dev' if public_selenium else '')
                + (', EXCLUDE file-metadata-microservice.freecodecamp.rocks' if public_metadata else ''),
                '--restore-last-session' if restore else 'about:blank'], env=dict(HOME=directory, TMPDIR=directory, PATH=os.defpath),
                start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        profiles = ('Default', 'Profile 1') if paired else ((profile,) if initialized else ())
        for initial in profiles:
            seed = launch(initial)
            try:
                deadline = time.monotonic() + 15
                while not (data / 'DevToolsActivePort').is_file() and time.monotonic() < deadline:
                    time.sleep(.05)
                time.sleep(.5)
            finally:
                seed.terminate()
                try:
                    seed.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    seed.kill()
                    seed.wait()
            (data / 'DevToolsActivePort').unlink(missing_ok=True)
        if paired:
            # No second invocation against a live SingletonLock. Chrome restores both
            # test-only profiles from this same new data root on the next launch.
            local = data / 'Local State'
            if data.resolve().parent != home or local.is_symlink():
                raise RuntimeError('Unexpected test data root')
            state = json.loads(local.read_text())
            if set(state['profile']['info_cache']) != set(profiles):
                raise RuntimeError('Chrome did not initialize both test profiles')
            state['profile'].update(last_active_profiles=list(profiles), show_picker_on_startup=False)
            local.write_text(json.dumps(state))

        @contextmanager
        def running(restore, restart=False):
            proc = launch(restore=restore)
            try:
                until = time.monotonic() + 20
                port_file = data / 'DevToolsActivePort'
                while not port_file.is_file():
                    if proc.poll() is not None or time.monotonic() > until:
                        raise RuntimeError('disposable Chrome did not start')
                    time.sleep(.05)
                port, path = port_file.read_text().splitlines()[:2]
                lab = Lab(data, 'ws://127.0.0.1:' + str(int(port)) + path)
                lab.pid, lab.visible = proc.pid, visible
                try:
                    yield lab
                    if restart and abrupt:
                        # Only the Popen we just created, never a PID from the OS or a profile.
                        assert proc.args[1] == '--user-data-dir=' + str(data)
                        assert data.resolve().parent == home and proc.poll() is None
                        proc.kill()
                        status = proc.wait(timeout=10)
                        assert status == -9
                    elif restart or graceful:
                        assert proc.args[1] == '--user-data-dir=' + str(data)
                        assert data.parent == home and proc.poll() is None
                        lab.control.call('Browser.close')
                        status = proc.wait(timeout=10)
                        assert status == 0
                finally:
                    lab.control.close()
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
            if after_close is not None:
                assert proc.poll() is not None and home == data.parent and home.parent == Path('/tmp').resolve()
                after_close(home)

        with running(paired, restart=recover is not None) as lab:
            yield lab
        if reopen_pair is not None:
            # The first child exited cleanly. Reuse only its two test profiles,
            # without reseeding them or rewriting Chrome's session preferences.
            assert data.resolve() == home / 'data' and not (data / 'SingletonLock').is_symlink()
            assert not (data / 'SingletonLock').exists()
            (data / 'DevToolsActivePort').unlink(missing_ok=True)
            with running(True) as fresh:
                assert fresh.pid != lab.pid and fresh.ws != lab.ws
                reopen_pair(fresh)
        if recover is not None:
            (data / 'DevToolsActivePort').unlink(missing_ok=True)
            with running(True) as fresh:
                recover(fresh)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (b'<!DOCTYPE html><title>Local report</title>'
                b'<button id="summary" onclick="this.dataset.done=1">Summary</button>')
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextmanager
def server(handler=Handler, *, tls=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as srv:
        if tls:
            srv.socket=tls.wrap_socket(srv.socket,server_side=True)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            yield ('https' if tls else 'http')+'://127.0.0.1:' + str(srv.server_port)
        finally:
            srv.shutdown()
            thread.join()


if __name__ == '__main__':
    with browser() as lab, lab.task() as session:
        session._start()
        print(json.dumps({'chrome': lab.control.call('Browser.getVersion')['product'],
                          'owned': len(session._inventory()), 'other': len(lab.pages()-session.owned_pages)}))
