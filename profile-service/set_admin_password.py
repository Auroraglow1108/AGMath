"""Set the initial dashboard password in the hosting account's private directory."""
from getpass import getpass
import os
from pathlib import Path


def main():
    folder = Path.home() / '.agmath-registry'
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / 'admin-password'
    if target.exists():
        raise SystemExit('管理员密码已设置。')
    password = getpass('设置管理员密码（至少 24 个字符）：').strip()
    if len(password) < 24 or password != getpass('再次输入管理员密码：').strip():
        raise SystemExit('密码过短，或两次输入不同。')
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit('管理员密码已设置。') from None
    with os.fdopen(fd, 'w', encoding='utf-8') as file:
        file.write(password + '\n')
    print('已初始化管理员账号 admin。')


if __name__ == '__main__':
    main()
