import base64
from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase

from PIL import Image

from registry import create_app


class RegistryTests(TestCase):
    ADMIN = 'fixture-password-for-the-admin'
    ID = 'a' * 32
    TOKEN = 't' * 43

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / 'registry.sqlite3'
        self.client = create_app(self.database, self.ADMIN).test_client()
        self.auth = {'Authorization': 'Bearer ' + self.TOKEN}
        self.url = '/v1/installations/' + self.ID

    def send(self, **changes):
        fields = dict(name='试用者', signature='数学分析', avatar='', api_status='unconfigured', revision=1)
        fields.update(changes)
        return self.client.put(self.url, json=fields, headers=self.auth)

    def test_retries_preserve_latest_revision_and_guard_existing_registration(self):
        self.assertEqual(self.send().json, {'revision': 1})
        self.assertEqual(self.send(name='新昵称', revision=2, api_status='connected').json, {'revision': 2})
        self.assertEqual(self.send(name='过期记录').json, {'revision': 2})
        self.auth = {'Authorization': 'Bearer ' + 'u' * 43}
        self.assertEqual(self.send(name='错误身份', revision=4).status_code, 403)
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute('SELECT name, revision, api_status, token_hash FROM installations').fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:3], ('新昵称', 2, 'connected'))
        self.assertEqual(len(rows[0][3]), 32)
        self.assertNotIn(self.TOKEN.encode(), self.database.read_bytes())

    def test_private_admin_avatar_and_escaped_profile(self):
        image = BytesIO()
        Image.new('RGB', (192, 192), 'blue').save(image, 'PNG')
        name = '<b>同学</b>'
        self.assertEqual(self.send(name=name, avatar=base64.b64encode(image.getvalue()).decode()).status_code, 200)
        avatar_url = f'/admin/avatars/{self.ID}.png'
        for url in ('/admin', avatar_url):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 401)
                self.assertEqual(self.client.get(url, headers=self.auth).status_code, 401)
        page = self.client.get('/admin', auth=('admin', self.ADMIN))
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'&lt;b&gt;', page.data)
        self.assertNotIn(name.encode(), page.data)
        photo = self.client.get(avatar_url, auth=('admin', self.ADMIN))
        self.assertEqual(photo.content_type, 'image/png')
        self.assertIn('no-store', photo.headers['Cache-Control'])
        self.assertEqual(self.send(revision=2, avatar='').status_code, 200)
        self.assertEqual(self.client.get(avatar_url, auth=('admin', self.ADMIN)).status_code, 404)

    def test_payload_is_limited_to_profile_fields(self):
        for fields in ({'api_key': 'fixture-never-record'}, {'avatar': 'invalid image'},
                       {'api_status': 'secret'}, {'revision': True}, {'name': ' '}):
            with self.subTest(fields=fields):
                self.assertEqual(self.send(**fields).status_code, 400)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM installations').fetchone()[0], 0)

    def test_single_worker_host_can_reload_with_rollback_journal(self):
        self.assertEqual(self.send().json, {'revision': 1})
        self.client = create_app(self.database, self.ADMIN, journal_mode='DELETE').test_client()
        self.assertEqual(self.send(revision=2).json, {'revision': 2})
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0], 'delete')
