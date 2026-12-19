# 财宝 · 架构与可行性

浏览器使用 Vue 3、TypeScript、Vite、Element Plus、Lucide 图标与 Vue Flow 图编辑器。单进程 FastAPI 同源提供构建产物、管理 API、管理端实时事件 WS、OneBot 反向 WS 和签名网站入站。使用成熟的 SQLAlchemy、APScheduler、cryptography、Argon2 和 HTTPX。多账号在同一实例中隔离授权、消息、模型配置与任务。个人 QQ 扫码使用 NapCat WebUI，收发消息走 NapCat.Onebot v11 Universal 反向连接。详见 [调研结果](research.md)。

## Windows 本机运行

Windows 发行包使用带固定哈希的 CPython 嵌入版及预构建依赖，`scripts/windows_desktop.py` 先获取用户目录独占锁与本机端口，再由同一进程提供管理服务。`scripts/windows_runtime.py` 识别并导入用户在本机确认的 Windows Node 组件，校验文件名、大小、隔离能力和程序摘要。`scripts/windows_api.py` 调用 Windows 文件选择与确认对话框，使用 Job Object 管理本次启动的进程。

`scripts/windows_sources.py` 只获取固定 GitHub 与 NuGet 版本，限制 HTTPS 重定向、读取量和运行时摘要。程序先在临时目录完整校验，再替换生效版本指针。新版 Shell 不沿用旧 Shell 的脚本。`scripts/windows_qq.py` 核验腾讯安装文件的内嵌 7z 资源与独立解包工具，仅提取 QQ 9.9.38 配套的 16 个文件。旧版只复用 Node、启动脚本与 QQNT.dll 引导文件。`scripts/windows_bundle.py` 按 Windows 发行清单逐文件核对，原始组件按 ZIP 摘要复核，已有安装按允许的路径和内容总摘要复核。在未准备组件的 Windows 本机版，管理员可从回环地址请求准备登录环境。`POST /api/napcat/windows-setup` 只接受空对象，不接受命令、文件、版本、下载地址或凭证。启动器在独立线程核对已有安装或请求本机用户确认，按固定摘要准备组件。并发请求复用同一次准备过程，当前启动器在关闭前拥有全部子进程。

每个账号有自己的工作目录、QQ 数据目录、端口和密钥。`app/hosted.py` 向服务器和本机模式提供相同的配对逻辑。Windows 只连接预定回环地址。外接已有服务时保持原有授权流程。未导入程序、文件变化、进程异常时保留管理后台并明确显示不可扫码的原因。参见[安装说明](windows.md)。

Icalingua++ 和 NapCat 使用独立登录状态。前者取码错误按固定类别转换，登录进程不回传协议日志。手动发起的新会话可在首次出码前遇到网络故障时使用一次 SDK 默认地址。管理员可请求 `POST /api/icalingua/diagnose`，检查运行组件、临时目录和固定 TCP 目标，检查不启动登录。切换到 NapCat 时继续校验预期个人 QQ 号，迁移已有绑定需要额外确认。

## 界面与终端

`web/src/styles/palette.css` 定义海湾蓝、深海青、暮紫、松绿及各自的深色变量，`controls.css` 和 `shell.css` 统一控件与导航。登录页与概览使用同一幅可缩放的本地 SVG，字体优先使用系统中文字体，拉丁字符和数字使用随包分发的 Inter。`QuickFind.vue` 根据已有路由和角色过滤搜索结果，接口权限仍由服务端校验。外观偏好仅保存在浏览器本地。Vite 使用 `unplugin-vue-components` 的 Element Plus 解析器，按路由引入用到的控件。样式在控制台覆盖规则前统一加载。

## 运行路径

1. 首次启动通过本机初始化码创建管理员。使用 HttpOnly 会话、同站策略、请求头和服务端角色校验。管理员维护凭据、授权和人员，运营人员处理业务，只读用户查看。数据库只存 API 与协议令牌密文。主密钥独立于备份。
2. QQ 端主动建立连接。接收器持续分派回执，同时用有界事件队列处理业务，避免在接收循环中等待自己的回执。只允许标准动作清单。会话断开、心跳异常、身份不符可查日志。WebSocket 通知后台重新读取有权限的数据。
3. 先去重、处理退订与敏感问题，再运行账号规则和有向无环工作流。条件节点按真假走边，普通节点按下一条边执行。人工审核保存执行快照，审批后继续。文本模板只替换指定变量，不运行任意代码。模型只能产生文本。网站请求仅可用预配置操作。
4. 所有出站共用发送服务。在外发前核验账号、名单、联系许可、频率和重复内容。群内定向 @ 还需核验群组与成员双方的授权和当前成员身份。先提交发送占位，再请求远端。结果不确定时保留人工核对状态，避免自动重发。任务支持单次及 Cron 日历语义，数据库持久化下次时间，APScheduler 驱动到期检查，错过多次的循环只合并执行一次。
5. SQLite 使用 WAL、外键及在线备份，业务时间为 Asia/Shanghai，存储 Unix 秒。SQLAlchemy 数据访问层支持替换数据库 URL。运行单个 worker，避免多进程连接表和定时调度冲突。横向扩容前需共享消息总线、会话路由和分布式任务锁。
6. 统计按真实事件和发送回执聚合，历史同步不计入当天新增好友。CRM 与好友共享联系人身份，授权状态只有一处。CSV 不得批量抹掉退订。网站回调使用时间戳和 HMAC 校验、事件 ID 去重。实际平台限制见调研文档。
7. Windows 和 iPhone 共用响应式前端。浏览器通过安装清单及图标添加桌面入口。Service Worker 只处理根页面网络失败时的提示，不写入 Cache Storage，不重放请求。手机切换回前台会重新检查登录状态，重建失效连接并刷新数据。撤销登录按用户和会话检查权限，WebSocket 发送事件前也会校验登录是否仍有效。

## 服务器上的个人 QQ

`compose.qq.yaml` 将单个财宝服务与最多三个独立 QQ 容器连接。每个 QQ 使用各自的网络、管理密钥、桌面 QQ 状态和协议配置卷。财宝进程以 UID 10001 运行，在启动时创建 256 位随机密钥文件，服务端按固定地址选择对应实例。QQ 端只读挂载自己的密钥卷，管理端口未映射到宿主机。财宝不控制 Docker 守护进程。

`app/napcat.py` 将扫码会话绑定到管理员当前登录设备，最多保留 5 分钟。仅当本次会话发出登录码且前台浏览器显示过该码、QQ 已登录并且身份符合预期时，前端才发起自动绑定。原有账号迁移另需显式确认、旧连接离线及原令牌未变更。只有管理接口返回的登录号、配置读回和 OneBot 身份、状态及协议握手均通过后，才允许修改该账号的快捷登录设置。

`qqN_session` 和 `qqN_config` 由第三方客户端写入。财宝只管理在线回执与连接授权，不保存 QQ 密码。重启能否免扫取决于客户端和平台授权。[部署与恢复说明](server-qq.md)

## 数据设计

|关系或实体|唯一键与含义|
|---|---|
|users / sessions|唯一用户名，口令 Argon2 哈希，角色、有效期与可撤销会话。会话只存随机令牌摘要和简化设备类别|
|accounts|唯一 QQ 号，独立 Token、登录页、版本、连接状态、欢迎审批规则、AI 和网站配置|
|napcat_access|实例地址摘要为主键。仅在管理员主动记住授权时加密保存 WebUI 鉴权摘要|
|napcat_bindings|账号外键、登录实例地址摘要、电脑 QQ 版本及连接设置读回状态。读回前禁止反向连接|
|contacts|账号 + 类型 + QQ 或群号。记录当前名单、分类、标签、授权凭据说明、黑名单、群管理规则、客户来源、意向阶段和成交时间|
|messages|收发方向、会话、发件人、内容、时间、来源、去重键、结果与回执。群内自动答复按 thread_qq 记录对应提问者。支持查询历史及限额|
|message_reads|后台用户和 QQ 账号组成联合主键，保存已读的接收消息 ID。只允许阅读进度向前移动|
|conversation_reads|后台用户、QQ 账号、私聊或群聊类型、目标号码的联合主键，记录单会话已读上界。与整账号进度取较大值|
|tickets|好友或群申请、待加群友、加群登记、群收藏、邀请、人工客服、通知、跟进、工作流审核。按账号记录处理状态和结论|
|templates / knowledge|消息内容及图片、全局或账号独立的问答资料|
|jobs / runs|发送计划、工作流图、调度时间、状态、连续失败、执行快照、逐步日志和审批游标|
|events / logs|事件防重、审计、异常与连接日志。审计仅存操作摘要，不抄录请求体或凭据|

启动时由 `app/db.py` 创建缺失表，并为早期数据库增加缺失的 `messages.thread_qq` 和 `sessions.device` 列。数据库升级会补建 `message_reads` 以及 `messages(account, direction, id)` 索引。该步骤同时支持 SQLite 与 PostgreSQL。执行结构变更前需要备份。

`app/napcat_client.py` 封装经过核实的 WebUI 接口。`app/napcat.py` 将临时授权限定在原管理员会话和所选实例内，5 分钟到期。二维码仅返回给原浏览器，由本地组件绘制。确认时重新核对账号并检查原配置，写入后读回，等待真实 OneBot 握手。

协议动作集中于 `app/onebot.py`。群成员加好友进度及群发筛选位于 `app/outreach.py`，发送许可与防重复检查集中于 `app/delivery.py`。只在测试环境使用协议对端和 HTTP 替身。没有绑定 QQ、网站和模型时后台显示空数据和可执行的配置入口。手工建立 CRM、编辑模板、编排与本地节点执行均可独立操作。创建发送任务前需要已核验并授权的对象。

## 申请中心与阅读进度

- `app/applications.py` 对同一账号的批量登记加锁，好友名单在预检和入库时分别核验。批量选择只传选中的号码，未选中的群成员不因浏览或预检写入 CRM。群成员主动发出口令时仅新建待办，好友关系和消息授权保持原状。
- `app/people.py` 用同一工单锁处理人工和自动审批。申请凭据在服务端加密保存，接口响应不含 `flag`。处理前检验账号、人员角色、名单和工单状态。入群请求还需实时核实登录 QQ 的管理权限。邀请和普通入群申请分开处理。
- 收到的申请由 `pending` 经 `processing` 到达 `approved` 或 `rejected`。审批回执丢失、处理被中断或服务在处理时重启，工单转为 `unknown`，停止后续批量提交。人工在 QQ 核对后填写结果，核实接口不再次调用协议动作。
- 主动申请用 `add_friend` 和 `join_group` 记录。待提交和待验证分别对应 `prepared` 和 `submitted`，都属于 `pending`。只有对应 QQ 收到真实的关系通知或在同步名单中找到目标，才确认完成。停止跟进只关闭本地工单。
- `GET /api/accounts/{aid}/unread` 返回当前后台用户的未读数与消息上界。`POST /api/accounts/{aid}/read` 校验 `through` 确实属于当前 QQ 的接收消息后，原子更新个人阅读进度。`GET /api/messages?aid=1&unread=1` 仅查询该账号的未读消息。WebSocket 只通知客户端重新读取自己的进度，不广播个人阅读记录。

## 工作台数据接口

管理 API 复用会话认证与写请求来源校验。所有 `aid` 指财宝内部账号 ID，`target` 为目标 QQ 号或群号。数据范围由登录角色与实例决定。`aid` 筛选并不创建独立租户。

|接口|最低权限|行为|
|---|---|---|
|`GET /api/account-usage`|只读|按账号聚合名单、运行计划及共享发送额度，使用发送模块相同的占额状态集合|
|`GET /api/accounts/{aid}/contact-summary`|只读|按 `kind` 和 `listed` 返回通讯录或客户分类数量|
|`POST /api/accounts/{aid}/contacts/organize`|运营|一次事务校验账号、类型和整批记录，修改分组与标签。SQLite 使用即时写事务，PostgreSQL 锁定相关行|
|`GET /api/accounts/{aid}/conversations`|只读|按会话聚合最后一条消息与未读数。`before` 为上一页末项消息 ID，使用聚合后的最大 ID 翻页|
|`GET /api/accounts/{aid}/conversations/{kind}/{target}`|只读|取历史消息，`before` 向前翻页。返回接收消息上界、个人已读位置和人工发送限制|
|`POST /api/accounts/{aid}/conversations/{kind}/{target}/read`|本人|仅接受属于此账号及会话的入站消息 ID。使用带条件的冲突更新，避免过期终端回退阅读进度|
|`GET /api/stats`|只读|`aid` 可选。`days` 取 1 至 90，`end` 为北京日期且不晚于今天。`compare=true` 同时读取等长前期。目录和在线指标为当前值|
|`GET /api/runs`|只读|按账号、任务、类型、状态和时间区间过滤。支持从日期明细回查|
|`GET /api/schedule/week`|只读|`aid`、`kind=send/flow`、`week=0..4`。每个日期取每条计划首个可执行时刻，复用调度器时间计算，不持有任务执行权|
|`POST /api/schedule/preview`|运营|排期预览保留原下次执行字段，补充未来最多五次执行时间|
|`GET /api/flows/presets/{preset}`|管理员|依固定名单加载打包在 `examples` 目录中的三份模板，校验后作为草稿返回|
|`POST /api/flows/validate`|管理员|校验工作流定义，不发布、不执行节点|
|`POST /api/accounts/{aid}/ai/inspect`|管理员|对已保存配置执行本地敏感词、知识和网站操作匹配|
|`POST /api/accounts/{aid}/ai/test`|管理员|真实模型试答，仅使用本次请求附带的受限试答历史，不写入实际消息表|

`initialize_schema()` 为旧库补建 `ix_conversation_id` 与 `ix_contacts_joined`。会话按账号、类型、目标和消息 ID 建索引。`app/conversations.py` 只返回消息中的公开业务字段，发送仍通过 `app/delivery.py` 复核授权与限额。前端收到实时变化后重新查询，已读进度和草稿不随 WebSocket 广播。
