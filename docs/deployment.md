# 部署与运维

[返回首页](../README.md) · [运营手册](guide.md) · [接口合同](integrations.md)

## 微信工作台的部署条件

[微信助手](wechat.md) 由 Windows 登录用户按需启动。Linux 后台仅提供网页、数据和调度，不安装微信，不运行额外微信容器。请确保代理允许 `/api/wechat/link` 进行 WebSocket 升级，使用单个后台进程和可信 HTTPS。微信助手无需公网入站端口。

## 1　选择启动方式

应用由一个 FastAPI 进程提供前端、管理 API、管理事件 WebSocket、OneBot 反向 WebSocket、回调接收与定时调度。默认使用 SQLite。建议部署在受控、长期在线、时钟自动同步的主机上。构建时为 npm、pip 及镜像层预留数 GB 磁盘空间，建议至少 4 GB 可用内存。应用不依赖浏览器持续打开。

|场景|入口|数据位置|
|---|---|---|
|Icalingua++ 个人 QQ|Windows 运行包双击 **启动财宝-Icalingua++.cmd**，或在 Linux 执行 `sh start.sh`。协议进程由财宝直接管理，详见[接入手册](icalingua.md)|与原版使用同一个数据目录，新增 `icalingua/` 子目录|
|Windows 10 / 11 x64 本机，免装 Docker 和 Python|[Windows 运行包](windows.md) · 双击 **启动财宝.cmd**，确认许可后自动安装个人 QQ 组件|默认 `%LOCALAPPDATA%\Caibao`，管理库在 `data`，各 QQ 状态在 `profiles`|
|个人 QQ 运行在服务器上，浏览器直接扫码|[服务器扫码版](server-qq.md) · `sh start.sh qq` 或通用版 `start-qq.cmd`，需本地授权镜像|`console_data` 和各 QQ 的独立命名卷|
|Windows + Docker Desktop，使用 Linux 容器|通用版双击 `start.cmd` 或在终端用 `docker compose up -d --build --wait`|Compose 项目的 `console_data` 命名卷|
|Linux + Docker Engine，启用 BuildKit、Compose v2|`sh start.sh`|同上|
|Windows 原生，Python 3.11+|在项目目录运行 `start.cmd native`|本目录 `data`|
|Linux 原生，Python 3.11+ 且含 venv、pip|`sh start.sh native`|本目录 `data`|

Windows x64 完整包无参数启动时使用内置 Python，自动打开浏览器，启动窗口关闭后服务也会停止。需要服务器容器时可显式执行 `.\start.cmd qq`。

通用版默认脚本发现 Docker 服务可用且具备 Compose 时优先启动容器。Docker 不可用时走原生启动。如果原本用 Docker 且突然看见“创建管理员”，先核对 Docker 是否已启动及当前数据目录，避免创建另一套数据。默认 Compose 项目名为 `caibao`。容器版随 Docker 服务启动时自动重启，手工停止后需自行再次启动。原生版关闭终端即停止，可交由本机服务管理器托管。

通用版原生启动脚本使用项目内的 `.venv`。初次安装和依赖清单变化时会运行 pip。发布包已附 `web/dist`。缺少构建产物或源代码更新时会执行 `npm ci` 与 `npm run build`，请安装 Node.js 22.12+ 和 npm，建议 Node.js 24。部分 Linux 发行版还需安装与当前 Python 配套的 venv 包。不要从其他机器复制虚拟环境。

### 服务器容量说明

[最低与推荐配置表](../README.md#服务器配置)按默认 SQLite、轻量消息量和云端 AI API 估算。配置表中最小的方案使用通用发布包和 `sh start.sh native`，前端已经编译好。该方案不含本机 QQ、镜像构建和本地大模型。需要在同一台主机运行 QQ 时，按账号数量选择下一档或更高配置。

验证 1.6.0 时，在 Debian 13 上将 Linux 原生启动进程绑定到 1 个逻辑 CPU，限制单进程虚拟地址空间为 1 GiB。用空数据库完成初始化、登录、WebSocket 连接、未读查询、群号预检、签名回调、备份、重启和审批。两次启动中，后台进程峰值常驻内存约 148 MiB，程序、依赖和少量测试数据合计约 200 MiB。这里仅测量财宝进程，不含操作系统、浏览器、QQ、NapCat 或构建开销。主机有更大的物理内存，实际服务器的可用内存还取决于系统服务。真实多账号业务需要按消息量和同时在线人数复测。

存储空间应同时覆盖系统、Docker 镜像、每个 QQ 的缓存、数据库和备份。默认保留 14 份自动备份，大量图片和长期消息归档需要更大的容量。上线后观察高峰时段的 `free -h`、`df -h` 和 `docker stats --no-stream`。若内存长期紧张、出现内存不足退出或备份挤占磁盘，应扩容或将 QQ 分到独立主机。

### Docker 常用命令

以下为普通外接版的命令。服务器扫码版需使用[专用启动入口](server-qq.md#一次部署)，避免意外切换模式。在项目根目录执行。首次启动前不必修改配置。构建需要网络访问 Docker Hub、PyPI 和 npm。

```sh
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
docker compose exec console cat /app/data/setup-code
docker compose logs --tail=80 console
```

打开 [本机后台](http://127.0.0.1:3000)，输入一次性码，填写用户名和密码。用户名最长 64 字符，支持中英文、数字、下划线、点、@ 和连字符。密码为 10 至 128 位，至少 5 种不同字符。管理员创建后，`setup-code` 文件自动删除。无密码后门。不要把初始化码贴在工单、群聊或公共终端日志中。

```sh
docker compose stop
docker compose start
docker compose down
```

`stop` 保留容器，`start` 启动原容器，`down` 删除本项目容器和网络并保留命名卷。**不要使用 `down -v` 清理生产环境**，该命令会删除包括主密钥在内的数据卷。部署更新前先备份，保留 `.env`、数据卷、当前版本和独立的主密钥副本，再运行 `docker compose up -d --build --wait`。升级后确认健康检查、账号和任务状态。

### 从旧版本升级到财宝 1.8.19

已有 1.8.4 的 Linux 标准部署可以直接使用[服务器扫码升级工具](server-qq.md#现有财宝一键升级)。该工具使用附加的 Compose 文件，请按同页说明维护和回退。

1.8.0 至 1.8.18 升级到 1.8.19 时自动检查并补建建群操作、成员筛选、好友添加任务和任务明细表，保留原有表和数据。Windows 停机后先备份原数据与密钥，解压到新程序目录，沿用原 Windows 用户和数据目录。使用默认位置的用户不用手动搬迁账号。如果原来使用程序旁的 `data`，请按 [Windows 数据迁移](windows.md) 的说明先迁移再启动。

从 1.8.14 开始，财宝在启动时为 `friend_tasks` 补充 `on_170`（默认 `wait`）和 `hits_170`（默认 0），为 `request_attempts` 补充 `cooldown_until`（毫秒时间戳，默认 0）。重复启动不会清空已有计数和截止时间。旧版已停止任务保持原状，恢复需在[添加任务](guide.md#收到-qq-返回码-170)中单独确认。回退前暂停仍在运行或等待的添加任务，核对已发送记录。1.8.13 及更早的程序不识别等待策略，请勿在等待期间用旧版继续提交。1.8.19 沿用 1.8.14 的表结构。若旧版因资料查询失败而停止，升级后请查看[等级核验恢复说明](guide.md#核对群成员等级时返回-1200)。

升级前停机，备份原数据库和密钥，沿用数据目录、Compose 项目名和卷。确认备份可读，并留出新索引和数据库事务日志所需空间。1.8.0 首次启动自动创建会话阅读进度表 `conversation_reads` 和消息、好友相关索引。历史消息较多时首次启动可能更慢。已有整账号已读进度继续生效。无需手动重置数据库，也不需要重新创建账号或重新发布任务。

手动更新时一并部署 `examples/` 中的工作流 JSON。使用打包版和新版 Dockerfile 时会自动带上这三份文件。升级后检查 `/health`、原账号、日历和会话。需要回退时先停机，再恢复配套的旧版程序、密钥和数据库备份。

从 1.7.0 以前的版本升级，还会自动创建协议绑定表 `icalingua_bindings` 和主动申请尝试表 `request_attempts`。原有 NapCat 账号仍走原连接，历史待办不会自动提交。协议库会在 `DATA_DIR/icalingua/` 单独保存设备和登录资料，该目录不在数据库备份内。恢复到不同主机请重新扫码。避免多进程同时操作同一数据目录。

Linux 原生运行 Icalingua++ 需要 Node.js 22.12+ 和 npm。使用脚本启动会按锁文件安装，手动部署时执行 `npm ci --prefix bridge --ignore-scripts`。Docker 镜像构建时包含协议依赖和 Node.js 运行环境。

1.4.x 至 1.7.x Windows 用户先退出旧版并备份，解压到新的短路径再启动。新版会继续使用原安装和账号目录，已安装的 QQ 组件无需重装。详见[版本切换](windows.md#版本切换与离线整合包)。

1.6.0 首次启动会增加后台用户阅读进度表和消息查询索引。已有消息较多时请等索引建立后再访问服务。首次使用未读功能时，历史收到的消息都会计入未读，可在 **实时消息** 核对后标为已读。旧版有效的好友关键词继续生效，未设置规则的账号保持人工审核。已有的群好友待办会显示在申请中心，不会重新提交。

1.3.0 服务器扫码版可在原项目和卷上升级。切换为 Windows 本机运行前先备份，参见[数据、迁移和撤销](windows.md#数据迁移和撤销)。本机版不自动读取 Docker 数据卷。

已有 1.2.0 的外接账号可原样升级。切换到服务器登录时，请先完成[账号迁移](server-qq.md#从旧版外接账号迁移)。仅在确认迁移后，原设备的通信令牌才失效。1.0.0 和 1.1.0 启动升级时会自动补建两张配对表。

本次更新保留原有业务数据。**升级前先确认协议端报告 NapCat.Onebot v11**。其他适配器和缺失版本信息的连接将被拒绝，建议提前暂停相关任务。新安装使用 `caibao` 作为 Compose 项目名，默认 SQLite 文件为 `caibao.db`，主密钥环境变量为 `CAIBAO_KEY`。升级时请按原数据位置核验。

- **数据库和密钥**　同一目录只有旧版数据库时会原地沿用，不会改名或另建空库。新旧文件同时存在时，先完整备份，再用 `DATABASE_URL` 明确指定。不要单独改名正在使用的 SQLite 文件，数据库可能还有 WAL 日志。使用环境变量保管主密钥时，把原值迁入 `CAIBAO_KEY`，旧变量在升级时仍可读取。两者不一致会终止启动。
- **旧版 Docker**　升级前在原目录运行 `docker compose ls -a`，记录原项目名，将 `COMPOSE_PROJECT_NAME=原项目名` 写入新版 `.env`，把右侧替换为原值。仅存在旧默认数据卷且未选择项目时，`sh start.sh` 和 `start.cmd` 会自动沿用原项目。手动执行 `docker compose` 不经过启动脚本，务必先设置项目名。不要用 `down -v`。
- **旧版 PostgreSQL**　保留原项目名及数据卷。将原连接的用户名、数据库名和密码分别填入 `CAIBAO_PG_USER`、`CAIBAO_PG_DB` 和 `CAIBAO_PG_PASSWORD`。沿用原值，不能用新默认值覆盖旧数据库的角色。
- **登录和备份**　新会话使用 `caibao_session`。有效的旧会话可继续使用到过期或退出。新备份使用 `caibao-` 前缀，保留原备份文件名供校验和恢复。

- **Docker**　备份数据并保留 `.env`，在使用同一项目名和卷的环境中执行上面的更新命令。若曾显式指定 `-p`，升级时使用原值。
- **原生部署**　先停止服务并备份，解压新版到单独目录。沿用原 `DATA_DIR`，或者在停机状态将原 `data` 完整复制到新版目录，包含 `master.key`。外部数据库和主密钥的环境变量也要沿用。确认同一数据库只有一个运行实例，再启动新版。
- **浏览器**　刷新网页即可查看新界面。若主屏幕图标或名称仍为旧版，先确认有登录凭据，再从同一 HTTPS 地址重新添加快捷方式。浏览器和主屏幕 App 可能需要分别登录。

## 2　配置项

Docker 需要自定义端口或安全策略时，将 `.env.example` 复制成 `.env` 并修改。原生启动读取系统环境变量，不自动读取 `.env`。改动后重启应用或重新创建容器。

|变量|默认值|用途|
|---|---|---|
|`PORT`|`3000`|浏览器与 OneBot 共用的主机端口|
|`BIND_HOST`|`127.0.0.1`|默认只对本机开放。容器内部监听 3000，宿主机只发布本机端口|
|`SECURE_COOKIE`|`0`|外部 HTTPS 代理场景设为 `1`，强制登录 Cookie 仅走 HTTPS。在本机纯 HTTP 上不要强制|
|`PUBLIC_ORIGIN`|空|反向代理转写 Host 时，显式填写唯一允许的原始来源，如 `https://ops.example.org`，不带尾斜杠或路径|
|`TRUSTED_OUTBOUND_HOSTS`|空|逗号分隔的精确主机名，允许管理员指定的内网 HTTP 或 HTTPS 服务。不要填 URL、通配符或不受控域名|
|`CAIBAO_KEY`|自动创建|Fernet 主密钥，URL 安全的 Base64 编码 32 字节。默认自动生成 `master.key`。已有数据后不得直接更换|
|`DATA_DIR`|原生 `data`，容器 `/app/data`|SQLite、备份、主密钥、初始化码。Compose 中需与卷挂载一致|
|`DATABASE_URL`|本地 SQLite|原生进程的 SQLAlchemy URL。Compose 可用下文独立 PostgreSQL 配置|

脚本不会把管理密码或业务密钥写入源码。默认 Linux 数据目录权限为 0700，密钥文件为 0600。Windows 请使用 NTFS 权限限制项目和数据目录的访问。启用磁盘加密和受控的异地备份。不要用静态服务器公开项目根目录。容器以 UID/GID 10001 运行，根文件系统只读，只有数据卷和临时目录可写。使用自定义绑定目录时需要为此 UID 提供写权限。

## 3　网络、代理和协议端

### 个人 QQ 登录

**Windows 本机版**　按[Windows 说明](windows.md)确认安装本机 QQ 组件，之后在后台扫码登录。无需填写以下外接配置。

**服务器扫码版**　使用 `compose.qq.yaml` 部署，财宝自动连接专属容器并管理独立密钥。该模式下外接地址和密钥不生效。详见[服务器扫码版](server-qq.md)。

**外接版**　以下变量仅适用于已有独立协议端的部署。

先确认自有 NapCat 实例和电脑 QQ 可以正常运行。首次可在[管理页配对](guide.md#个人-qq-扫码登录)，或由部署人员预配管理授权。每个并发登录的 QQ 需要独立的 NapCat 实例和端口。财宝不含 QQ 客户端及 NapCat。相关版本的许可限制和接口依据见[调研记录](research.md)。

|配置项|填写内容|
|---|---|
|`NAPCAT_WEBUI_URLS`|财宝服务器访问 NapCat 管理端的地址，多个实例以英文逗号隔开。仅允许 `http(s)://主机:端口`，不要带 `/webui`、参数和密钥。|
|`NAPCAT_WEBUI_TOKEN`|可选。第一台实例的 WebUI 管理密钥，设置后点击扫码即可请求登录。建议使用安全的进程环境注入，切勿提交到仓库。留空时由管理员在页面首次配对。两步验证仍然有效。|
|`NAPCAT_REVERSE_URL`|NapCat 访问财宝的根地址。默认 `ws://127.0.0.1:3000`，更改主机 `PORT` 会随之调整。财宝自动追加 `/onebot/账号内部编号`。|

- **同一台 Windows 电脑，原生运行**　默认访问 `http://127.0.0.1:6099`。如果 NapCat 启动日志显示另一个端口，在启动财宝前设置 `NAPCAT_WEBUI_URLS`。PowerShell 可执行 `$env:NAPCAT_WEBUI_URLS='http://127.0.0.1:6099,http://127.0.0.1:6100'` 后运行 `.\start.cmd native`。
- **财宝使用 Docker，NapCat 在宿主机**　Compose 默认从容器访问 `http://host.docker.internal:6099`。Linux 的 host-gateway 需要管理服务允许来自受信网桥的访问。仅监听宿主机回环时，优先使用同机原生部署或私有网络，切勿将管理端口开放至公网。
- **两个容器**　使用共同的受信任私有网络和实际服务名。若服务名为 `napcat` 和 `console`，设 `NAPCAT_WEBUI_URLS=http://napcat:6099`、`NAPCAT_REVERSE_URL=ws://console:3000`。若管理链接名称与容器地址不同，仅粘贴自己的 WebUI 密钥。
- **跨机器**　先建立可信专网和 TLS，分别填写 HTTPS 管理地址与 WSS 反向地址。不能从浏览器指定新的请求目标。反向地址也不会从访问者的 Host 请求头推断。

### 网络与代理

- 浏览器通过 `/` 使用管理台，`/health` 检查数据库及调度器。`/api/live` 用于管理实时推送，`/onebot/{账号内部 ID}` 供 QQ 协议端反向连接。路径由账号页自动生成。
- 协议端与后台在同一主机时可用 `ws://127.0.0.1:3000/onebot/1`，最后的数字应换为账号页实际 ID。另一容器的 `127.0.0.1` 指向它自己。同一受信任 Docker 网络可用 `ws://console:3000/onebot/1`。网络互通后再配置 OneBot 11、Universal、数组消息、独立 Access Token 和自动重连。
- 跨主机只走可信网络或 HTTPS/WSS。外部设备需要能直接连接，不可使用需要浏览器登录的个人预览地址作为机器人或网站回调入口。不要开放 QQ 客户端的 WebUI、原始数据库或控制令牌给公网。
- 管理后台建议只对 VPN 或受控源 IP 开放。对外确需开放的回调仅代理 `/api/hooks/` 并保留签名头。代理须传递原始 Host、Origin、Authorization、X-Self-ID 和 X-Client-Role。应用仅支持部署在站点根路径。
- 同一实例只运行 **1 个 worker**。反向连接表、事件队列与调度器都由一个进程拥有。部署 PostgreSQL 后同样遵守。

已在 Nginx 中设置有效 TLS 证书时，可把下列片段放入该域名的 `server` 块，再设置 `SECURE_COOKIE=1`。将源 IP 访问控制和证书配置放在自己的网关。管理台与回调同站部署时，根据来源对回调单独放行。

```nginx
location / {
    proxy_pass http://127.0.0.1:3000;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 120s;
    client_max_body_size 12m;
}
```

## 4　SQLite 备份、校验和恢复

系统每天北京时间 03:10 在线备份一次。管理员也可在 **系统设置 → 数据库备份 → 立即备份** 操作。应用执行 SQLite 备份 API、完整性检查和原子改名。`data/backups` 按文件名中的时间合并保留新旧版本最新 14 个标准备份，手动备份也参与轮换。停机错过备份时间后请手动备份。卷内备份不能抵御整盘丢失。

**务必分开保管数据库副本和主密钥**。数据库内除凭据密文外，还包含客户资料、消息、会话令牌摘要、授权记录等敏感信息。使用 `CAIBAO_KEY` 时需备份部署者提供的同一密钥。QQ 客户端的登录会话需由协议端自行保护和备份。

导出时先建立权限受限的本地目录，将下面的文件名替换成页面列出的实际备份名称。默认密钥可通过 `docker compose cp console:/app/data/master.key` 复制到另一个安全位置，不要在终端直接输出主密钥。

```sh
docker compose cp console:/app/data/backups/caibao-YYYYMMDD-HHMMSS-ffffff.db ./secure-backups/
docker compose exec console python -m app.maintenance verify /app/data/backups/caibao-YYYYMMDD-HHMMSS-ffffff.db
```

恢复前先断开外部写入并停止应用，只使用自己可信的备份。原文件若存放在卷外，可在停止前用 `docker compose cp` 放入 `/app/data/backups/`。新主机需先恢复原主密钥和正确的卷权限。恢复指令会替换当前库，使用 `--stopped` 声明已确认停机。会校验完整性、外键、账号密文、申请凭据和有效管理员。若已有库，会在 `backups` 保留一份 `before-restore-*.db`，不参与 14 份轮换。

```sh
docker compose stop console
docker compose run --rm --no-deps console python -m app.maintenance restore /app/data/backups/caibao-YYYYMMDD-HHMMSS-ffffff.db --stopped
docker compose up -d --wait
```

原生版停止运行中的应用后，用下列命令。Windows 将 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`。

```sh
.venv/bin/python -m app.maintenance verify data/backups/caibao-YYYYMMDD-HHMMSS-ffffff.db
.venv/bin/python -m app.maintenance restore data/backups/caibao-YYYYMMDD-HHMMSS-ffffff.db --stopped
```

恢复会清空旧管理会话、关闭账号接入、暂停活跃任务。先核对丢失时间段内的退订、黑名单、联系人、工单、订单和发送回执，恢复后重新同步名单，按需逐项启用。旧数据库不能推断备份之后发生的状态变化。

## 5　账号与应急处理

登录后可在系统设置修改本人的密码。用户修改密码、停用账号、改变角色后，原会话会被撤销。同一来源 5 分钟内连续失败 8 次后会临时限流。忘记密码时，由具备服务器权限的负责人使用本地终端重设启用中的管理员账号。把 `admin` 换为实际用户名，按提示输入两次密码。密码不会出现在命令参数里。此操作会写入审计日志。

```sh
docker compose exec console python -m app.maintenance reset-admin admin
```

原生版使用 `.venv/bin/python -m app.maintenance reset-admin admin`。密钥泄露时，应停止账号连接并在相应协议端、模型服务商和网站同时更换凭据。不能用一把新主密钥直接解开历史数据。

## 6　可选 PostgreSQL

使用附带的 `compose.postgres.yaml` 覆盖文件可创建独立 PostgreSQL 17 实例并安装 psycopg 3。默认项目名 `caibao_pg`，数据库只在内部网络可见。此方式创建空库，**不会导入原 SQLite 历史**。已有数据的切换须另外迁移、对账和调整序列。初次运行使用独立安装目录，在 `.env` 增加 `CAIBAO_PG_PASSWORD`，值使用本机密码管理器生成的 64 位随机十六进制字符串。保密保存，不要在初始化后仅修改环境变量来轮换数据库密码。

```sh
docker compose -f compose.yaml -f compose.postgres.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.postgres.yaml exec console cat /app/data/setup-code
```

此后所有部署和维护命令都保留相同的两个 `-f` 参数。原生版可在虚拟环境额外安装 `requirements-postgres.txt` 后指向自己的 `postgresql+psycopg://用户:经过URL编码的密码@主机:5432/数据库名`。仍需保留应用数据目录中的密钥。使用云托管数据库时开启 TLS，并限制网络和最小权限。

PostgreSQL 由数据库管理员启用原生备份和恢复策略，SQLite 页面上的备份功能在该模式停用。可按以下方式导出自定义格式备份，命令在容器内生成文件，可避免旧版 PowerShell 重定向破坏二进制数据。

```sh
docker compose -f compose.yaml -f compose.postgres.yaml exec postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc -f /tmp/caibao-pg.dump "$POSTGRES_DB"'
docker compose -f compose.yaml -f compose.postgres.yaml cp postgres:/tmp/caibao-pg.dump ./secure-backups/
```

请定期做恢复演练。使用 `pg_restore` 时，在隔离的新库中验证，撤销历史会话并暂停外发，核对退订后再切换线上连接。

## 7　常见部署故障

|现象|检查与处理|
|---|---|
|端口冲突|修改 `PORT` 并重新启动，更新协议端的反向 WS 地址|
|首次看不到初始化码|查 `/api/session` 的 `setup`，已存在用户时请直接登录或重置管理员密码|
|管理写操作提示来源校验失败|检查浏览器地址、代理 Host 和 `PUBLIC_ORIGIN`。管理端同源写操作携带 `X-Caibao: 1`，网站回调使用独立签名|
|进入后台后反复回到登录|检查 Cookie 限制、是否在 HTTP 上强制 Secure、系统时钟和登录有效期|
|实时连接反复重连|检查 WebSocket Upgrade、网关超时、HTTPS 对应的 WSS、账号启停状态|
|密钥不匹配或服务启动失败|恢复原 `master.key` 或相同 `CAIBAO_KEY`。检查目录权限和磁盘空间，不要删除数据库|
|构建时下载失败|检查官方镜像、npm、PyPI 的访问和代理 CA。Dockerfile 支持 BuildKit 的 `build_ca` 临时 secret，企业环境可传受信 CA 文件，无需禁用证书校验|
|原生页面报缺少构建文件|在 web 目录执行 `npm ci` 和 `npm run build`，再重启原生服务|
