# 开发、验证与上线验收

[首页](../README.md) · [部署](deployment.md) · [双端操作](devices.md) · [接口边界](research.md)

## 微信与多账号回归

- `python -m pytest -q tests/test_wechat.py tests/test_wechat_desktop.py tests/test_group_import.py tests/test_conversations.py` 使用隔离数据库及模拟电脑，覆盖一次性配对、过期、账号和人员隔离、授权变更、取消、断线、重启、旧草稿保护、回执核实、名单变化、过滤、整批事务、跨页查重和会话偏好。
- 完成前端构建并安装 Chromium 与 WebKit 后运行 `npm run test:wechat --prefix web` 和 `npm run test:group-import --prefix web`。使用本机回环测试进程、虚构群和模拟助手。检查分类筛选、任务核实、多目标登记、被跳过的原因和手机宽度。测试不调用真实 QQ 或微信。
- 在真实设备上先使用 `start-wechat.cmd --check`。仅在获得许可后配对，确认工作区及目标身份，使用专门的测试账号核实单条消息、申请和界面结果。检查版本可识别、界面可操作和接收方实际收到是三个独立结论。确认断开、未读变化和回执后再扩大范围。

## 从源码运行

需要 Python 3.11+、Node.js 22.12+ 和 npm。建议 Python 3.12、Node.js 24。从项目根目录启动。Linux 用 `python3 -m venv .venv`，然后 `. .venv/bin/activate`。Windows PowerShell 使用 `py -3 -m venv .venv`，然后 `.\.venv\Scripts\Activate.ps1`。如果本机策略禁止激活脚本，将下文的 `python` 替换成 `.venv\Scripts\python.exe`。发布包附带浏览器静态资源，常规使用无需安装开发依赖。

```sh
python -m pip install -r requirements-dev.txt
npm ci --ignore-scripts --prefix bridge
npm test --prefix bridge
npm audit --prefix bridge --omit=dev
cd web
npm ci
npm run build
cd ..
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000 --workers 1 --no-access-log --ws-max-size 12582912
```

默认在当前项目的 `data` 目录创建原生数据库和初始密钥。请先确认终端没有指向正式库的 `DATABASE_URL` 或 `DATA_DIR`。访问 [本机控制台](http://127.0.0.1:3000)。若想调试前端，另一个终端在 `web` 目录执行 `npm run dev`，使用 Vite 输出的网址。`/api` 会代理到本机 3000 端口。OneBot 连接直接指向后端。网页应用安装、图标与离线提示使用构建版验证。软件不开放任意协议转发或匿名调试控制台。

## 自动化测试

```sh
python -m pytest -q
python -m ruff check app scripts tests
python -m ruff format --check app scripts tests
cd web
npm run check
npx prettier --check src ../scripts/*.mjs ../bridge/test/*.cjs public/sw.js
npm audit --omit=dev
npx playwright install chromium webkit
npm run test:appearance
npm run test:workbench
npm run test:requests
npm run test:icalingua
npm run test:password
npm run test:promo
npm run test:ui
npm run test:phone
npm run test:scan
npm run test:hosted
npm run test:windows
cd ..
```

- `tests/conftest.py` 在导入应用前切到一次性目录，清除外部数据库 URL 和部署主密钥。测试只使用临时 SQLite 文件、本机测试连接和进程内 ASGI 应用。请从项目根目录执行。前端资源测试要求先构建 `web/dist`。
- 浏览器脚本使用根目录 `.venv` 下的 Python，或环境变量 `PYTHON` 指定的解释器。脚本在本机随机端口启动独立服务、协议测试对端和临时数据库，跳过外部头像请求，完成后关闭浏览器及测试服务。截图保存在 `scratch/ui-check`，不写入业务数据目录。Linux 上可通过 Playwright 官方安装指导补齐系统库。已有兼容系统 Chromium 时可通过 `CHROMIUM` 变量指定其可执行文件。
- `test:appearance` 从空库开始，验证 320 到 1920 像素宽的页面、主题偏好持久化和只读角色可见范围。`test:ui` 会在协议测试对端收到已授权发送后，保存浅色、深色和窄屏的运营概览截图。
- `test:requests` 验证当前 QQ 的未读状态、批量审批中止、网关超时、带引号的单列 CSV、预检排除项、跨页选择群成员、验证语、群口令和分步交接。所有申请均在独立测试对端处理。
- `test:phone` 同时运行两个独立浏览器会话。桌面端使用 Chromium，手机端采用 Playwright WebKit 与 iPhone 13 设备描述，检查触摸和多种屏幕宽度。断网测试在后台真实响应返回前触发离线事件，检查迟到的回执不会清除提示，重连不会重复发送。浏览器模拟无法覆盖真实 iOS 上的系统相机、QQ 登录操作、Safari 省电挂起、系统分享菜单和全部 HEIC 编解码器。
- `test:scan` 通过两个隔离的本机 HTTP 服务与真实 WebSocket 连接，验证桌面与移动扫码界面、TOTP、二维码刷新、确认接入、同步及清除管理授权。测试二维码无登录能力，不连接腾讯。
- `test:hosted` 使用临时密钥卷和隔离协议端，在 Chromium 和 iPhone 尺寸的 WebKit 中验证免填表、取消不建号、手机确认后自动接入、关闭桌面浏览器后仍在线、重开核对号码与恢复开关。模拟扫码只在测试端提供，正式服务无模拟登录入口。
- `test:password` 在隔离测试进程中模拟 Windows 本机能力和 SDK 返回，验证取码失败后原号切换、三项检查正常、主动取消、关页、错误、设备验证、窄屏和深色模式。检查所有管理请求都不含密码和验证码。`bridge/test/windows-login.test.cjs` 另行使用真实 SDK 的登录入口，在建立网络连接前截停，核实一次性摘要的交接和清除。测试图片只包含虚构的本机测试参数。
- `test:windows` 使用独立的本机模式配置，在 Chromium 和 WebKit 检查 Windows 账号提示、缺失组件提示、扫码自动配对、切换设备和重新连接。浏览器用例无法代替真实 Windows 进程和手机 QQ 的上线验证。
- `npm run build` 同时进行 Vue TypeScript 类型检查与产物构建。格式检查只读。变更源码后，应重新构建再运行浏览器测试。
- `test:workbench` 在独立临时库内运行实际管理端，检查概览范围、快捷操作、会话阅读进度、跨页整理、排期、模板撤销和结构检查、CSV 数值和执行记录定位。通过回环 HTTP 服务检查多轮试答。Chromium 与 WebKit 的请求限制在测试机本地，不接入真实 QQ 或付费模型。`scripts/ui_records.py` 只在显式启用浏览器测试数据、且数据目录为隔离测试目录时生成记录。

## 自动化用例覆盖范围

|文件|核验内容|
|---|---|
|`tests/test_conversations.py`|按会话分页与搜索、私聊和群聊同号、未读快照、旧库迁移、离线与退订保护|
|`tests/test_directory.py`|名单分类、授权隔离、跨账号和类型拒绝、标签上限、整批回滚、审计与账号统计|
|`tests/test_calendar.py`|单次、周期与 Cron 的日期边界、日内重复、按账号类型过滤、预览不执行|
|`tests/test_reports.py`|北京时间、等长区间、去重人数、执行结果和历史过滤|
|`tests/test_applications.py`|收到的申请、群角色核验、群好友口令、退订和重复过滤、成员变更、批量导入、回执丢失、重启恢复及人工核实|
|`tests/test_reads.py`|未读进度的用户和账号隔离、过期快照、越界消息、筛选及跨端持久化|
|`scripts/requests-test.mjs`|真实临时数据库、隔离 OneBot 连接、跨页选人、群号 CSV、审批中途停止、自动规则试算、手机筛选与双端阅读进度|
|`scripts/promo-test.mjs`|Chromium 与 WebKit 的悬浮窗布局、收起记忆、拖动、复制和手动复制、导航与扫码弹窗。拦截外链验证新窗口与来源隔离，无需访问充值网站。|
|`tests/test_auth_crm.py`|管理员初始化、密码散列、登录限制、请求来源、角色、令牌加密、CRM CSV、知识库、上海时区统计|
|`tests/test_devices.py`|按用户隔离的会话、过期和远程退出、HTTPS Cookie、旧表升级、手机静态资源与私有响应保护|
|`tests/test_windows_bundles.py`|固定来源、重定向、响应大小、缓存校验、QQ 安装资源与工具校验、选择与回退、独立 Shell、M 认证、离线包导出及隐私排除|
|`tests/test_icalingua.py`、`bridge/test/adapter.test.cjs`|真实 SDK 离线加载、进程通信、扫码隔离、协议迁移、名单核验、断线、按号检索、并发防重和中断恢复。`scripts/icalingua-test.mjs` 在桌面 Chromium 与 iPhone 尺寸的 WebKit 上通过本机协议测试进程核对交互，不使用真实 QQ|
|`tests/test_windows.py`|Windows 包结构、异常路径、导入与复用、完整性校验、数据隔离、进程参数、端口冲突、凭据保护、未导入时阻止配对|
|`tests/test_hosted.py`|独立持久密钥、错误挂载、初次自动配对、旧账号核对、迁移、令牌轮换、恢复开关和实例隔离。|
|`tests/test_napcat.py`|二维码来源、双因素认证、设备隔离、账号切换、配置冲突与读回、重试、非 NapCat 协议拒绝|
|`tests/test_onebot.py`|多账号握手、事件、回执、名单、审批、欢迎语、授权范围、旧设置兼容、退订、去重、暂停恢复与断线|
|`tests/test_outreach.py`|可见群成员申请记录、通知和名单双路径核验、退订、授权筛选及混合群发|
|`tests/test_flow.py`|单次和周期日期、Cron、工作流校验、回调验签与去重、条件分支、审批、失败暂停与示例导入|
|`tests/test_integrations.py`|本机 OpenAI 兼容接口、站点适配器、商品价格库存、多轮上下文、隔离、敏感问题转人工和访问限制|
|`tests/test_upgrade.py`|原数据库与 WAL 保护、主密钥冲突、旧会话退出、跨版本备份排序与保留|
|`tests/test_maintenance.py`|管理员恢复、数据库完整性、密钥不符、原库保护、停机恢复和禁止旧任务自动重发|
|`tests/test_release.py`|中文空格路径、解压时间戳和前端源文件或构建产物变动检测|
|`scripts/appearance-test.mjs`|财宝标识、四套配色、深浅切换、快捷搜索权限、空数据状态、趋势图键盘交互、群发与群友快捷入口、CSV 下载和八种视口布局|
|`scripts/browser-test.mjs`|首次登录、17 个栏目、录入和保存、图编辑、实时数据、备份、深色模式和窄屏布局|
|`scripts/phone-test.mjs`|访问二维码与清单、双端登录、触摸添加群友、授权群发、大图压缩、跨端回执、横竖屏、离线恢复和撤销其他设备|

隔离测试对端只实现每个用例所需的标准动作。它不进入 Docker 运行镜像，正常启动不会自动连接它。账号登录、群成员隐私和对方接受申请等操作必须在具备权限的真实环境中另行验收。

## 交付前检查

1. 构建后运行上述测试。浏览器检查重点包括短屏上能看全确认按钮、切换 QQ 后重新核验、电脑收到手机操作回执，以及重连后消息总数不变。
2. 在独立目录和独立端口验证 `docker compose config --quiet` 与 `docker compose up -d --build --wait`。确认以非 root 用户运行，`/health` 返回成功，首次初始化、登录和备份可用。重启并确认会话、客户和任务数据仍存在。避免将测试容器指向正式卷。PostgreSQL 配置见 [运维文档](deployment.md)。
3. 打包前保留 `web/node_modules` 和 `web/dist`，在根目录执行 `python scripts/release.py`。脚本收集前端生产依赖许可证、按明确文件清单生成 ZIP，校验压缩包并输出同名 `.zip.sha256`。不会包含工作区数据、密钥、环境变量文件、上游源码、浏览器、缓存或虚拟环境。
4. Linux 在包旁运行 `sha256sum -c caibao-1.8.19.zip.sha256`，Windows PowerShell 用 `Get-FileHash .\caibao-1.8.19.zip -Algorithm SHA256` 比对校验文件。另解压一份到可写目录，试启动发布包，检查没有 Node.js 时原生启动能读取预构建前端。
5. 可用 `examples/order-review.json` 和 `scripts/sign_webhook.py` 做本机联调。测试重复签名事件只触发一次，审批在重启后仍可继续。详细步骤见 [工作流与网站适配器](integrations.md)。

## Windows 版打包与验收

在隔离的 Windows 账号上打开 **Icalingua++ 登录 → 账号密码**，填本人测试号码，点 **打开本机密码窗口**。核对号码、掩码输入框、取消、等待两分钟超时和关闭登录页。取消后不应留下密码框、在线账号或临时会话文件。勿在公共机器、录屏、远程共享或自动测试中输入真实密码。需要验证真实上线时，请由本人在可信电脑操作并按手机 QQ 提示核实设备。

构建机还需要 Node.js 22.12+ 和 npm。脚本校验官方 Node.js 24.22.3 x64 压缩包与 node.exe，按 `bridge/package-lock.json` 在干净临时目录运行 `npm ci --ignore-scripts --no-bin-links`。仅从该目录收录协议依赖，避免带入已有的开发环境。解压后运行 `start-windows.cmd --check`，再用 **启动财宝-Icalingua++.cmd** 验证不安装 NapCat 也能打开后台。

1. 先完成通用包，再在 Python 3.11+ 的构建环境运行 `python scripts/windows_package.py`。脚本从 Python 官方站点获取固定 SHA-256 的 Windows x64 嵌入版，从 `requirements-windows.txt` 锁定的二进制轮子安装依赖，保留各自许可证和 CPython 的 `runtime/LICENSE.txt`。可通过 `--cache` 指定已下载的 ZIP 和 `wheels` 子目录。无需提供 QQ 文件。
2. 以 `Get-FileHash .\caibao-1.8.19-windows-x64.zip -Algorithm SHA256` 校验 Windows ZIP，解压到带中文和空格的短路径。运行 `.\start-windows.cmd --check`，确认依赖完整。用新用户目录双击启动，暂不导入，核对首次初始化、登录、备份、缺失组件提示和重启后数据保留。
3. 在真实 Windows 10 / 11 x64 上由本人导入获许可的兼容包。检查原目录不变，端口只监听回环地址。确认扫码后账号身份与手机一致，重新启动核对恢复偏好，确认关闭后台不会影响其他 QQ 进程。多账号时检查目录、私密密钥和端口分别独立。设备凭据、二维码与密钥不得出现在测试报告中。

4. 对自用离线包断网运行 `.\start-windows.cmd --check`，核对内置组件。用独立测试目录安装 4.18.42、切到 QQ 9.9.38 + 4.20.0、切回并再次启动。核对版本和账号位置，确保没有退回要求手填管理链接。检查导出内容与发行清单一致，未包含已有账号文件。真实扫码需恢复网络。

5. 分别用 **启动财宝-Icalingua++.cmd** 和普通入口取消首次准备后进入账号页。点击 **扫码登录个人 QQ**，检查 Windows 原生确认、拒绝与再次准备。初次下载显示进度，核验后自动配对。已安装的组件不重复下载。验证网页不显示管理链接输入框，不能指定下载地址、本机命令或程序路径。重试或同时打开多个页面不得启动重复进程。
6. Icalingua++ 取码超时时检查最多一次默认地址重试。已有二维码、验证、权限不足、拒绝下码或已授权恢复场景不再自动重试。点击 **检查登录环境** 后，复制的文本不得包含账号、路径、二维码、密钥或原始响应。以指定 QQ 切换到 NapCat，确认扫码不符时不会写入绑定。

7. 在隔离的 Windows 数据目录从公开版下载默认组件，中途按 Ctrl+C 或结束启动进程。重启后检查保存的字节数，核对 HTTP 206 起点与临时文件长度一致、最终 SHA-256 匹配。模拟错误区间、忽略 Range、内容截断、校验失败和旧版残留文件。网页端点 **后台下载** 再次打开，同一安装不应二次请求。
8. 另用空数据目录完整解压本人获许可的单版本离线包，阻止外网请求，检查 **启动财宝.cmd** 能核验本地组件。安装成功后复核程序摘要和第二次启动时的本机复用。测试无需启动第三方程序或输入真实 QQ 凭证。

## 服务器扫码版验收

1. 运行 `docker compose -f compose.yaml -f compose.qq.yaml --profile qq2 --profile qq3 config --quiet`。使用隔离项目名和新数据卷，检查 QQ 容器无宿主机映射端口，且只读挂载本实例的配对卷。
2. 由本人在获许可的目标环境完成真实扫码。核对实际账号、QQ 设备、服务端与闭环连接回执。关闭浏览器，用第二台设备登录后台，检查连接仍在线。
3. 保留命名卷，重启服务并观察快捷登录。腾讯要求验证时应重新扫码。核对同一账号、联系人和任务仍存在、消息连接未重复创建。测试环境使用协议替身时不能据此宣称已完成真实 QQ 登录。

## 批量入群验收

1. 在隔离环境运行 `python -m pytest -q tests/test_group_batches.py tests/test_windows_groups.py tests/test_windows.py tests/test_icalingua.py`、`npm test --prefix bridge`。覆盖账号不符、重复点击、群规则变化、满员、停止、回执不明、超时、旧设置兼容和通知核验。
2. 构建前端后运行 `npm run test:windows --prefix web`。iPhone WebKit 经真实后台和匿名管道连接 Node 客户端测试端。核对 4 个不同群号，跳过满员群、取消勾选 1 个，逐群填答案，发送后立即离开页面。再次打开应有 2 条待核验。旧名单再选中剩余可提交的 1 个，确认每个群只收到 1 条。
3. `npm run test:hosted --prefix web` 使用带鉴权的扩展测试路由。`npm run test:icalingua --prefix web` 验证本地协议、同群和非同群好友申请。上述测试不会联系真实 QQ。
4. 实机请仅用本人登录的测试账号和明确允许测试的群。先核对群资料，确认预检没有申请。提交一次，群管理员端应只收到一次，后台应为待验证。批准后等待本人入群通知或同步群列表。测试后确认群发权限没有自动开启。若无明确回执，先核对待审批列表，勿重复操作。

## 接入实际业务前

仅在自有测试账号和获许可的测试群中操作。先将 QQ 服务和外部 API 的真实配置放在专用测试实例中。不要把密钥、群成员资料或生产库提交到代码仓库。

- 在 Windows Edge 和 iPhone Safari 分别登录，添加主屏幕入口，检查双端能看到相同 QQ 账号。手机切换 QQ 后再回来，确认连接恢复。在另一设备撤销手机会话并核对登录失效。
- 核对协议端版本、登录 QQ、Universal 握手、心跳、好友和群列表与 QQ 客户端相符。检查关闭接入后禁止发送，重新接入需再次握手。扫码、QQ 登录凭证和登录存续由协议端管理。
- 经授权的测试成员在群里可见。新版服务器托管的 NapCat 与 Icalingua++ 由操作员确认后提交，其他实例在 QQ 内提交。仅对预先同意的测试账号与测试群核验。通过前不能私聊，通知或同步成功后可登记已取得的人工许可。手工许可不能自动取得群发权限。选取一个已授权好友与一个已授权群发送单次通知，核对客户端实际显示、后台记录和消息 ID。再测试退订、重复拦截与任务暂停。
- 在不使用真实客户隐私信息的条件下核验兼容模型的鉴权、上下文、知识库命中和转人工。让网站方按合同返回真实价格、库存、订单状态并发送签名回调。未取得接口及测试账号前，这些仅能完成协议级联调。
- 检查备份能在隔离目录恢复，恢复状态应撤销所有旧会话、关闭 QQ 接入、暂停活动任务。最后核对权限、网络访问控制、应用密钥、数据保留与应急联系方式。

## Linux 扫码与界面回归

- `python -m pytest -q tests/test_server_qq.py tests/test_server_fetch.py tests/test_napcat.py` 使用隔离目录和命令替身检查现有 Compose 配置、原数据卷、备份、资源不足、登录码缺失、服务重启、切换后健康异常和回退。安装了 Compose v2 时额外调用本机 `docker compose config` 解析含独立 HTTPS 网络的配置。测试不接管真实服务。
- `npm run test:scan --prefix web` 检查未启用的 Docker 模式、手动连接、重新检测、两步验证、可信登录码和错误恢复。`npm run test:hosted --prefix web` 使用本地测试端验证桌面和 iPhone 的自动配对，覆盖从 Icalingua++ 登录窗口切换。测试二维码无法登录任何账号。
- `npm run test:promo --prefix web` 检查左侧会员入口、右上角反馈群、手机底栏、复制、收起与外链行为。测试不会提交入群或充值。
- Linux 升级测试还会检查本地镜像复用、分段恢复与摘要失败、配对卷最小挂载、不同 UID、拒绝覆盖非本项目卷及快速重新扫码。新建配对文件和复用同一文件均应能通过只读验证。模拟的 QQ 服务响应仅用于覆盖流程，实际出码必须在联网部署中单独确认。
- Linux 升级包在通用 ZIP 完成后执行 `python scripts/server_package.py` 构建。校验发布包后在专用测试机运行 `--check`、`--apply`。记录前后健康状态与内存余量。管理员亲自核验设备并扫码，确认账号在线。还要在有备份的测试机执行 `--rollback`，验证原站可访问。详情见[服务器说明](server-qq.md#现有财宝一键升级)。

### Linux 服务器扫码验收

1. 在带固定 IP 的原版 Compose 和独立测试卷上验证旧版预检的选项错误及地址冲突。新探针不继承业务数据库、固定地址或管理端口。用同一工具执行检查、安装、重复检查及回退，比较原数据卷、主密钥、HTTPS 和同机其他服务的容器 ID 与重启计数。
2. 检查新实例预检后处于待命状态。未授权、选错实例、携带自填密钥的请求不会写入标记。授权管理员点击扫码后，验证真实客户端启动、首次出码、刷新、关闭后快速重新取码。只记录结果和阶段，禁止保存二维码或授权数据。
3. 由本人手机扫码确认。以 OneBot 身份回执与账号在线状态为准。只断开测试账号的消息连接，确认自动重连和身份不变。无手机确认时，将实扫和真实重连明确标为未验证。

### 服务器好友申请回归

- 运行 `python -m pytest tests/test_napcat_friends.py tests/test_friend_tasks.py tests/test_friend_cooldown.py tests/test_friend_levels.py tests/test_server_qq.py`、`npm test --prefix bridge` 和 `node scripts/napcat-friends-test.mjs`。浏览器用隔离数据库、模拟 OneBot 连接和模拟好友服务，不会联系真实用户。
- 在单独的 Compose 测试项目演练托管升级和回退，核对原密钥、卷、HTTPS 和邻近服务。确认配对卷保持对 QQ 只读、没有新增公网端口。客户端唤醒后验证真实扫码和好友通道。
- 用同意测试的账号核对单个与批量、按号与群成员、已是好友、拒绝、需答题、断线和重复操作。检查要求不产生提交记录。提交有明确受理回执才进入等待核验，断线或回执不明时不得自动重发。申请是否送达要单独在接收端核对。
- 用测试连接模拟群成员等级查询失败，确认 1200 只在查询等级且原账号在线时逐人跳过。管理员、等级缺失或低于阈值的成员无发送记录。连续 3 人查询失败后暂停且保留未处理名单，其他错误、身份不匹配、账号验证、直接按号搜索均不会套用跳过逻辑。演练旧版任务先遇到 170、到期后查询失败，确认恢复保留首次 170 计数且没有重发。
- 区分资料回调超时与普通网络超时、权限提示、非零结果。使用模拟的 4.18.42 服务器来源、空详情回执测试，增加字段、重复字段、非空详情或来源异常都应停止。只读检查不得调用好友申请接口或改变名单。核对 3 分钟过期、刷新、换人操作、重连、名单变动和重复确认。
- 连续 3 人遇到 1200 后，对暂停任务执行「只检查资料」。确认只查询下一人，检查前后发送记录、队列、170 次数、等待时间与暂停状态一致。改动筛选条件、非原账号、普通暂停和累计 3 次 170 等情形都需拒绝。
- 用模拟时钟校验 170 回执前两次各等待 7200 秒、截止前一毫秒仍不发送，累计第三次跨重启保持暂停。检查中间有成功记录时仍计数，普通继续和同一账号排队任务均不会自动越过暂停。确认手动重试只处理未发送对象且不提前解锁。字符串 `"170"`、浮点数、其他回执状态均不触发等待。
- 用旧表验证重复迁移和旧版写入。测试旧任务恢复时的身份、名单、验证语、同意范围、历史尝试和人数校验。用桌面 Chromium 和移动 WebKit 模拟旧任务详情，核对倒计时和手动重试确认，在隔离数据库验证自动取消和刷新后的账号提示。不要对真实账号故意触发拒绝。
- 模拟 24 人提交，第 2 人明确需要答题。检查该条没有发送尝试，待答题 1 人，发送端受理 23 人。账号安全验证、非 170 拒绝、异常回执保持停止行为。测试重启打断发送、重复创建、权限和验证语变化，均不得自动重发。
- 用桌面 Chromium 和手机 WebKit 筛选 115 人，排除群主、管理员、9 级和等级缺失各一人，恰好 10 级仍可选择。模拟列表缺少等级，分别用成员详情和资料中的 QQ 等级补查，检查未知成员仍被排除，新增达标成员未自动选中。跨页全选 111 人后在另一页取消和恢复，确认发送前再次检查群成员角色和 QQ 等级。首人完成后离开页面，重新进入任务列表暂停、继续、取消，确认其余 110 人可按搜索结果跨页选回。
- 用可控时钟测试固定 60 秒、随机 1～60 秒两端及同一账号排队。模拟接口失败应暂停该账号其余活动任务，未核对记录前无自动续发。
- 对大于有符号 32 位上限的 QQ 号、被隐藏的内部标识、返回另一个人的资料、错误的发起方向、旧记录和延迟记录进行回归。模拟只返回目标回执、两次只读复查仍无结果，确认单次写入并停止后续提交。
- 对同一目标分别构造旧记录、时间重叠、分批回调、号码占位和可疑标记。检查旧记录不算本次成功，延迟到达的匹配记录可被识别，含验证数据的零返回码会停止批次且不会回传原始内容。刷新网页后保留明确的核对结果。模拟收件端和真实收件端应分别验收。
- 关闭快捷登录、有其他扫码窗口、客户端在正常取码、已在线或恢复账号不同时，不应触发额外登录。已开启恢复且原账号重建后停在等待取码时，核对原身份自动上线，断线重连不得触发第二次恢复或重复好友申请。


### 1.8.11 入群、群发和建群

- 运行 python -m pytest tests/test_group_batches.py tests/test_outreach.py tests/test_windows_groups.py，覆盖缺失扩展、换号、手工处理、未确认回执、授权撤回和精确收件人。Linux 下另跑 tests/test_server_qq.py 核对安装包和双通道。
- 运行 npm test --prefix bridge 验证 QQ 客户端的查询、重新核对、一次性提交和建群回执。运行 npm run build --prefix web，再运行 node scripts/napcat-friends-test.mjs、npm run test:friend-actions --prefix web、npm run test:windows --prefix web 和 npm run test:hosted --prefix web，覆盖桌面、手机和本机控制通道。
- 隔离测试使用临时数据库、模拟的 QQ 和本机浏览器。生产验收须分别检查申请回执、实际入群、收件人收到消息、建群返回的群号及加入名单。仅在得到相应操作许可后进行真实提交。
