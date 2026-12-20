# 接口与许可证核实

核对时间 2026-12-18 至 2026-12-19 UTC。使用 GitHub 公开仓库浅克隆、分支及标签列表、Releases API 和各仓库文档，以下链接锁定核对的提交。公开发行包不含第三方 QQ 程序。Windows 版支持本人确认后安装，见[组件来源](qq-components.md)。

|项目和实查版本|依据与结论|采用方式|
|---|---|---|
|[NapNeko/NapCatQQ](https://github.com/NapNeko/NapCatQQ/tree/105f38e3ecb1428c147e0f9165f65f854233d988)|唯一公开分支 main 只有 Ending README。没有标签，最新 release 返回 404，napneko.github.io 返回 404。[上一提交](https://github.com/NapNeko/NapCatQQ/blob/363a59563d713064853542053d21c7936a38dadd/README.md) 也只剩 README，提及混合许可、未经授权禁止基于其代码开发，链接的 LICENSE 已不在树里。无法审计当前实现或认定可自由分发。|优先兼容用户合法持有的 NapCatQQ OneBot 11 实例。对接下表列出的历史 WebUI 契约和 OneBot 11，按实例实际回执判断兼容性。没有复制上游代码、内置镜像或自动安装 QQ 客户端。|
|[dix8/QQBot](https://github.com/dix8/QQBot/tree/3830eb407c77a9ef0068b4d517f83f902cd86cdd)|AGPL-3.0。核对 README、docs/plugin-development.md、server/src/ws/{onebot-client,event-handler}.ts、web/src/views 下的 BotsView 与 GroupsView。Fastify、反向 WS、按连接维护 echo 和请求事件、腾讯头像 CDN。|借鉴协议行为，独立实现 Python 适配层。未合并 AGPL 代码。|
|[AstrBotDevs/AstrBot](https://github.com/AstrBotDevs/AstrBot/tree/9959dd5db92c2a3242a25d9673f3a6ee91f7b13d)|AGPL-3.0。核对 docs/zh/platform/aiocqhttp.md、astrbot/core/platform/sources/aiocqhttp/aiocqhttp_platform_adapter.py。使用 X-Self-ID 与反向 WS，有独立的官方机器人接入。|以账号、群、用户分隔会话。无需引入第二个服务和插件执行环境。|
|[Jiangys-Crz/jiangysbot-public](https://github.com/Jiangys-Crz/jiangysbot-public/tree/dcf05fe326a9c5fe743e5ced6635f2ce8b2855a4)|MIT，README 2.2.0。核对 src/qq.js、docs/QQ机器人指令.md。使用官方 OpenAPI v2 与 OpenID，扫码绑定的是官方机器人。|保留账号独立授权、任务持久化等设计，不混用官方 OpenID 与个人 QQ 号。|
|[OneBot 11](https://github.com/botuniverse/onebot-11/tree/d4456ee706f9ada9c2dfde56a2bcfc69752600e4)|核对 communication/ws-reverse.md、ws.md、authorization.md、api/public.md、event、message/segment.md。仓库根目录没有 LICENSE。|按公开协议实现互操作，不复制文档内容。|

如后续修改、集成或网络提供上述 AGPL 程序，需另行审核其源代码提供义务。MIT 代码如复用应保留版权和许可。协议对接本身不能代替腾讯平台授权。正式运营前确认 QQ 服务条款、客户同意、个人信息处理权限、广告及模型服务合规性。

## 个人 QQ 扫码依据

核对了 NapCatQQ [历史源码](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/index.ts) 和 [许可证](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/LICENSE)。该提交采用 Limited Redistribution License for NapCat，限制复制、改动和再发布，明确禁止将该代码用于商业目的。财宝的 MIT 许可仅适用于本项目，不授予第三方软件使用权。商业使用须先取得相应授权。当前上游首页只保留结束说明，此处的接口不代表所有安装版本都支持。

另核对了 [小鲸鱼的扫码模块](https://github.com/HaireXe-d/HaireXe-dsh-qq-whale/blob/f861f0ed89bc4d77f8a900b19c8fa64ecd6fecf1/lib/qr-login.js) 和 [MIT 许可证](https://github.com/HaireXe-d/HaireXe-dsh-qq-whale/blob/f861f0ed89bc4d77f8a900b19c8fa64ecd6fecf1/LICENSE)。它也通过 NapCat WebUI 获取个人 QQ 登录二维码。财宝独立实现适配层，不复用其安装器、密钥或账号数据。

|核实依据|财宝使用的接口和校验|
|---|---|
|[管理授权](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/api/Auth.ts)|`POST /api/auth/login` 使用 WebUI 授权摘要，按需提供 `totpCode`。临时 Credential 仅留服务端，关闭时请求 `POST /api/auth/logout` 撤销本次管理授权。|
|[登录路由](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/router/QQLogin.ts) 与[处理函数](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/api/QQLogin.ts)|`POST /api/QQLogin/CheckLoginStatus` 读取在线状态和二维码内容。缺码时调用 `GetQQLoginQrcode`，用户刷新时调用 `RefreshQRcode`。只显示受支持的 `https://txz.qq.com/p?k=…` 登录内容。其他格式停止显示，需核实后再适配。|
|[QQ 客户端](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-shell/base.ts)、[版本路由](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/router/Base.ts)|登录成功后以 `POST /api/QQLogin/GetQQLoginInfo` 获取数字 UIN 和在线状态。`GET /api/base/QQVersion` 获取桌面 QQ 版本，`GET /api/base/GetNapCatVersion` 获取服务版本。|
|[OneBot 配置](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/api/OB11Config.ts) 和[配置结构](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/onebot/config.ts)|`POST /api/OB11Config/GetConfig` 读取配置。确认接入后只追加所需的 `network.websocketClients` 条目，通过 `POST /api/OB11Config/SetConfig` 的 `config` 字符串提交完整配置，再次读取核实。上游没有原子条件写入，配对期间请不要同时编辑配置。|
|[反向 WS](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-onebot/network/websocket-client.ts) 和[版本回执](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-onebot/action/system/GetVersionInfo.ts)|检查 Bearer、`X-Self-ID`、`get_login_info`、`get_status` 和 `get_version_info`。只接受 `NapCat.Onebot`、`v11` 和非空版本，不使用 QQ 开放平台机器人登录。|

这套校验依赖部署者信任自己的 NapCat 和电脑 QQ。接口返回值无法证明任意第三方服务的真实性，也不构成腾讯官方认证。NapCat 接入不接收 QQ 密码，不代过验证码，不保证腾讯的设备验证、风控或后续版本兼容。测试使用隔离的接口服务，未代用户登录真实 QQ。

## 服务器扫码登录依据

- [小鲸鱼安装脚本](https://github.com/HaireXe-d/HaireXe-dsh-qq-whale/blob/f861f0ed89bc4d77f8a900b19c8fa64ecd6fecf1/install.mjs#L315-L385) 的这一版本面向 Windows，会复用或安装 NapCat 并准备 WebUI 和消息配置。这解释了为何使用者可以省去手填配置。不能据此判定其他同名部署使用相同的协议端。
- 核对时，脚本引用的 NapNeko/NapCatQQ 发行版 `v4.18.42`、原 NapNeko/NapCat-Docker 仓库与 Docker Hub 的 `mlikiowa/napcat-docker` 仓库均返回 404。财宝公开包不再分发这些客户端程序。Windows 本机安装器支持用户确认后获取指定的社区存档。服务器模式只接受部署人员准备的本地镜像。历史代码只能用于核对接口，不能据此推断当前仍可从原地址安装。
- 对照两个保留的容器启动脚本 [版本 A](https://github.com/j-dank/NapCat-Docker/blob/dc3ca1abc2bcb3b5f1e1087db12c1b8e337d243b/entrypoint.sh)、[版本 B](https://github.com/XueyuanPang-Google/NapCat-Docker/blob/2607fa086898da59b9aa86a79863a9518139975a/entrypoint.sh) 和 [Dockerfile](https://github.com/j-dank/NapCat-Docker/blob/dc3ca1abc2bcb3b5f1e1087db12c1b8e337d243b/Dockerfile)，核对了入口、UID/GID、`WEBUI_TOKEN`、6099 端口及两个持久化目录。仅据此编写独立的 Compose 配置和启动包装脚本，没有将镜像来源切换为这些第三方仓库。
- [WebUI 启动逻辑](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/index.ts) 支持 `NAPCAT_WEBUI_SECRET_KEY`、`NAPCAT_WEBUI_PREFERRED_PORT`。快捷登录[路由](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/router/QQLogin.ts) 与[实现](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/api/QQLogin.ts) 定义了 `POST /api/QQLogin/GetQuickLoginQQ` 和 `POST /api/QQLogin/SetQuickLoginQQ`。后者接收 `uin`，使用当前 QQ 号或空字符串，写入后重新读取确认。已有其他号码时阻止覆盖。此设置无法代替首次扫码或平台要求的额外安全验证。

## Windows 本机运行依据

- 对照历史[发布流程](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/.github/workflows/release-publish.yml)、[启动脚本](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-develop/napcat.bat)和[入口](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-develop/index.js)。对应发行包包含 x64 Node、QQ 原生库、版本文件与 NapCat Shell，使用工作目录下的 `node.exe index.js` 启动。系统自带的桌面 QQ 或单独的 Node 安装缺少这套接口。
- [工作目录](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-common/src/path.ts)与[客户端数据路径](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-shell/data-path.ts)支持 `NAPCAT_WORKDIR` 和 `NAPCAT_QQ_DATA_DIR`。[WebUI](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/index.ts)及[配置处理](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/helper/config.ts)用于核对绑定地址、配置路径与首选端口。按[OneBot 配置](https://github.com/NapNeko/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-webui-backend/src/api/OB11Config.ts)在独立目录中初始化空监听列表。登录及后续配对仍以实际回执为准。
- 核实时原版 `v4.18.42/NapCat.Shell.Windows.Node.zip` 下载返回 404。三份社区存档逐字节一致。财宝 1.5.0 支持本机校验安装 QQ 9.9.31 + 4.18.42、QQ 9.9.38 + 4.20.0 社区 Shell 与 NapCat-M 4.18.45。QQ 原生组件及第三方程序不适用本项目 MIT 授权。详见[组件来源和实测边界](qq-components.md)。

## 接口边界

* OneBot 端启用反向 Universal WebSocket、JSON 数组消息、独立 Bearer Token，绑定预期 QQ。通过 get_login_info 核验身份、get_status 确认在线、get_version_info 记录实际报告版本。未知状态不算在线。通过 get_friend_list、get_group_list 拉取名单。get_group_member_list 只按需读取。get_group_member_info 核实群管理员角色或目标群成员身份。
* request 事件携带 flag，用 set_friend_add_request(flag, approve) 及 set_group_add_request(flag, sub_type, approve) 处理。好友申请按管理员设置的关键词、完整匹配或全部通过策略处理，可配置排除词和每日上限。群 add 仅在有管理权、已授权且明确开启、关键词匹配时自动同意。invite 表示邀请登录号入群，必须人工处理。friend_add、group_increase 通知触发欢迎逻辑。
* send_private_msg(user_id,message)、send_group_msg(group_id,message) 仅发送数组段 text、image 或 at，图片使用 base64://。链接、活动和商品是文本内容。群友定向使用群内 @，对方和群均须授权。私信不会因群成员身份自动开放。成功要求实际 message_id 回执。拒绝、超时、权限不足按实际结果记录，不伪造送达或已读。
* OneBot 11 没有标准 QQ 扫码、强制登录退出、主动申请加群、主动拉人入群接口。扫码由上述独立的 NapCat WebUI 提供。QQ 登录凭证由 QQ 客户端管理，相关二次验证需本人完成。邀请他人入群由人工工单跟踪。本人申请入群使用下文的客户端通道，普通 OneBot 连接只登记和核验。头像来自腾讯公开 CDN，网络不可达时显示名称首字或号码末两位。
* 没有 aizc.club 的接口合同，不向猜测的路径发请求。只有管理员明确配置的适配器地址才能调用。Claude、Gemini 等需服务商或网关支持 OpenAI Chat Completions。实际可用模型、平台权限和协议端兼容性需在相应环境验证。

### 好友与群申请

**1.8.7 增加按号查找。** 两种接入均通过精确号码读取陌生人资料。只返回号码和昵称，并核对上游返回的号码。NapCat 使用 [OneBot 11 公开动作](https://napcat.napneko.icu/develop/) `get_stranger_info`，`set_friend_add_request` 只处理带原始标识的收到的申请。手机名片跳转仅在点击时触发，取决于浏览器、系统和 QQ 版本。可复制号码到 QQ 处理。Icalingua++ 通过已锁定版本的 [addFriend](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/core/troop.js#L461-L486) 发起申请。只有明确选择按号添加时才传入无群来源标志，群内申请仍然核实群成员身份。真实受理取决于登录状态、平台规则和收件人的设置。

**1.8.4 增加后台入群批次。** 2026-12-19 核对[Windows 组件与摘要](qq-components.md#下载核验)，检查 QQ 9.9.31-49738 提供的 `getGroupService`、`getSearchService`、`getGroupList`、`searchGroup`、监听器注册方法及 `reqToJoinGroup`。4.18.42 的插件加载器会拒绝未列入名单的插件，4.20.0、NapCat-M 4.18.45 的代码也有此限制。Windows 托管进程通过独立的财宝入口运行原有 QQ 启动脚本，直接调用客户端的群服务。没有改写发行包、替换插件身份或虚构 OneBot 动作。

- 查询依据包括 [QQ 搜索回调结构](https://github.com/XingYunStar/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-core/listeners/NodeIKernelSearchListener.ts) 及 4.18.42 发行包的 `GroupApi`。外层和 `searchGroupInfo` 均可能带群号，需要同时核对，问题和入群条件在内层。验证授权字段、上游原始错误、参考答案不传给网页。
- [客户端类型声明](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelGroupService.d.ts#L2811-L2822) 与 [另一份声明](https://github.com/XingYunStar/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-core/services/NodeIKernelGroupService.ts#L264) 的参数数量存在差异。对照[公开调用示例一](https://github.com/dengyie/web-qq/blob/e4ef409bbbd20b0b16112f8a2d986942d76ef48f/napcat/plugins/napcat-plugin-joiner/index.mjs#L556-L629)和[示例二](https://github.com/gl813788-byte/codex-qq-bot/blob/a9cd7d17d61d2d2fe0d9cb7b9b49c3eddb91dd1d/modules/napcat-social-bridge/index.mjs#L596-L625)核对数据契约。只有明确的同步参数数量错误才允许改变调用签名，超时、异步失败或不明确回执不重试。返回 1 可能表示待审批，也可能是一般失败，缺少明确的待审信息时保留为待核实。
- [后台队列](../app/group_batches.py)绑定已认证的登录会话、在线 QQ、配对位置及连接，逐条核对群号、入群问题和原验证消息。Windows 通道在发出前通过已认证的 `QQLogin/GetQQLoginInfo` 再验当前 QQ。财宝的提交记录先落库，进程中断不会重放。每个群单独输入的答案仅用于当次调用，不写入数据库或日志。
- 在隔离环境使用随包 Windows Python 与 Node 启动原始 NapCat 4.18.42，完成本机 WebUI 认证、登录状态读取、身份拒绝及注销测试。浏览器、队列、申请回执和群通知采用隔离测试端验证。未使用真实登录凭据或向外部群提交，真实账号风控、客户端版本和群审批以实机回执为准。

**1.8.2 增加 Icalingua++ Windows 本机密码登录。** 核对 [1.26.34 登录入口](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/client.js#L391-L410) 和[登录路径选择](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/wtlogin/login-password.js#L90-L108)，传入 SDK 接受的密码摘要后可以单独走 NT 密码登录。未提供密码且没有有效会话时才取码。`ICA-NO-IMAGE` 源自[上游的取码失败分支](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/wtlogin/login-qrcode.js#L125-L157)，该分支无法区分服务端状态非零或响应缺少图片，不能据此推断具体账号被限制。设备验证处理范围见 [Windows 登录](icalingua.md#windows-本机密码登录)。没有使用真实账号登录，不能保证服务端接受。

**1.7.0 新增独立的 Icalingua++ 协议。** [OICQ 1.26.34 的公开实现](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/client.js#L601-L616) 包含 `addFriend(group_id, user_id, comment)` 和 `addGroup(group_id, comment)`，对应[群友申请](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/core/troop.js#L461-L486)和[入群申请](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/core/troop.js#L256-L276)。[上游类型声明](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/index.d.ts#L1839-L1842) 对加群标注了风控。财宝仅为本机经核验的 Icalingua++ 进程开放这两项操作。预检不发申请，协议受理仍需 QQ 联系人或群名单核验。详见[范围与测试边界](icalingua.md)。

**NapCat 与 OneBot 11 的范围如下。**

财宝 1.6.0 交叉检查了兼容组件 4.18.42、4.20.0 提供的 OneBot 动作和[公开动作路由快照](https://github.com/laowumdzz/NapCatQQ-Latest/blob/d98dfaeaa0c2ec2a6ec09aab84caf319d4930e1c/packages/napcat-onebot/action/router.ts)。该快照仅供核对，不能代替部署版本的真实回执。未在这些动作中找到凭 QQ 号发出加好友申请或凭群号主动申请入群的接口。`set_group_add_option` 用于设置入群方式，不能代替加入群聊。申请中心不调用猜测的扩展动作。

|场景|实际动作与核验|
|---|---|
|收到好友申请|在 `request.friend` 事件取得的 `flag` 上调用 `set_friend_add_request`。规则与名单都通过才允许自动同意|
|收到群申请|用 `get_group_member_info` 实时核验管理角色，再使用申请原始 `flag` 和 `sub_type=add` 调用 `set_group_add_request`。`invite` 只接受单独人工操作|
|群内选择好友|用 `get_group_member_list` 获取有权查看的名单，选人后预检并在登记时再次核实。由本人在 QQ 群名片提交，`friend_add` 或 `get_friend_list` 核验|
|申请加群|Windows 托管 QQ 在财宝确认后由后台申请。兼容扩展走认证路由。普通 OneBot 无主动申请方法。仅本人 `group_increase` 通知或 `get_group_list` 返回的真实成员关系可核验|
|处理超时|未确认的审批进入待核实状态，人工核实只保存结果，不重发旧凭据|

### 群成员添加好友与群发

以下接口说明针对 NapCat。

再次比对 OneBot 11 [公开动作清单](https://github.com/botuniverse/onebot-11/blob/d4456ee706f9ada9c2dfde56a2bcfc69752600e4/api/public.md)、[好友新增通知](https://github.com/botuniverse/onebot-11/blob/d4456ee706f9ada9c2dfde56a2bcfc69752600e4/event/notice.md)、隐藏动作和 QQBot 的连接、申请处理源码。`set_friend_add_request` 的 `flag` 必须来自已收到的申请事件，没有以目标 QQ 号直接发起好友请求的标准动作。群内可见成员和对方允许加好友是两种不同权限。财宝支持从合法可见成员中单选或批量选择，核对身份、复制号码和验证内容，由操作者在 QQ 群名片提交。收到 `friend_add` 或 `get_friend_list` 实际查到后才核验成功。退订、重复待办、已在名单、本人会被拦截。

群发由调度器逐对象执行标准发送，并保留每个目标的成功、失败、未知状态和回执。账号范围、用途、群权限、当前名单与退订都在后端再次验证。群发不会自动把成员名单扩展成私聊对象。

### OpenAI 兼容地址

2026-12-18 核对以下官方文档。后台提供可编辑的基础地址，并追加 `/chat/completions`。模型 ID 需按自己的服务和账号权限填写。仅测试了本地兼容服务的请求、认证、上下文和响应处理，没有使用付费模型密钥。

|选项|默认基础地址|核对依据|
|---|---|---|
|OpenAI|`https://api.openai.com/v1`|[Chat Completions API](https://platform.openai.com/docs/api-reference/chat/create)|
|Gemini|`https://generativelanguage.googleapis.com/v1beta/openai`|[OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai)|
|DeepSeek|`https://api.deepseek.com`|[Your First API Call](https://api-docs.deepseek.com/)|
|Grok|`https://api.grok.com/v1`|[xAI 官方目录](https://docs.x.ai/llms.txt) 指向的 [Chat Completions](https://docs.grok.com/developers/model-capabilities/legacy/chat-completions.md) 已标记为旧版，使用前核实所选模型。若服务仅提供 Responses API，需自行提供兼容网关|
|Claude|`https://api.anthropic.com/v1`|[OpenAI SDK compatibility](https://platform.claude.com/docs/en/api/openai-sdk)，仅兼容子集|
|自定义|空|需提供支持非流式 Chat Completions、Bearer 鉴权和字符串响应的网关|

SDK 的额外功能不自动等同于 HTTP 合同兼容性。当前仅依赖 `model`、`messages`、`stream: false` 及返回的 `choices[0].message.content`，不调用原生多媒体、工具调用或 Responses 接口。

## Linux QQ 组件校验

2026-12-20 核对[社区镜像构建项目](https://github.com/XueyuanPang-Google/NapCat-Docker)及其 [GHCR 发布](https://github.com/XueyuanPang-Google/NapCat-Docker/pkgs/container/napcat)。Linux x86_64 升级工具固定到 `ghcr.io/xueyuanpang-google/napcat@sha256:062a222b39540fbe2d825502cf47938905b0f7813eda382b432c954bc36fda4d`，对应 Linux QQ 3.2.34-53644、NapCat 4.18.42。镜像内 `NapCat.Shell.zip` 的 SHA-256 为 `02e5ff0f79916c1e04c81c1b4590056406fb4293f1f1300c955e71fd08b2829d`。主机单独拉取镜像，财宝的 Git 仓库、通用包和更新工具都不分发这些组件。镜像是第三方归档，原软件的许可、账号使用条款和平台限制仍然适用。

已逐层核验该架构的镜像数据，隔离离线启动实际 Linux 客户端，并验证非 root 运行、WebUI 授权、`base/GetNapCatVersion`、`QQLogin/CheckLoginStatus` 和会话退出。使用财宝自己的启动入口，QQ 与后台只通过专用网络通信，配对卷只读。离线验证不代表腾讯必然发码，实际部署时额外校验 `txz.qq.com` 的登录数据格式，账号本人仍需用手机 QQ 完成登录。

R3 还核对了南京大学镜像服务 `ghcr.nju.edu.cn` 返回的相同架构清单及全部 9 个镜像层。固定的配置摘要为 `sha256:f4111095de91cdd40bac7ad56667c85ffafb9af18d6244e1256d30e1c4e0f573`。本机已有相符镜像时直接复用，未命中时由[分段下载器](../scripts/server_fetch.py)检查全部内容。QQ 组件仍由第三方提供。

### Linux 托管好友申请的兼容范围

财宝 1.8.8 的 Linux 专用镜像使用独立的 QQ 数据目录，并保留原 NapCat 工作目录。参阅 [NapCat 路径处理](https://github.com/XingYunStar/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-common/src/path.ts)。安装前校验基础镜像和启动入口，运行包不含上游二进制文件。

公开的社区类型声明 [Int64String](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/common/primitives.d.ts)、[验证要求](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelAddBuddyService.d.ts) 和 [好友请求与事件](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelBuddyService.d.ts) 用于判断接口形状。号码以十进制字符串传入，核对资料中的号码与用户标识。客户端接口并无送达保证，需结合 [QQ 申请列表事件](https://github.com/XingYunStar/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-core/apis/friend.ts) 与好友名单判断。不会将验证链接、完整的申请列表或客户端原始响应发到浏览器。

服务器版使用 [QQ 登录服务](https://github.com/XingYunStar/NapCatQQ/blob/72912f293924f43463b5976b01fc094a8ae11481/packages/napcat-core/services/NodeIKernelLoginService.ts) 与 WebUI 双重核对自动恢复条件。按号查询和主动申请使用 QQ 号码搜索的来源字段，参见[社区接入示例](https://github.com/CloverNT/CloverCore/blob/847596448580ae337d8c7cd27cf3531c6e486024/src/Core/Nt/Services/FriendService.cpp#L494-L610)。对方标识被隐藏时，以资料和验证要求中精确相同的完整 QQ 号为准，隐藏标识不用于提交和比对。核对接收情况时只处理同一目标、本人发起、时间相符的记录。外发记录无从核对时停留在待核实，原始尝试记录保留。

财宝 1.8.9 增加对 [AddBuddyRsp 的验证字段](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelAddBuddyService.d.ts#L37-L49) 和 [BuddyReq 的方向、时间与标记](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelBuddyService.d.ts#L171-L197) 的检查。非空验证字段按需要本人核对处理，不解析、不展示、不保存其中的数据。资料与类型声明无法证明某次申请的送达情况。


### 1.8.10 群服务

[群服务声明](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelGroupService.d.ts#L4136-L4170) 列出带成员建群和主动入群调用。[入群参数](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelGroupService.d.ts#L2681-L2691) 的群号使用十进制字符串。[搜索结果](https://github.com/CloverNT/NtKernelDts/blob/a4052c4862b00f3783c678bb31a3567c5fb707b2/services/NodeIKernelSearchService.d.ts#L690-L697) 通过回调返回。第三方类型声明用于确定字段，具体支持情况取决于运行中的 QQ 版本与账号。财宝不会把创建回执当作所有受邀人都已入群的证明。
