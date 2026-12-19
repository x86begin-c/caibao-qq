# Windows 本机扫码版

[Windows x64 完整运行包](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.7.0/caibao-1.7.0-windows-x64.zip) · [SHA-256 校验文件](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.7.0/caibao-1.7.0-windows-x64.zip.sha256) · [快速说明](windows.txt) · [服务器扫码版](server-qq.md)

## 下载与启动

使用 Windows 10 或 11 x64。完整运行包包含预构建的财宝前端、Windows 64 位 CPython 3.14.11、Node.js 24.22.3、Icalingua++ 协议库和锁定的应用依赖。无需安装 Python、Node.js、Docker Desktop 或 WSL。GitHub 自动生成的 Source code 压缩包不含这些运行文件。

### Icalingua++ 直接启动

核对 ZIP 的 SHA-256 后完整解压。双击 **启动财宝-Icalingua++.cmd**。首次使用窗口里的一次性初始化码创建管理员。进入 **QQ 账号管理 → Icalingua++ 扫码**，填写本人 QQ 号后用同一个手机账号扫码确认。组件已经随包提供，启动时无需下载 QQ 或 NapCat。可在 **申请中心** 选择群友和批量提交入群申请。详见[操作、权限和状态](icalingua.md)。

### NapCat 启动

**全新安装只需确认一次组件来源。** GitHub 公开包由本机安装器按需下载 QQ 与 NapCat，已有个人离线包则直接核验随包文件。仅使用已获许可的可信程序。NapCat 限制商业用途，商业使用须另获授权。详见[组件来源、文件摘要与许可](qq-components.md)。

1. 在 PowerShell 中用 `Get-FileHash .\caibao-1.7.0-windows-x64.zip -Algorithm SHA256` 核对下载文件，与发布页或校验文件比对。解压整个 ZIP 到自己可写的短路径，例如 `D:\Caibao`，避免从压缩包里直接启动。
2. 双击 **启动财宝.cmd**。全新安装确认信任来源并有权使用时选择 **是**，自动安装小鲸鱼同版 4.18.42。**否** 可另选文件，**取消** 只打开管理台。已发现其他安装时先核对路径及摘要，已导入且文件未变化时直接沿用。
3. 财宝在启动窗口里显示实际后台地址并尝试打开浏览器。第一次创建管理员需使用同一窗口内的一次性初始化码。已有财宝用户凭原密码登录。
4. 在 **QQ 账号管理** 点 **扫码登录个人 QQ**，用手机 QQ 扫描并核对登录设备。财宝自动建立连接并核验账号。已登录的实例和账号迁移需要核对 QQ 号后确认。无需手填 OneBot 令牌、端口和 WebSocket 地址。
5. 保持启动窗口和电脑运行。关掉浏览器后 QQ 连接可继续。按 Ctrl+C 停止应用和它启动的 QQ 子进程。退出授权请在手机 QQ 的登录设备管理里操作。下次启动时仅在本人勾选且平台授权允许时尝试恢复登录。

如果已有长期在线的服务器，直接从 Windows 浏览器和 iPhone Safari 打开服务器 HTTPS 地址即可，无需再启动 Windows 本机版。手机访问 Windows 本机部署请使用[受控 HTTPS 接入](devices.md)，不要直接在 iPhone 上打开 `127.0.0.1`。

## 版本切换与离线整合包

首次可以直接双击任意一个启动入口。切换之前按 Ctrl+C 停止当前财宝，备份原数据。请在短路径下保留至少 3 GB 可用空间，另为消息和附件留足空间。

|双击文件|本机操作|
|---|---|
|**启动财宝.cmd**|沿用最近一次成功安装的版本。全新安装默认使用 QQ 9.9.31-49738 与 NapCat 4.18.42。|
|**使用新版 QQ 核心.cmd**|安装 QQ 9.9.38-55398 与社区版 NapCat 4.20.0。全新公开版需下载约 473.4 MiB。双版本离线包内已有必要文件，无需另行下载。|
|**切回小鲸鱼版本.cmd**|核验并选择 4.18.42，保留账号位置和财宝数据。切换作用于本机的所有账号，QQ 可能要求重新扫码。|
|**生成离线整合包.cmd**|确认有权制作个人副本后，选 **是** 打包 4.18.42 和 4.20.0，选 **否** 只打包 4.18.42，选 **取消** 退出。打包时不会启动 QQ。|
|**导入 QQ 组件.cmd**|手动选择已有的完整兼容安装或独立 ZIP。|

- 公开版首次获取组件时需要访问 GitHub。新版另需从 NuGet 获取 7-Zip 命令行工具。按固定摘要核对后，安装器仅提取 16 个必要文件，不执行腾讯安装向导。双版本离线整合包可以断网安装两个版本，请完整解压并保留 `qq-packages` 目录。实际扫码和保持 QQ 在线需要网络。
- 打包器根据发行文件清单核对财宝程序。优先采用原始压缩包，或从已核验的小鲸鱼安装提取与记录摘要完全匹配的程序文件。缺少的部分从固定来源补齐。修改版组件、清单之外的 QQ 版本或自建源码目录不能作为打包依据。双版本包只收录新版 QQ 的 16 个指定文件，不收录安装器和解包工具。
- 生成的 `caibao-1.7.0-windows-x64-qq.zip` 和同名 `.sha256` 在启动脚本旁。单版本文件名另有 `-whale` 后缀。不会覆盖旧文件。仅在本人获许可的设备间复制，不要上传至公开网盘或 GitHub。
- 离线包不迁移登录状态、财宝数据库、管理员、API 密钥、自定义插件或聊天记录。另一台设备要创建管理员并重新扫码。需要保留业务数据时请单独按下面的迁移说明操作。
- 网络安装只从[固定版本列表](qq-components.md)获取文件，确认前不会下载或启动新组件。选择手动导入时，用户须自己核验文件来源。不同版本使用独立的程序文件，安装校验失败不会切换生效版本。无需卸载现有桌面 QQ。

## 个人 QQ 组件

支持上游 [Windows Node 包的发行结构](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/.github/workflows/release-publish.yml)。此结构包含自己的 QQ 客户端组件和 Node。请核对程序来源、许可和发布者提供的哈希。ZIP 导入显示压缩包的 SHA-256，目录导入显示所选程序文件的组合摘要。激活前复核文件，后续每次启动核对已导入的程序。摘要仅用于比对，不能独立证明文件可信。

|现有文件|首次导入方式|
|---|---|
|原有兼容安装|会检查财宝目录中的 `NapCat`、`NapCat.Shell.Windows.Node`、环境变量 `NAPCAT_HOME` 指向的路径和 `C:\NapCat\app`。兼容的小鲸鱼旧安装可复用。首次需在本机确认。|
|独立 ZIP|将 `NapCat.Shell.Windows.Node.zip` 放到启动脚本旁，或将文件拖到 **启动财宝.cmd**。支持包内多一层目录。|
|其他目录|双击 **导入 QQ 组件.cmd**，选择运行包 ZIP，或在完整的应用目录里选择 `node.exe`。请勿选择系统 Node 安装目录。|
|没有组件|确认后从固定的 GitHub 社区存档获取基础包，约 118.4 MiB。也可先只使用管理台。普通桌面 QQ 不提供所需接口。|

需要同一目录内的 `node.exe`、`index.js`、`wrapper.node`、`package.json`、`config.json`、`napcat/napcat.mjs` 和上游附带的其他二进制依赖。导入器检查目录结构、x64 程序头和 `NAPCAT_WORKDIR`、`NAPCAT_QQ_DATA_DIR` 隔离能力标识。旧版、精简版或将这些标识封装在别处的发行包可能无法通过检查。缺少组件时不会用演示码或官方机器人代替。完整兼容性以本机实际登录验证为准。

本机导入功能与网页分开。只有使用本机启动器的人可以选择程序文件，管理网页不提供上传或执行入口。导入会排除原安装的登录目录、WebUI 与 OneBot 配置、插件、缓存和日志，不会直接改写外部安装。不要导入来路不明的程序。子进程使用当前 Windows 用户权限，目录隔离不能代替系统安全沙箱。

## 账号与端口

在完整包目录打开 PowerShell，正常启动时只需双击。可选参数如下。

```powershell
.\start-windows.cmd --check
.\start-windows.cmd --install
.\start-windows.cmd --slots 2
.\start-windows.cmd --edition latest
.\start-windows.cmd --edition community
.\start-windows.cmd --edition whale
.\start-windows.cmd --edition m
.\start-windows.cmd --bundle
```

- `--check` 检查内置依赖、前端、所选程序和随包组件摘要。不会启动 QQ、登录或发送消息。`--install` 手动选择组件。`--slots` 接受 1、2、3，首次默认 1，后续保留上次选择。减少数量会保留数据，建议先暂停相关任务并退出不再需要的设备。
- `--edition latest` 和 `--edition whale` 对应两个切换入口。`--edition community` 可在 QQ 9.9.31 上单独切换到 4.20.0 社区核心，已有基础包时只需再获取约 34.3 MiB。`--edition m` 可单独安装 NapCat-M 4.18.45，需要独立的完整包或访问 GitHub。该分支启用自己的用户名认证。遇到密码更新或两步验证要求时须先完成验证。`--bundle` 对应离线打包入口。
- 只有一份财宝服务可以使用同一 Windows 运行目录。每个位置独立启动一个进程。管理后台仅绑定本机，首次依次尝试 3000、31760、31761 并记住选中的端口。可在首次配对前设置环境变量 `PORT`。配对后变更端口会令旧反向连接不再匹配，请保留原端口。
- QQ WebUI 使用本机 `127.0.0.1` 上的 16609、16610、16611。占用时不接管现有进程。每个位置单独生成私密管理密钥，消息端只添加必要的反向连接。不得向公网开放这些端口。
- 如需旧版服务器 Docker 入口，使用[通用运行包](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.7.0/caibao-1.7.0.zip)的 `start-qq.cmd`，或显式执行 `.\start.cmd qq`。Windows 完整包中的 `start.cmd` 和 `start-qq.cmd` 默认走本机运行。通用源码版的 `start-windows.cmd` 需 64 位 Python 3.11+，无构建产物时还需 Node.js 22.12+。

## 数据、迁移和撤销

|位置|保存内容|
|---|---|
|`%LOCALAPPDATA%\Caibao\data`|默认新安装的管理数据库、主密钥、管理员初始化码与备份|
|`%LOCALAPPDATA%\Caibao\qq-packages`|通过摘要验证的程序压缩包、新版 QQ 安装文件和已提取的 16 个文件，退出后可移至安全目录|
|`%LOCALAPPDATA%\Caibao\runtime`|确认过的本地组件副本与选中版本摘要|
|`%LOCALAPPDATA%\Caibao\profiles\qq1`|首个 QQ 的登录数据、配对密钥、独立协议配置。其他位置对应 `qq2` 与 `qq3`|
|`%LOCALAPPDATA%\Caibao\console-port` 和 `slots`|上次管理端口和账号位置数量|

- 同一 Windows 用户升级完整包，先退出旧程序并备份，解压新版到新的短路径再启动。请勿同时运行两份后台。更换 Windows 用户、系统盘或 QQ 组件可能触发平台重新验证。
- 原生版项目根目录若已有 `data\caibao.db` 或 `data\master.key`，该目录会优先沿用。旧版本的默认数据库也会自动识别，保留原文件和主密钥。跨目录升级可在启动前设置 `$env:DATA_DIR = 'D:\原安装\data'`，保持原主密钥和数据库配置。`CAIBAO_WINDOWS_HOME` 可指定本机受保护的独立运行目录，建议首次启动前确定。
- 已经在 Docker 或服务器使用时，请先备份数据库、主密钥、协议配置和独立卷。Windows 版不会读取 Docker 私有卷。确需切换部署时按[数据库恢复](deployment.md#4sqlite-备份校验和恢复)保留原数据，再停止旧消息连接。核对同一 QQ 后点 **确认迁移到本机**，原令牌立即失效，客户、任务、规则和授权记录保留。
- 卸载前先在手机 QQ 中撤销对应设备，再停止财宝。确认备份后，由本人决定是否清理本机程序及状态目录。财宝内置数据库备份不包含独立主密钥、QQ 客户端状态与协议设置。

## 故障处理

**只有空白后台或创建管理员页**　检查是否使用了正确目录、Windows 用户和启动方式。关掉重复实例，核对 `DATA_DIR` 与原数据库。不要在未知安装里重新创建管理员。

**下载失败或校验不符**　安装器会停止安装。检查网络和系统时间。若提示缓存异常，先关闭财宝，将提示中对应的异常文件或 QQNT 组件文件夹移出 `%LOCALAPPDATA%\Caibao\qq-packages` 后重试。若异常在随包文件中，重新核对整包 SHA-256 并完整解压。不要删除 `profiles` 或 `data`。无法访问下载站时，可从本人另一台获授权的电脑生成离线包。

**无法导入或提示程序发生变化**　先确认是 Windows Node 完整版，校验文件来源。保留数据目录，使用 **导入 QQ 组件.cmd** 重新选择可信的完整版本。若已有程序文件被更改，请由本机管理员排查。不要关闭系统防护或使用未知补丁。

**组件启动后退出**　检查磁盘空间、完整解压、Windows 版本和运行库。必要时按[微软说明](https://learn.microsoft.com/zh-cn/cpp/windows/latest-supported-vc-redist)核对 x64 Visual C++ 运行库。运行包导入完成不等于个人 QQ 已经登录，以上线回执为准。

**出现补充验证**　只在手机 QQ 中完成本人设备验证。电脑页面显示二维码时不要转发、截图或交给第三方。服务器或电脑休眠、网络中断及授权过期都可能需要重新扫码。

## 用 Codex 启动财宝 1.7.0

以下文字可复制到 Windows 本机的 Codex。默认选择 Icalingua++，已有 NapCat 用户可继续沿用之前的启动入口。

```text
请在我的 Windows 10/11 x64 电脑上安装并启动财宝 QQ 机器人 1.7.0，以当前用户权限操作。先检查现有安装、进程、端口和数据位置。升级先正常停机并备份，保留原数据、密钥和组件，不要创建第二个空库。从 https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.7.0/ 下载 caibao-1.7.0-windows-x64.zip 和同名 .zip.sha256，使用 Get-FileHash 核对 SHA-256，不一致则停止。完整解压到用户可写的独立短路径，运行 start-windows.cmd --check。全新安装用“启动财宝-Icalingua++.cmd”，已有 NapCat 环境沿用“启动财宝.cmd”。检查本机 /health 和后台登录页，保留进程并告诉我访问地址。QQ 扫码、设备确认和联系申请由我本人操作，不要读取登录资料、二维码、初始化码或密码。
```
