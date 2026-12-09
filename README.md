# AGMath

数学学习工作台。Windows 版支持 PDF 书架、目录与习题索引、教材问答、作业批改、自检与限时考试、学习记录和错题 PDF。

## Windows 0.5.5

在仓库根目录使用 Python 3.13。

    python -m pip install -r source/requirements.txt
    python source/app.py

需要 MathJax 公式渲染时，安装 Node.js 后在 assets/formula-runtime 目录运行 npm install。默认使用本地 library 目录，可用 AGMATH_HOME 单独指定资料目录。导入自己有权使用的 PDF，AI 功能需在应用内配置兼容服务和密钥。公开版使用空书架，按需导入教材。

## 网页和服务源码

- web 是 Cloudflare/Sites 网页版源码。在 web 中用 Node.js 22 运行 npm ci，再运行 npx vite build --configLoader runner。D1、R2 和 WorkOS 需自行配置，数据库绑定和桶绑定分别为 DB 和 BUCKET。数据库变更见 web/drizzle。
- web-tiana 是 Tiana 试用版。前端用 npm ci 和 npm run build 构建，后端 Go 源码位于 backend，数据库结构见 schema.sql。需自行绑定 Tiana 函数、SQLite 数据库与文件存储，并设置 VITE_TIANA_FUNCTION_ID。
- profile-service 是可选的资料登记服务。桌面端默认不连接远程登记，通过 AGMATH_PROFILE_URL 可配置自己的服务，见目录中的 README。

教材、原文索引、作业、个人资料、生产部署配置和密钥均排除。第三方模型、字体和样式各自沿用原许可。
