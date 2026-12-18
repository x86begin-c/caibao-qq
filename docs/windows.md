# Windows 本机扫码版

[Windows x64 完整运行包](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.4.0/caibao-1.4.0-windows-x64.zip) · [SHA-256 校验文件](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.4.0/caibao-1.4.0-windows-x64.zip.sha256) · [快速说明](windows.txt) · [服务器扫码版](server-qq.md)

## 下载与启动

使用 Windows 10 或 11 x64。完整运行包包含预构建的财宝前端、Windows 64 位 CPython 3.14.11 和锁定的应用依赖。无需安装 Python、Node.js、Docker Desktop 或 WSL。GitHub 自动生成的 Source code 压缩包不含这些运行文件。

**个人 QQ 的依赖单独准备。** 本包不分发 NapCat、QQ 或其他人的登录状态。电脑需有可信且获许可的兼容 Windows Node 组件，或一份可在本机导入的完整 ZIP。只安装普通桌面 QQ 无法提供扫码接口。历史 NapCat 许可限制商用，需先确认[第三方许可与平台规则](research.md#个人-qq-扫码依据)。

1. 在 PowerShell 中用 `Get-FileHash .\caibao-1.4.0-windows-x64.zip -Algorithm SHA256` 核对下载文件，与发布页或校验文件比对。解压整个 ZIP 到自己可写的短路径，例如 `D:\Caibao`，避免从压缩包里直接启动。
2. 双击 **启动财宝.cmd**。发现可用组件时会显示本机路径和文件摘要，首次由本人确认。已经导入且文件未变化时自动复用。若暂不导入，仍可创建管理员、使用后台，扫码页将显示准备步骤。
3. 财宝在启动窗口里显示实际后台地址并尝试打开浏览器。第一次创建管理员需使用同一窗口内的一次性初始化码。已有财宝用户凭原密码登录。
4. 在 **QQ 账号管理** 点 **扫码登录个人 QQ**，用手机 QQ 扫描并核对登录设备。财宝自动建立连接并核验账号。已登录的实例和账号迁移需要核对 QQ 号后确认。无需手填 OneBot 令牌、端口和 WebSocket 地址。
5. 保持启动窗口和电脑运行。关掉浏览器后 QQ 连接可继续。按 Ctrl+C 停止应用和它启动的 QQ 子进程。退出授权请在手机 QQ 的登录设备管理里操作。下次启动时仅在本人勾选且平台授权允许时尝试恢复登录。

如果已有长期在线的服务器，直接从 Windows 浏览器和 iPhone Safari 打开服务器 HTTPS 地址即可，无需再启动 Windows 本机版。手机访问 Windows 本机部署请使用[受控 HTTPS 接入](devices.md)，不要直接在 iPhone 上打开 `127.0.0.1`。

## 个人 QQ 组件

支持上游 [Windows Node 包的发行结构](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/.github/workflows/release-publish.yml)。此结构包含自己的 QQ 客户端组件和 Node。请核对程序来源、许可和发布者提供的哈希。ZIP 导入显示压缩包的 SHA-256，目录导入显示所选程序文件的组合摘要。激活前复核文件，后续每次启动核对已导入的程序。摘要仅用于比对，不能独立证明文件可信。

|现有文件|首次导入方式|
|---|---|
|原有兼容安装|会检查财宝目录中的 `NapCat`、`NapCat.Shell.Windows.Node`、环境变量 `NAPCAT_HOME` 指向的路径和 `C:\NapCat\app`。兼容的小鲸鱼旧安装可复用。首次需在本机确认。|
|独立 ZIP|将 `NapCat.Shell.Windows.Node.zip` 放到启动脚本旁，或将文件拖到 **启动财宝.cmd**。支持包内多一层目录。|
|其他目录|双击 **导入 QQ 组件.cmd**，选择运行包 ZIP，或在完整的应用目录里选择 `node.exe`。请勿选择系统 Node 安装目录。|
|没有组件|可先使用管理台。原项目停止发布，核对时历史 Windows 下载地址返回 404。部署者可从自己有权使用的原安装或备份导入。不会自动拉取其他人的镜像或可执行文件。|

需要同一目录内的 `node.exe`、`index.js`、`wrapper.node`、`package.json`、`config.json`、`napcat/napcat.mjs` 和上游附带的其他二进制依赖。导入器检查目录结构、x64 程序头和 `NAPCAT_WORKDIR`、`NAPCAT_QQ_DATA_DIR` 隔离能力标识。旧版、精简版或将这些标识封装在别处的发行包可能无法通过检查。缺少组件时不会用演示码或官方机器人代替。完整兼容性以本机实际登录验证为准。

本机导入功能与网页分开。只有使用本机启动器的人可以选择程序文件，管理网页不提供上传或执行入口。导入会排除原安装的登录目录、WebUI 与 OneBot 配置、插件、缓存和日志，不会直接改写外部安装。不要导入来路不明的程序。子进程使用当前 Windows 用户权限，目录隔离不能代替系统安全沙箱。

## 账号与端口

在完整包目录打开 PowerShell，正常启动时只需双击。可选参数如下。

```powershell
.\start-windows.cmd --check
.\start-windows.cmd --install
.\start-windows.cmd --slots 2
```

- `--check` 检查内置依赖、前端和已导入程序摘要。不会启动 QQ、登录或发送消息。`--install` 手动选择组件。`--slots` 接受 1、2、3，首次默认 1，后续保留上次选择。减少数量会保留数据，建议先暂停相关任务并退出不再需要的设备。
- 只有一份财宝服务可以使用同一 Windows 运行目录。每个位置独立启动一个进程。管理后台仅绑定本机，首次依次尝试 3000、31760、31761 并记住选中的端口。可在首次配对前设置环境变量 `PORT`。配对后变更端口会令旧反向连接不再匹配，请保留原端口。
- QQ WebUI 使用本机 `127.0.0.1` 上的 16609、16610、16611。占用时不接管现有进程。每个位置单独生成私密管理密钥，消息端只添加必要的反向连接。不得向公网开放这些端口。
- 如需旧版服务器 Docker 入口，使用[通用运行包](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.4.0/caibao-1.4.0.zip)的 `start-qq.cmd`，或显式执行 `.\start.cmd qq`。Windows 完整包中的 `start.cmd` 和 `start-qq.cmd` 默认走本机运行。通用源码版的 `start-windows.cmd` 需 64 位 Python 3.11+，无构建产物时还需 Node.js 22.12+。

## 数据、迁移和撤销

|位置|保存内容|
|---|---|
|`%LOCALAPPDATA%\Caibao\data`|默认新安装的管理数据库、主密钥、管理员初始化码与备份|
|`%LOCALAPPDATA%\Caibao\runtime`|确认过的本地组件副本与选中版本摘要|
|`%LOCALAPPDATA%\Caibao\profiles\qq1`|首个 QQ 的登录数据、配对密钥、独立协议配置。其他位置对应 `qq2` 与 `qq3`|
|`%LOCALAPPDATA%\Caibao\console-port` 和 `slots`|上次管理端口和账号位置数量|

- 同一 Windows 用户升级完整包，先退出旧程序并备份，解压新版到新的短路径再启动。请勿同时运行两份后台。更换 Windows 用户、系统盘或 QQ 组件可能触发平台重新验证。
- 原生版项目根目录若已有 `data\yunqiao.db` 或 `data\master.key`，该目录会优先沿用。跨目录升级可在启动前设置 `$env:DATA_DIR = 'D:\原安装\data'`，保持原主密钥和数据库配置。`CAIBAO_WINDOWS_HOME` 可指定本机受保护的独立运行目录，建议首次启动前确定。
- 已经在 Docker 或服务器使用时，请先备份数据库、主密钥、协议配置和独立卷。Windows 版不会读取 Docker 私有卷。确需切换部署时按[数据库恢复](deployment.md#4sqlite-备份校验和恢复)保留原数据，再停止旧消息连接。核对同一 QQ 后点 **确认迁移到本机**，原令牌立即失效，客户、任务、规则和授权记录保留。
- 卸载前先在手机 QQ 中撤销对应设备，再停止财宝。确认备份后，由本人决定是否清理本机程序及状态目录。财宝内置数据库备份不包含独立主密钥、QQ 客户端状态与协议设置。

## 故障处理

**只有空白后台或创建管理员页**　检查是否使用了正确目录、Windows 用户和启动方式。关掉重复实例，核对 `DATA_DIR` 与原数据库。不要在未知安装里重新创建管理员。

**无法导入或提示程序发生变化**　先确认是 Windows Node 完整版，校验文件来源。保留数据目录，使用 **导入 QQ 组件.cmd** 重新选择可信的完整版本。若已有程序文件被更改，请由本机管理员排查。不要关闭系统防护或使用未知补丁。

**组件启动后退出**　检查磁盘空间、完整解压、Windows 版本和运行库。必要时按[微软说明](https://learn.microsoft.com/zh-cn/cpp/windows/latest-supported-vc-redist)核对 x64 Visual C++ 运行库。运行包导入完成不等于个人 QQ 已经登录，以上线回执为准。

**出现补充验证**　只在手机 QQ 中完成本人设备验证。电脑页面显示二维码时不要转发、截图或交给第三方。服务器或电脑休眠、网络中断及授权过期都可能需要重新扫码。
