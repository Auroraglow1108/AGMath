# AGMath 安装登记

桌面客户端在用户确认同步后登记。后台按本机生成的随机安装 ID 去重，允许断线后补传。数据为昵称、头像、签名、API 测试状态及维护登记所需的标识与时间。API 测试由桌面客户端完成。

## 本机联调

在本目录安装 `requirements.txt` 中的依赖。为本次运行设置 `AGMATH_ADMIN_PASSWORD`（用密码管理器生成至少 24 位的密码）。然后启动：

```powershell
python -m waitress --listen=127.0.0.1:8765 --call registry:create_app
```

管理员在浏览器打开 `http://127.0.0.1:8765/admin`，用户名为 `admin`。端点 `/health` 可用于部署探活。用本机地址联调桌面端时，在启动 AGMath 的进程里设置 `AGMATH_PROFILE_URL=http://127.0.0.1:8765`。

## 公网部署

可用本目录的 Dockerfile 在支持持久卷的主机上运行，服务监听容器的 8080 端口。将密码注入 `AGMATH_ADMIN_PASSWORD`，把持久卷挂载到 `/data`，确保容器用户 UID 10001 可写。对外只发布由正常证书保护的 HTTPS 地址，8080 端口供 HTTPS 反向代理访问。为写入入口配置请求限速，维护数据库备份。

桌面发行包可在 `assets/profile-sync.json` 中写入 `{"url":"https://登记服务域名"}`。也可以用 `AGMATH_PROFILE_URL` 作部署时覆盖。头像、用户名及签名页面维持同一个保存入口。请用真实安装包从目标地区的校园网、宽带及手机热点测试 HTTPS 和首次登记。

数据库列 `api_status` 表示客户端最近一次对所保存配置的测试结果。安装登记属于设备侧自助登记，管理员列表的合计单位是已登记安装。
