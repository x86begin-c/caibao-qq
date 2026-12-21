<p align="center">
  <img src="web/public/mark.svg" width="56" height="56" alt="财宝">
</p>

<h1 align="center">财宝 QQ 机器人</h1>

<p align="center">
  <strong>个人 QQ 双协议扫码 · 微信工作台 · 账号分类 · 跨账号导入群聊 · 定时群发 · AI 客服</strong>
</p>

[![AI 会员开通与充值 · www.aizc.club · 查看套餐](docs/images/aizc-membership.png)](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=caibao)

> **[www.aizc.club](https://www.aizc.club/)** · **[AI 会员充值入口](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=caibao)**<br>
> [ChatGPT Plus 充值](https://www.aizc.club/products/chatgpt-plus-cdk?utm_source=github&utm_medium=readme&utm_campaign=caibao) · [Claude Pro 订阅](https://www.aizc.club/products/claude-pro?utm_source=github&utm_medium=readme&utm_campaign=caibao) · [Gemini 充值](https://www.aizc.club/categories/gemini-direct?utm_source=github&utm_medium=readme&utm_campaign=caibao) · [Codex 点数](https://www.aizc.club/categories/codex-direct?utm_source=github&utm_medium=readme&utm_campaign=caibao)<br>
> 财宝开源免费。会员服务由维护方提供，按需选购。模型 API 单独计费。

<p align="center">
  <a href="https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-x64.zip"><strong>Windows x64 下载</strong></a> · <a href="https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19.zip"><strong>通用 / 服务器版下载</strong></a> · <a href="#windows-使用方法">Windows 使用方法</a> · <a href="#linux-使用方法">Linux 使用方法</a> · <a href="#服务器配置">最低与推荐配置</a> · <a href="#功能清单">功能清单</a> · <a href="docs/guide.md">操作手册</a> · <a href="docs/images/caibao-share.png">功能海报</a>
</p>

**1.8.19　接入 Windows 微信助手，支持账号分类和跨账号导入群聊**　[已有财宝一键升级](docs/server-qq.md#现有财宝一键升级) · [升级与回滚脚本](scripts/server_qq.py) · [QQ 反馈群](https://qm.qq.com/q/ZAW9BD8Ewi)

**[微信工作台](docs/wechat.md)**　在财宝创建微信工作区，双击 Windows 完整包中的「启动微信助手.cmd」，用一次性配对信息连接。微信登录在电脑端完成。基于 pywechat 的 pyweixin 模块，支持按需同步好友与群、跟进、会话预览、好友申请、纯文字消息与定时队列。实际操作需电脑核对，受微信版本和桌面控件支持情况影响。建群选人、入群邀请和扫码由本人在微信完成。无需上传登录文件。

**[账号分类与跨账号导入群聊](docs/guide.md#账号分类和跨账号导入群聊)**　选择一个来源和多个目标，筛选并预览可导入项。QQ 按群号逐个目标查重，在申请中心登记待提交记录。微信按可见群名生成手工清单。两端可共用纯文字模板、通用知识库和财宝会话偏好功能，账号授权独立管理。

**群友等级查询返回 1200**　托管 NapCat 核对单个群成员等级失败时，先核对原 QQ 身份和在线状态。验证通过后只跳过该成员，不会放宽等级要求。连续 3 人遇到相同查询失败会暂停剩余名单，可点「只检查资料」核对下一人。检查不会启动任务，确认后点「继续任务」才会恢复。旧版提示资料查询异常时，点「只检查资料」不会发送申请。检查通过后再确认「恢复等级核验」，原 170 计数仍然保留。[处理说明](docs/guide.md#核对群成员等级时返回-1200)

**QQ 返回 170 时怎么办**　在托管 NapCat 的批量确认窗口选择「等待 2 小时」或「自动取消」。默认前两次各等待 2 小时，由原 QQ 从下一人继续。同一任务累计第 3 次暂停，必须手动重试剩余名单。已拒绝的申请不会重发。[查看倒计时与恢复步骤](docs/guide.md#收到-qq-返回码-170)

**群内添加好友**　在群成员中选择「批量选择」，可排除群主和管理员、设置最低 QQ 等级，名单未返回等级时可点「补查等级」，再跨页全选所有符合条件的可申请成员。核对名单后选择立即、固定间隔或随机间隔，确认后可在「申请中心 → 添加好友 → 添加任务」查看和暂停。好友答题只跳过该联系人，可在「待答题」中处理。[操作说明](docs/guide.md#添加任务与待答题)

在 **申请中心 → 添加好友 → 按 QQ 号搜索** 输入完整号码，无需同群。也可以从群内选择成员。想批量添加好友可选择 **Icalingua++ 登录**。通过本版 Linux 升级工具托管的 **NapCat** 也支持在网页发起单条或批量申请。点 **继续提交** 或勾选已有的待提交记录，核对账号和验证消息后确认。查看[操作步骤](docs/guide.md#按-qq-号添加好友)。

服务器上的个人 QQ 由独立容器运行。首次预检后轻量待命。管理员点击「扫码登录个人 QQ」后自动启动客户端并配对，只需在手机 QQ 确认。升级前检查内存、数据卷和真实登录码，失败时保留原服务。适用于 Linux x86_64 的财宝 1.8.4 至 1.8.19 标准 Compose 部署。QQ 运行环境需另行从指定社区镜像下载，使用前请核对来源和许可。

**好友群发与发起群聊**　在「好友管理」勾选好友。点「批量发消息」核对收件人，管理员可为已同意的好友登记群发授权。点「发起群聊」核对至少两位好友和群名，另行确认本次邀请。[操作步骤](docs/guide.md#从好友页群发和发起群聊)

**个人 QQ 批量申请入群**　新版 Linux 和 Windows 托管账号可直接检查群名和入群问题，在财宝里确认一次。后台逐群提交，手机离开页面后仍会继续。需答题或明确失败的群可从「待手工处理」逐条核对。仅在收到本人入群通知或群名单核验后显示已入群。[查看操作步骤与限制](docs/guide.md#批量申请加群)

**Windows 1.8.3 至 1.8.18 升级**　[下载增量包](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-update.zip) · [SHA-256](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-update.zip.sha256) · [覆盖升级说明](docs/windows.md#增量升级)。保留已下载的 QQ、账号和待提交名单。

**Windows 组件断点续传**　网页显示速度、已下载大小和续传起点。关闭弹窗后继续下载，退出财宝后保留进度。已有自用离线整合包时直接核验随包组件。[下载中断与离线启动](docs/windows.md#下载中断与离线启动)

**Windows 账号密码登录**　Icalingua++ 支持在本机窗口输入 QQ 密码。遇到 `ICA-NO-IMAGE` 可沿用当前号码切换。保留手机扫码与 NapCat 自动配对。密码登录也可能需要本人验证。[Windows 说明](docs/windows.md) · [登录故障排查](docs/icalingua.md#取码失败)

**[新版工作台](docs/workbench.md) · [会话收件箱](docs/images/inbox.png) · [排期日历](docs/images/calendar.png) · [工作流画布](docs/images/flow.png) · [数据对比](docs/images/report.png) · [手机界面](docs/images/mobile.png)**

![财宝运营概览 · 海湾蓝](docs/images/overview.png)

- **会话与通讯录**　私聊、群聊分栏，按会话同步未读进度。跨页选中好友或群组，批量调整分组和标签。
- **计划与工作流**　按周查看排期，预览下五次执行时间。从模板打开流程，支持自动排列、撤销、重做与结构检查。
- **数据与客服**　区间对比、逐日明细、失败原因与任务定位、CSV 导出。客服支持本地预检与独立的多轮试答。

[Icalingua++ 接入](docs/icalingua.md) · [申请中心](docs/images/requests.png) · [群友多选](docs/images/request-members.png) · [自动规则](docs/images/rules.png) · [账号概况](docs/workbench.md) · [深色界面](docs/images/overview-dark.png)

- 好友自动通过支持关键词、完整验证语和全部通过，可设排除词与每日上限。收到的好友申请、入群申请每批可审核 **50 条**。
- **Icalingua++**　个人 QQ 号首次填写一次，手机扫码，无需密码、令牌或另装 NapCat。群成员可按筛选结果跨页全选，批量导入群号或按号查找每次最多 **100 项**。支持验证语替换和预检去重。确认后逐条提交，收到通知或同步名单后核验。上游对加群接口有风控提示，扫码和申请结果以 QQ 实际反馈为准。
- **NapCat**　扫码配对、消息收发、审批和任务。新版 Linux 托管 QQ 可以核对好友验证要求并由服务器提交。Linux 升级工具与 Windows 内置启动器管理的 QQ 可申请入群、发起群聊。普通外接 OneBot 可登记并同步核验好友关系。详见[托管说明](docs/server-qq.md#直接提交好友申请)。
- **左侧官方 AI 代充**　[www.aizc.club](https://www.aizc.club/) · [手机入口](docs/images/phone-promo.png)
- **右上角反馈群**　[财宝QQ机器人反馈](https://qm.qq.com/q/ZAW9BD8Ewi) · [加入与复制邀请链接](docs/images/phone-feedback.png)

**旧版升级**　先备份。已有 Docker 部署请保留原项目名和数据卷，参见[升级说明](docs/deployment.md#从旧版本升级到财宝-185)。

## 服务器配置

**一台 Linux 服务器运行财宝和 1 个 QQ 账号，轻量使用从 2 核、4 GB 内存、30 GB SSD 起步，长期在线推荐 4 核、8 GB 内存、50 GB SSD。** 只在 Windows 电脑上运行财宝，无需另购服务器。

|部署方式|最低配置建议|推荐配置|
|---|---|---|
|Linux 原生后台，QQ 运行在其他设备|1 核 · 1 GB · 10 GB SSD|2 核 · 2 GB · 20 GB SSD|
|财宝和 1 个 QQ 账号同机运行|2 核 · 4 GB · 30 GB SSD|4 核 · 8 GB · 50 GB SSD|
|财宝和 2 至 3 个 QQ 账号同机运行|4 核 · 8 GB · 50 GB SSD|8 核 · 16 GB · 80 GB SSD|

- 表中依次为 vCPU、内存和系统盘总容量。按 SQLite、低并发和远程模型 API 估算，无需独立显卡。最低配置用于轻量试运行，尚未用真实 QQ 做多账号压力测试。
- Docker 首次构建前端时，建议留出 **4 GB 可用内存** 和数 GB 磁盘。小内存机器只跑后台时，优先用下方带预构建前端的原生版。
- 同机部署时，每个 QQ 账号都有独立进程和缓存。图片、聊天记录和每日备份会持续占用磁盘，长期运行可用 `docker stats --no-stream` 和 `df -h` 检查余量。[查看后台实测与估算依据](docs/deployment.md#服务器容量说明)

## Windows 使用方法

适用 **Windows 10 / 11 x64**，本机预留至少 3 GB 可用空间。运行包内置 Python、Node.js、Icalingua++ 协议库和管理界面，无需另装 Docker、Node.js 或 Python。

1. 下载 [Windows x64 运行包](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-x64.zip)，[核对 SHA-256](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-x64.zip.sha256) 后完整解压到可写目录，例如 `D:\Caibao`。GitHub 自动生成的 Source code 压缩包不带运行环境。
2. 双击 **启动财宝.cmd**。首次使用核对组件来源和许可，确认后选择 **是**。财宝优先复用已安装的 QQ 与 NapCat，其次核验随包组件。公开版首次缺少组件时按需下载，支持中断后续传。
3. 浏览器会自动打开后台。首次用启动窗口的一次性初始化码创建管理员，已有用户直接登录。
4. 首次准备完成且暂无账号时，登录后台后自动打开扫码页。也可点 **扫码登录个人 QQ**，用手机 QQ 扫码确认。财宝自动配对，网页无需填写管理链接、令牌或连接地址。请核对登录的 QQ 号和在线状态。
5. 关掉浏览器后仍可在线。保持电脑和启动窗口运行，按 `Ctrl + C` 停止。升级前先停机备份，默认数据目录为 `%LOCALAPPDATA%\Caibao`。

**Icalingua++ 本机登录**　双击 **启动财宝-Icalingua++.cmd**，进入 **QQ 账号管理 → Icalingua++ 登录**。选择 **手机扫码** 或 **账号密码**。密码方式填写本人 QQ 号后点 **打开本机密码窗口**，在 Windows 窗口核对号码并登录。请勿在网页、聊天或反馈群中提供 QQ 密码。[图文说明](docs/icalingua.md#windows-本机密码登录)

若遇到 `ICA-NO-IMAGE`，点 **用账号密码登录** 即可保留 Icalingua++。也可点 **用 NapCat 扫码**，在本机确认组件来源后自动配对。Windows 托管的个人 QQ 和 Icalingua++ 都可从申请中心提交入群申请。

[Windows 安装、切换版本和离线打包](docs/windows.md) · [复制给本机 Codex 的启动指令](docs/windows.md#用-codex-启动财宝-185) · [iPhone 访问后台](docs/devices.md)

## Linux 使用方法

**已有 1.8.4 至 1.8.19 的 Linux 服务器**　保留原 HTTPS、数据库和账号设置，见[服务器扫码升级说明](docs/server-qq.md#现有财宝一键升级)。

推荐 64 位 Linux 主机。Docker Engine 和 Compose v2 可直接构建 Icalingua++ 运行环境，使用托管 NapCat 时另需准备对应的 QQ 镜像。

### 1. 下载并校验

登录服务器，在空目录执行以下命令。需安装 `curl`、`unzip` 和 `sha256sum`。

```sh
base=https://api.github.com/repositories/1501891307/contents/v1.8.19
file=caibao-1.8.19.zip
curl -fL -H 'Accept: application/vnd.github.raw+json' "$base/$file?ref=downloads" -o "$file" &&
curl -fL -H 'Accept: application/vnd.github.raw+json' "$base/$file.sha256?ref=downloads" -o "$file.sha256" &&
sha256sum -c "$file.sha256" &&
unzip -q "$file" &&
cd caibao-1.8.19
```

### 2. 选择一种启动方式

**Icalingua++ 服务器扫码**　无需额外的 QQ 镜像，首次构建会下载前后端依赖。运行成功后进入第 3 步。

```sh
docker compose version
sh start.sh
```

**NapCat 服务器扫码**　先用 `docker image ls` 确认已有[获许可、兼容的 NapCat-Docker 本地镜像](docs/server-qq.md#部署人员首次准备)。如果标签与默认值不同，在项目根目录的 `.env` 中加入 `NAPCAT_IMAGE=本机镜像名:实际标签`，替换成已核验的实际值。脚本不会自动拉取 QQ 镜像。

```sh
docker compose version
sh start.sh qq
```

上面启动 1 个账号位置。需要 2 个或 3 个位置时，把最后一行换成 `sh start.sh qq 2` 或 `sh start.sh qq 3`。升级和重启时沿用相同命令与账号数。

**原生运行**　准备 Python 3.11+、venv、pip、Node.js 22.12+ 和 npm，执行 `sh start.sh native`。启动脚本按锁文件安装协议依赖。也可连接已有的外部 NapCat。

### 3. 登录后台

服务默认只监听服务器本机的 `127.0.0.1:3000`。在自己的电脑上另开终端，将下方 `user@your-server` 换成实际 SSH 用户和主机，保持隧道窗口运行。

```sh
ssh -N -L 127.0.0.1:13000:127.0.0.1:3000 user@your-server
```

打开 [http://127.0.0.1:13000](http://127.0.0.1:13000/)，用服务器首次启动时打印的初始化码创建管理员。进入 **QQ 账号管理**，选择 **Icalingua++ 登录** 或 NapCat 的 **扫码登录个人 QQ**。核对设备后用手机 QQ 扫码确认。服务器保持运行后，可关闭本地电脑。

以后仍用同一条启动命令和数据目录，避免误建空库。长期使用 iPhone 可配置[私有 HTTPS 访问](docs/devices.md)。建议仅允许管理人员访问后台，避免把 3000 和 6099 端口直接暴露到公网。详见[服务器扫码](docs/server-qq.md)和[备份升级](docs/deployment.md)。

> 公开包不包含 QQ 和 NapCat 程序。Windows 可在确认后自动安装，Linux 的 NapCat 托管模式需自备兼容镜像。NapCat 许可限制商业使用，涉及商业推广或收费服务须另获授权。见[组件来源与授权范围](docs/qq-components.md)。

## 功能清单

### 01　个人 QQ 登录与多账号管理

- **Icalingua++ 登录**　按账号隔离登录目录和通信进程，Windows 与 Linux 均可运行。首次登记 QQ 号后扫码，重启尝试恢复。取码前的网络故障最多自动切换一次登录地址。支持组件、目录与网络检查，检查结果可脱敏复制。
- **Windows 本机密码窗口**　Icalingua++ 可在运行财宝的 Windows 电脑上通过本人账号密码登录。支持部分 QQ NT 设备扫码确认。密码不经过管理网页，密码登录失败不会自动重试。Linux 和远程管理端保留扫码方式。
- **Windows 本机 NapCat 扫码**　自动准备个人 QQ 客户端组件，支持复用已有安装，独立管理 1 至 3 个账号的进程、端口、密钥和登录目录。关闭浏览器后保持连接，关闭电脑则离线。
- **组件管理**　固定版本下载、SHA-256 校验、本机安装、切换与回退。离线打包仅收录已核对的程序，排除账号会话、数据库、插件和个人配置。
- **NapCat 服务器扫码登录**　手机 QQ 扫码并确认，首次自动接入。登录窗口无需填写 QQ 号、令牌或连接地址。支持刷新二维码、识别已登录账号和设备验证。
- **服务器在线与恢复**　关闭浏览器后 QQ 可继续在线。支持独立保存登录状态、重启后尝试恢复、原设备账号迁移。设备验证由 QQ 决定。
- NapCat 自动生成独立通信令牌、配置反向连接、回读设置并核验在线状态。仅支持个人 QQ，无官方机器人登录入口。
- 多账号接入与切换，头像、昵称、QQ 号、账号别名、协议端版本、在线状态与最近检查时间。
- 每个账号独立设置好友规则、群规则、消息去重、任务和 AI 参数。
- 启用或停止接入、重新连接、异常提醒、接口返回码和响应耗时。支持选择多个 NapCat 实例。
- 按昵称、QQ 号和协议筛选账号。查看今日发送情况、待核实消息、运行计划和 AI 状态。

### 02　好友管理

- 好友列表同步，按 QQ 号、昵称、标签和来源搜索，分组、备注和互动历史。
- 好友和群组支持跨页选择，每批可整理 200 条记录的分组和标签，保留联系授权、退订和拒绝联系状态。
- 好友申请人工审核、验证信息关键词匹配、符合条件的申请自动通过。
- 自定义欢迎语、新好友首条私聊回复、联系授权、拒绝联系与退订记录。

### 03　群组管理

- 已加入群列表、群头像、群名、群号、成员数、分组、标签与群号收藏。
- 有权限的群成员查询，按 QQ 号、昵称、群名片和好友关系筛选。
- 群友勾选、验证语预览、申请与进度跟踪。托管服务器 QQ 和 Icalingua++ 均可在确认后逐项提交。好友关系由新增好友通知或同步名单核验。
- 入群申请人工审核、管理员关键词审批、入群欢迎语、邀请记录与群自动化权限。

### 04　申请中心

- **好友自动审批**　人工审核、包含关键词、完整匹配、全部通过四档规则。支持排除词、单账号每日上限、验证语试算和当日通过计数。
- **批量审核**　按账号、申请来源、状态和验证内容筛选，跨页选择，逐条显示 QQ 回执。支持中途停止。邀请本人入群需单独确认，回执不明的审批转人工核实。
- **批量加好友**　直接粘贴 QQ 号，或从有权查看的群名单中选择本页或全部筛选结果，跨页保留选择。预检本人、已有好友、失效成员、拒绝联系、退订和重复记录。验证消息支持 `{昵称}`、`{QQ号}`、`{群号}`。
- **批量申请加群**　粘贴群号或导入 UTF-8 单列 CSV、TXT。也可从旧名单勾选待提交项。Windows 托管 QQ 支持查看群名、逐群回答问题、跳过已加入、禁止加入和满员的群。
- **后台队列**　一次确认选中的群号，切换应用或关闭网页均不打断提交。支持查看进度、停止后续和按账号排队。电脑或服务器与 QQ 需保持在线。
- **群规则**　每批可为 20 个群设置入群审批关键词或群好友口令。已授权群内的成员发送完整口令后，财宝自动登记待添加记录。
- **提交与核验**　拒绝、断线或回执不明时停止，不自动重发。只有新增好友通知、本人入群通知或同步名单才能确认关系，私聊和群发许可单独登记。
- [群友申请确认](docs/images/ica-friends.png) · [手机核对群号和入群问题](docs/images/group-review.png) · [逐群查看结果](docs/images/group-result.png) · [接入手册与接口依据](docs/icalingua.md)

[申请中心操作手册](docs/guide.md#申请中心) · [群友多选](docs/images/request-members.png) · [验证语预览](docs/images/request-verification.png) · [群号预检](docs/images/request-groups.png) · [协议接口核实](docs/research.md#好友与群申请)

### 05　实时消息

- 好友私聊、群聊、群内定向 @，消息实时更新、暂停刷新与历史记录。
- 会话列表与对话窗口联动，支持向前加载记录、会话内插入模板和图片、临时草稿、发送前确认。
- 仅看未读，按会话或全部标为已读。每个后台用户和 QQ 账号分别保存阅读进度，手机与电脑同步。
- 按号码、关键词、来源、会话和状态筛选，发送回执、消息编号和失败详情。
- 人工回复、客服接管和处理结果登记。人工接管期间暂停对应会话的自动回复。

### 06　消息模板

- 纯文本、图片、图文组合、网站链接、商品介绍和活动通知六类模板。
- 模板新建、编辑、搜索、类型筛选、预览和删除。已排期任务保留原消息内容。
- PNG、JPEG、WebP、GIF 图片，浏览器本地压缩与发送前预览。单条消息最多 4,000 字，单张图片上限 2 MiB。

### 07　定时任务

- 已授权的好友和群聊可混选，支持分组、标签和客户阶段筛选、跨页选择、排除项统计。单个群发任务最多 100 个对象。
- 立即、指定时间、每天、每周、每月、五段式 Cron，预览未来最多 5 次执行时间。
- 定时群发和定时工作流可在日历中逐周查看未来 35 天的安排，按日期筛选任务。
- 任务编辑、复制、暂停、恢复和取消。批量任务暂停时保留剩余进度。
- 逐个对象的发送结果、失败原因、授权复核、退订过滤、频率限制、重复消息拦截与连续失败自动暂停。

### 08　自动化工作流

- 可视化画布、节点拖放与连线、条件分支、变量引用、JSON 导入导出、逐节点执行记录。
- 内置咨询标签与跟进、值班交接提醒、订单审核与分流模板。支持撤销、重做、自动排列和独立的结构检查。
- 7 类触发器包括好友申请、好友消息、群消息、关键词、新成员入群、定时计划和网站 Webhook。
- 9 类动作包括文字回复、图片发送、添加标签、AI 回复、商品查询、网站 API、创建跟进、通知管理员和人工审批。
- 每条流程支持 2 至 40 个节点、最多 80 条连线。审批状态持久化，支持审批后继续执行。

### 09　AI 智能客服

- OpenAI 兼容接口。内置 OpenAI、Gemini、DeepSeek、Grok、Claude 的配置选项，支持自定义 API 地址和模型名称。
- 账号独立人设、系统提示词、回复开关与敏感词。上下文可设为 0 至 32 条历史消息，按账号、会话和群内发言人隔离。
- 私聊、群内 @、已授权群消息和工作流触发策略，支持敏感词转人工和模型异常处理。
- 本地预检展示敏感词、知识片段与网站查询条件，不调用外部接口。多轮试答使用已保存配置，独立于真实 QQ 会话。

### 10　知识库

- 知识条目新增、编辑、分类、启停与删除，支持账号专属和多账号共享。
- 中英文关键词检索、命中测试、标题和分类优先匹配。每次 AI 回复最多检索 4 条启用资料。

### 11　客户管理

- 客户来源、分组、备注、咨询历史、跟进记录、到期提醒与处理结果。
- 线索、有意向、跟进中、已成交、未转化五个阶段。每位客户最多 32 个标签。
- 联系状态、授权范围、授权时间和授权依据。CSV 导入导出，单次导入最多 5,000 行。

### 12　网站接口

- 商品、价格、库存和订单状态查询适配器，咨询提交、自定义 API 和接口测试。业务数据依赖网站方提供的接口。
- 订单完成、工单更新、咨询、活动和自定义事件回调。
- HMAC-SHA256 签名校验、时间戳校验、按账号与事件 ID 去重。

### 13　运营概览

- 在线 QQ 数、好友总数、群组总数、今日新增好友、今日咨询人数。
- 今日发送量、AI 回复次数、任务成功率与失败率、客户转化趋势。
- 数据库状态、实时连接、调度器状态、运行中的任务与到期跟进。
- 按当前 QQ 汇总待审好友、入群邀请、待提交与验证、未读消息。快捷入口直达批量加好友、批量加群、群发通知和自动规则。
- 切换全部或当前账号，查看消息、客户、任务趋势。支持图例筛选、逐日明细和自定义快捷入口。

### 14　数据统计

- 按账号或全部账号汇总，支持近 7、14、30、90 天及自选 1 至 90 天，按北京时间统计。
- 对比上一等长区间，按列排序、CSV 导出。从失败次数打开执行记录、查看原因、定位到具体任务或工作流。
- 新增好友、去重咨询人数、发送量、AI 回复量、任务结果、客户转化率与成交趋势。

### 15　系统日志

- 账号连接记录、管理操作审计、异常信息、操作者与事件时间。
- 自动刷新，按账号、模块、级别、操作者和关键词筛选。

### 16　系统设置

- 管理员、运营人员、只读成员三级角色，登录认证、成员启停、修改密码、登录设备管理与远程退出。
- API Key、协议令牌与签名密钥加密存储。SQLite 支持手动备份和每日自动备份，保留最近 14 份。
- 海湾蓝、深海青、暮紫、松绿四套配色，支持浅色、深色、跟随系统和紧凑列表。可折叠侧栏、快捷搜索、iPhone 触控导航。

## 管理后台

[深色模式](docs/images/overview-dark.png) · [手机概览](docs/images/phone-overview.png) · [登录界面](docs/images/setup.png) · [配色对照](docs/images/themes.png)

![会话列表与回复窗口](docs/images/inbox.png)

[联系人批量整理](docs/images/organize.png) · [AI 预检](docs/images/inspector.png) · [预设流程](docs/images/presets.png) · [手机会话](docs/images/phone-room.png)

![财宝移动端 · 运营概览、实时消息与定时任务](docs/images/mobile.png)

截图来自隔离联调环境。首次安装无预置账号、客户或任务。

## 平台与接口

|项目|支持范围|
|---|---|
|操作端|Windows Edge、Chrome，iPhone Safari、主屏幕入口|
|服务端|Windows 10 / 11 x64 运行包内置 Python、Node.js 与协议库。通用版支持 Windows、Linux、Docker Compose，原生部署需 Python 3.11+，Icalingua++ 另需 Node.js 22.12+ 和 npm|
|前后端|Vue 3、TypeScript、Element Plus、FastAPI、WebSocket、APScheduler|
|数据库|SQLite，支持 PostgreSQL|
|QQ 协议|Icalingua++ 使用 [OICQ 1.26.34](docs/icalingua.md) 本机进程。NapCat 支持本机安装、服务器托管及外接模式，公开的反向连接仅接受 NapCat.Onebot v11。详见[协议与许可](docs/research.md)|
|联系权限|人工消息、定时通知、工作流回复、欢迎语和 AI 回复分别授权。群内定向 @ 同时校验群和成员权限|
|项目许可|[MIT](LICENSE) · [第三方依赖声明](docs/THIRD-PARTY-NOTICES.txt)|

## 下载与文档

|财宝 1.8.19|下载|文件校验|说明|
|---|---|---|---|
|Windows 10 / 11 x64 本机运行|[Windows 版 ZIP](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-x64.zip)|[SHA-256](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-windows-x64.zip.sha256)|[本机扫码与升级](docs/windows.md)|
|Linux、Docker 或自行安装依赖|[通用版 ZIP](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19.zip)|[SHA-256](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19.zip.sha256)|[Icalingua++](docs/icalingua.md) · [NapCat 服务器版](docs/server-qq.md)|
|已有 Linux x86_64 财宝 1.8.4 至 1.8.19|[扫码升级工具](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-linux-x64.pyz)|[SHA-256](https://raw.githubusercontent.com/x86begin-c/caibao-qq/downloads/v1.8.19/caibao-1.8.19-linux-x64.pyz.sha256)|[条件、操作和回退](docs/server-qq.md#现有财宝一键升级)|

[版本说明](https://github.com/x86begin-c/caibao-qq/releases/tag/v1.8.19) · [新版工作台](docs/workbench.md)

[Windows 本机版](docs/windows.md) · [版本与组件校验](docs/qq-components.md) · [部署与备份](docs/deployment.md) · [个人 QQ 扫码](docs/guide.md#个人-qq-扫码登录) · [Windows 与 iPhone](docs/devices.md) · [操作手册](docs/guide.md) · [工作流与网站接口](docs/integrations.md) · [QQ 协议支持范围](docs/research.md)

[架构与数据结构](docs/architecture.md) · [开发与测试](docs/testing.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md)

财宝为独立开源项目，与腾讯及各模型服务商无官方隶属关系。
