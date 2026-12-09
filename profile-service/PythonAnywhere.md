# AGMath · PythonAnywhere 免费试用部署

使用账号自己的 HTTPS 子域名。后台应用使用 Flask，登记数据库与管理员密码放在账号的私有目录。部署使用 PythonAnywhere 的单 Web worker 和 SQLite 回滚日志模式。

1. 注册免费的 Beginner 账号并完成验证。确认能进入控制台的 **Web** 标签页。
2. 在 **Files** 上传 `AGMath-Profile-Service-PythonAnywhere.zip` 到账号主目录。
3. 用 PythonAnywhere 的 Bash 控制台执行以下命令。最后一条命令会私下询问管理员密码。建议在密码管理器中生成至少 24 个字符，账号密码和后台密码分别保存。

   ```bash
   mkdir -p ~/agmath-registry
   unzip -n ~/AGMath-Profile-Service-PythonAnywhere.zip -d ~/agmath-registry
   python3.13 -m venv ~/.virtualenvs/agmath-registry
   ~/.virtualenvs/agmath-registry/bin/pip install -r ~/agmath-registry/requirements.txt
   ~/.virtualenvs/agmath-registry/bin/python ~/agmath-registry/set_admin_password.py
   ```

4. 在 **Web → Add a new web app** 选择免费的 `用户名.pythonanywhere.com` 子域名，选择 **Manual configuration → Python 3.13**。
5. 将 **Virtualenv** 设置为 `~/.virtualenvs/agmath-registry`。在 **WSGI configuration file** 中使用以下内容，保存后打开 **Force HTTPS**，再点击 **Reload**。

   ```python
   from pathlib import Path
   import sys

   sys.path.insert(0, str(Path.home() / 'agmath-registry'))
   from pythonanywhere_wsgi import application
   ```

6. 打开 `https://你的用户名.pythonanywhere.com/health`，确认返回 `{"status":"ok"}`。用 `/admin` 验证后台，用户名为 `admin`。在一个全新的 AGMath 试用数据目录中测试首次登记、修改昵称、头像更新和 API 状态更新，然后重新加载 Web 应用验证数据保留。
7. 验收通过后，将 HTTPS 基地址写进电脑版的发行配置 `assets/profile-sync.json` 的 `url`。用校园网、家庭宽带和手机热点各自运行安装包实测。免费 Web 应用有一个月有效期，留意 Web 页显示的到期时间。

[注册入口](https://www.pythonanywhere.com/registration/register/beginner/) · [Flask 部署文档](https://help.pythonanywhere.com/pages/Flask/) · [免费版说明](https://help.pythonanywhere.com/pages/FreeAccountsFeatures)
