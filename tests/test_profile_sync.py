import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
from time import monotonic
from unittest import TestCase, mock

from _isolated_env import temporary
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from profile_sync import ProfileSync, service_url
import user_profile


class ProfileTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        workspace = tempfile.TemporaryDirectory(dir=temporary.name)
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name)
        patch = mock.patch.object(user_profile, 'ROOT', self.folder)
        patch.start()
        self.addCleanup(patch.stop)

    def wait_for(self, predicate):
        deadline = monotonic() + 5
        while not predicate() and monotonic() < deadline:
            QTest.qWait(15)
        self.assertTrue(predicate())

    def test_existing_profile_and_install_id_survive_updates(self):
        data = self.folder / 'data'
        data.mkdir()
        (data / 'profile.json').write_text('{"name":"既有用户"}', encoding='utf-8')
        self.assertEqual(user_profile.load()['name'], '既有用户')
        self.assertIsNone(user_profile.load()['consent'])
        user_profile.save('既有用户', consent=True)
        original = user_profile.load()
        user_profile.save('修改昵称', signature='微积分')
        user_profile.set_api_status('connected')
        revised = user_profile.load()
        self.assertEqual(revised['installation_id'], original['installation_id'])
        self.assertEqual(revised['installation_token'], original['installation_token'])
        user_profile.confirm_sync(original['installation_id'], original['revision'])
        self.assertLess(user_profile.load()['synced_revision'], revised['revision'])

    def test_pending_registration_retries_after_a_later_launch(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append((self.path, self.headers['Authorization'], body))
                body = json.dumps({'revision': body['revision']}).encode()
                self.send_response(503 if len(requests) == 1 else 200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f'http://127.0.0.1:{server.server_port}'
            initial, resumed = ProfileSync(url=url), ProfileSync(url=url)
            try:
                user_profile.save('仅本机昵称', consent=False)
                initial.send()
                self.assertIsNone(initial.reply)
                self.assertEqual(requests, [])
                user_profile.save('试用登记', signature='学习记录', consent=True)
                initial.send()
                self.wait_for(lambda: initial.failures == 1)
                self.assertEqual(user_profile.load()['synced_revision'], 0)
                initial.stop()
                user_profile.set_api_status('connected')
                resumed.send()
                self.wait_for(lambda: user_profile.load()['synced_revision'] == user_profile.load()['revision'])
                self.assertEqual(requests[0][:2], requests[1][:2])
                self.assertEqual(set(requests[1][2]), {'name', 'signature', 'avatar', 'api_status', 'revision'})
                self.assertEqual(requests[1][2]['api_status'], 'connected')
            finally:
                initial.stop()
                resumed.stop()
                server.shutdown()
                thread.join(timeout=2)

    def test_remote_service_requires_https(self):
        self.assertEqual(service_url('http://example.test'), '')
        self.assertEqual(service_url('https://someone@example.test'), '')
        self.assertEqual(service_url('https://example.test/profile/'), 'https://example.test/profile')
