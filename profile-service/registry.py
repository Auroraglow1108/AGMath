"""Private installation registry for the AGMath desktop app."""
import base64
import binascii
from contextlib import closing
from hashlib import sha256
from hmac import compare_digest
from io import BytesIO
import os
from pathlib import Path
import re
import sqlite3
from time import time

from flask import Flask, Response, abort, jsonify, render_template, request
from PIL import Image


STATUSES = {
    'unconfigured': '未配置', 'untested': '待验证',
    'connected': '测试成功', 'failed': '测试未通过',
}
INSTALLATION = re.compile(r'[0-9a-f]{32}')
TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
PROFILE_FIELDS = {'name', 'signature', 'avatar', 'api_status', 'revision'}


def open_db(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def read_avatar(value):
    if value == '':
        return None
    if not isinstance(value, str) or len(value) > 160_000:
        abort(400)
    try:
        raw = base64.b64decode(value, validate=True)
        with Image.open(BytesIO(raw), formats=('PNG',)) as image:
            if image.size != (192, 192):
                abort(400)
            image.load()
            cleaned = Image.new('RGB', image.size)
            cleaned.paste(image.convert('RGB'))
        output = BytesIO()
        cleaned.save(output, 'PNG')
        return output.getvalue()
    except (OSError, ValueError, binascii.Error, Image.DecompressionBombError):
        abort(400)


def validate_profile(value):
    if not isinstance(value, dict) or set(value) != PROFILE_FIELDS:
        abort(400)
    name, signature = value['name'], value['signature']
    status, revision = value['api_status'], value['revision']
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
        abort(400)
    if not isinstance(signature, str) or len(signature) > 80:
        abort(400)
    if re.search(r'[\x00-\x1f\x7f]', name + signature):
        abort(400)
    if not isinstance(status, str) or status not in STATUSES:
        abort(400)
    if type(revision) is not int or not 1 <= revision <= 9_000_000_000_000_000:
        abort(400)
    return name.strip(), signature.strip(), read_avatar(value['avatar']), status, revision


def create_app(database=None, admin_password=None, *, journal_mode='WAL'):
    password = admin_password if admin_password is not None else os.environ.get('AGMATH_ADMIN_PASSWORD', '')
    if len(password) < 24:
        raise RuntimeError('Set AGMATH_ADMIN_PASSWORD to a generated password of at least 24 characters.')
    admin_hash = sha256(password.encode()).digest()
    path = Path(database or os.environ.get('AGMATH_REGISTRY_DB', 'data/registry.sqlite3')).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if journal_mode not in ('WAL', 'DELETE'):
        raise ValueError('Unsupported SQLite journal mode.')
    with closing(open_db(path)) as db, db:
        active_mode = db.execute(f'PRAGMA journal_mode={journal_mode}').fetchone()[0]
        if active_mode.upper() != journal_mode:
            raise RuntimeError(f'Could not enable SQLite journal mode {journal_mode}.')
        db.executescript('''
            CREATE TABLE IF NOT EXISTS installations (
                id TEXT PRIMARY KEY, token_hash BLOB NOT NULL,
                revision INTEGER NOT NULL, name TEXT NOT NULL,
                signature TEXT NOT NULL, avatar BLOB,
                api_status TEXT NOT NULL, registered_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS installations_recent
                ON installations(updated_at DESC, id);
        ''')
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 224 * 1024

    def administrator():
        auth = request.authorization
        if (auth and auth.type == 'basic' and auth.username == 'admin' and
                compare_digest(sha256((auth.password or '').encode()).digest(), admin_hash)):
            return None
        return Response('请以管理员身份登录。', 401,
                        {'WWW-Authenticate': 'Basic realm="AGMath Administration", charset="UTF-8"'})

    @app.after_request
    def security_headers(response):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = (
            "default-src 'none'; style-src 'self'; img-src 'self'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.is_secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.get('/health')
    def health():
        return jsonify(status='ok')

    @app.put('/v1/installations/<installation>')
    def save_profile(installation):
        if not INSTALLATION.fullmatch(installation):
            abort(404)
        auth = request.authorization
        if not auth or auth.type != 'bearer' or not TOKEN.fullmatch(auth.token or ''):
            abort(401)
        digest = sha256(auth.token.encode('ascii')).digest()
        name, signature, avatar, state, revision = validate_profile(request.get_json())
        timestamp = int(time())
        db = open_db(path)
        try:
            with db:
                row = db.execute('''
                    INSERT INTO installations
                        (id, token_hash, revision, name, signature, avatar, api_status, registered_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        revision=excluded.revision, name=excluded.name, signature=excluded.signature,
                        avatar=excluded.avatar, api_status=excluded.api_status, updated_at=excluded.updated_at
                    WHERE installations.token_hash=excluded.token_hash
                      AND installations.revision < excluded.revision
                    RETURNING revision
                ''', (installation, digest, revision, name, signature, avatar, state, timestamp, timestamp)).fetchone()
                if row is None:
                    row = db.execute('SELECT token_hash, revision FROM installations WHERE id=?',
                                     (installation,)).fetchone()
                    if row is None or not compare_digest(row['token_hash'], digest):
                        abort(403)
            return jsonify(revision=row['revision'])
        finally:
            db.close()

    @app.get('/admin')
    def admin():
        denied = administrator()
        if denied is not None:
            return denied
        query = request.args.get('q', '')[:80].strip()
        status = request.args.get('status', '')
        page = max(1, min(100_000, request.args.get('page', type=int, default=1)))
        clause, parameters = [], []
        if query:
            clause.append('instr(lower(name), lower(?)) > 0')
            parameters.append(query)
        if status in STATUSES:
            clause.append('api_status=?')
            parameters.append(status)
        where = ' WHERE ' + ' AND '.join(clause) if clause else ''
        db = open_db(path)
        try:
            counts = {row[0]: row[1] for row in db.execute(
                'SELECT api_status, count(*) FROM installations GROUP BY api_status')}
            rows = db.execute('''
                SELECT id, name, signature, avatar IS NOT NULL AS has_avatar, api_status,
                       datetime(registered_at, 'unixepoch', '+8 hours') AS joined
                FROM installations
            ''' + where + ' ORDER BY updated_at DESC, id LIMIT 51 OFFSET ?', (*parameters, (page - 1) * 50)).fetchall()
        finally:
            db.close()
        return render_template('admin.html', rows=rows[:50], statuses=STATUSES, counts=counts,
                               query=query, status=status, page=page, has_next=len(rows) > 50)

    @app.get('/admin/avatars/<installation>.png')
    def avatar(installation):
        denied = administrator()
        if denied is not None:
            return denied
        if not INSTALLATION.fullmatch(installation):
            abort(404)
        db = open_db(path)
        try:
            row = db.execute('SELECT avatar FROM installations WHERE id=?', (installation,)).fetchone()
        finally:
            db.close()
        if row is None or row['avatar'] is None:
            abort(404)
        return Response(row['avatar'], mimetype='image/png')

    return app
