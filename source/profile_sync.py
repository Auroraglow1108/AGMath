"""Send only the approved desktop profile fields, with durable retries."""
import json
import os
from urllib.parse import urlsplit

from PySide6.QtCore import QByteArray, QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxyFactory, QNetworkRequest

from core import ASSETS
import user_profile


def configured_url():
    try:
        configuration = json.loads((ASSETS / 'profile-sync.json').read_text('utf8'))
        default = configuration.get('url', '') if isinstance(configuration, dict) else ''
    except (OSError, ValueError):
        default = ''
    return os.environ.get('AGMATH_PROFILE_URL', default)


def service_url(value):
    if not isinstance(value, str):
        return ''
    try:
        parts = urlsplit(value.strip())
        parts.port
        local = parts.scheme == 'http' and parts.hostname in ('127.0.0.1', '::1', 'localhost')
        if (parts.scheme == 'https' or local) and parts.hostname and not (
                parts.username is not None or parts.password is not None or parts.query or parts.fragment):
            return parts.geturl().rstrip('/')
    except ValueError:
        pass
    return ''


class ProfileSync(QObject):
    deferred = Signal()

    def __init__(self, parent=None, url=None):
        super().__init__(parent)
        self.endpoint = service_url(configured_url() if url is None else url)
        QNetworkProxyFactory.setUseSystemConfiguration(True)
        self.network = QNetworkAccessManager(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.send)
        self.reply = None
        self.failures = 0

    def enqueue(self):
        if self.endpoint and self.reply is None:
            self.timer.start(250)

    def send(self):
        data = user_profile.load()
        if (not self.endpoint or self.reply is not None or data['consent'] is not True
                or not data['name'] or not data['installation_id'] or not data['installation_token']
                or data['revision'] <= data['synced_revision']):
            return
        ident, revision = data['installation_id'], data['revision']
        request = QNetworkRequest(QUrl(f'{self.endpoint}/v1/installations/{ident}'))
        request.setHeader(QNetworkRequest.ContentTypeHeader, 'application/json')
        request.setRawHeader(b'Authorization', ('Bearer ' + data['installation_token']).encode('ascii'))
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        request.setTransferTimeout(10_000)
        body = {key: data[key] for key in ('name', 'signature', 'avatar', 'api_status', 'revision')}
        reply = self.network.put(request, QByteArray(json.dumps(body, ensure_ascii=False).encode('utf8')))
        self.reply = reply
        reply.finished.connect(lambda: self.completed(reply, ident, revision))

    def completed(self, reply, ident, revision):
        self.reply = None
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        try:
            receipt = json.loads(bytes(reply.read(4096))) if status == 200 else {}
            confirmed = isinstance(receipt, dict) and receipt.get('revision') == revision
            if confirmed:
                user_profile.confirm_sync(ident, revision)
        except (ValueError, OSError):
            confirmed = False
        finally:
            reply.deleteLater()
        if confirmed:
            self.failures = 0
            self.enqueue()
        else:
            if not self.failures:
                self.deferred.emit()
            self.failures = min(7, self.failures + 1)
            self.timer.start(min(300_000, 4000 * 2 ** (self.failures - 1)))

    def stop(self):
        self.timer.stop()
        if self.reply is not None:
            reply = self.reply
            self.reply = None
            reply.finished.disconnect()
            reply.abort()
            reply.deleteLater()
