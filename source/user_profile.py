"""Desktop profile and persistent pending-registration state."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

from core import ROOT


API_STATES = {'unconfigured', 'untested', 'connected', 'failed'}


def load():
    profile = {
        'name': '', 'signature': '', 'avatar': '', 'consent': None,
        'installation_id': '', 'installation_token': '', 'revision': 0,
        'synced_revision': 0, 'api_status': 'unconfigured',
    }
    try:
        saved = json.loads((ROOT / 'data/profile.json').read_text('utf8'))
        if isinstance(saved, dict):
            for key, default in profile.items():
                if key in saved and (default is None or type(saved[key]) is type(default)):
                    profile[key] = saved[key]
    except (OSError, ValueError):
        pass
    profile['name'] = profile['name'][:24]
    if profile['api_status'] not in API_STATES:
        profile['api_status'] = 'unconfigured'
    return profile


def write(profile):
    folder = ROOT / 'data'
    folder.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=folder, suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf8') as file:
            json.dump(profile, file, ensure_ascii=False)
        os.replace(path, folder / 'profile.json')
    finally:
        Path(path).unlink(missing_ok=True)


def save(name, *, signature=None, avatar=None, consent=None):
    name = re.sub(r'[\x00-\x1f\x7f]', '', str(name)).strip()
    if not 1 <= len(name) <= 24:
        raise ValueError('昵称请输入 1–24 个字符。')
    profile = load()
    changes = {'name': name}
    if signature is not None:
        changes['signature'] = re.sub(r'[\x00-\x1f\x7f]', ' ', signature).strip()
        if len(changes['signature']) > 80:
            raise ValueError('个性签名最多 80 个字符。')
    if avatar is not None:
        changes['avatar'] = avatar
    if consent is True:
        changes['consent'] = True
    if changes.get('consent') is True and not profile['installation_token']:
        changes['installation_id'] = secrets.token_hex(16)
        changes['installation_token'] = secrets.token_urlsafe(32)
    apply_changes(profile, changes)
    return name


def apply_changes(profile, changes):
    if any(profile[key] != value for key, value in changes.items()):
        profile.update(changes)
        profile['revision'] += 1
        write(profile)


def set_api_status(status):
    if status not in API_STATES:
        raise ValueError('未知的 API 测试状态。')
    apply_changes(load(), {'api_status': status})


def confirm_sync(installation, revision):
    profile = load()
    if profile['installation_id'] != installation:
        return
    if profile['synced_revision'] < revision <= profile['revision']:
        profile['synced_revision'] = revision
        write(profile)


def avatar_from_file(path):
    from PIL import Image, ImageOps

    try:
        if Path(path).stat().st_size > 15 * 1024 * 1024:
            raise ValueError('请选择 15 MB 以内的头像图片。')
        with Image.open(path) as source:
            if source.width * source.height > 32_000_000:
                raise ValueError('图片像素过多，请缩小后再选择。')
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGBA'), (192, 192),
                                 Image.Resampling.LANCZOS)
        result = Image.new('RGB', image.size, '#edf3f2')
        result.paste(image, mask=image.getchannel('A'))
        buffer = BytesIO()
        result.save(buffer, format='PNG', optimize=True)
        return base64.b64encode(buffer.getvalue()).decode('ascii')
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError('无法读取这张头像，请选择可打开的图片。') from error
