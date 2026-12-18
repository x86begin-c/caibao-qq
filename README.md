<p align="center">
  <img src="web/public/mark.svg" width="68" height="68" alt="云桥">
</p>

<h1 align="center">云桥 QQ 机器人</h1>

<p align="center">
  <strong>面向社群与会员业务的 AI 私域增长中台</strong><br>
  打通 QQ 多账号矩阵、知识库客服与社交 CRM，让每次咨询都有下一步。
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/241a921d7b3c361f1f81b42981a8218633f6ef5b/v1.0.0/yunqiao-1.0.0.zip"><strong>下载运行包 1.0.0</strong></a> · <a href="#一键启动">快速部署</a> · <a href="examples/renewal-followup.json">续费模板</a> · <a href="docs/guide.md">运营手册</a>
</p>

> **AI 会员开通与充值 · [www.aizc.club](https://www.aizc.club/)**<br>
> [ChatGPT Plus 充值](https://www.aizc.club/products/chatgpt-plus-cdk?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Claude Pro 订阅](https://www.aizc.club/products/claude-pro?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Gemini 充值](https://www.aizc.club/categories/gemini-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Codex 点数](https://www.aizc.club/categories/codex-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)<br>
> [财宝 AI 资讯 · 查看全部套餐 →](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)<br>
> 会员服务由项目维护方提供，按需选购。云桥可免费自托管，AI 客服所用的模型 API 单独计费。

## 群里问续费，两小时后谁来跟？

假设下午两点，群友问了一句「会员怎么续费？」两小时后，群消息已经刷过几百条，这条咨询仍在运营人员的待办里。用云桥的可视化工作流，四个节点就能跑通这套续费 SOP。

|节点|运营动作|
|---|---|
|识别|好友私聊或已授权的群里出现「怎么续费」「续费入口」等关键词，触发流程。|
|打标|给发言人的 CRM 档案打上「续费咨询」标签，后续可按标签筛选。|
|排期|创建与该客户关联的待办，设置两小时后到期。仍待处理时，在线后台会提醒运营人员。|
|通知|立即通知后台管理员。运营人员查看原会话、按许可跟进，并在待办中记录处理结果。|

**[查看续费跟进模板](examples/renewal-followup.json)** · [工作流配置指南](docs/integrations.md) · [下载产品海报](docs/images/yunqiao-share.png)

在模板页点 **Download raw file**，进入 **自动化工作流 → 导入**，核对关键词和跟进时间后保存。保存即启用，群内使用需开启该群的自动化权限。这个示例只创建内部记录和提醒，模板本身不会发送 QQ 消息，匹配后也会跳过默认 AI 回复。请先用自己的测试账号试跑。

## 一套后台，串起社群获客、服务与转化

**7 类事件触发 · 9 类动作节点 · 6 种调度方式 · 5 个客户阶段**

- **多账号矩阵运营**　为不同 QQ 分别配置客服人设、群规则与任务。电脑编排工作流，iPhone 处理审批，实时同步消息和执行状态。
- **群好友跟进与社交 CRM**　从可见群成员登记添加意向，在 QQ 客户端发起申请。后台核验好友关系，保留来源、标签与互动历史，用线索、意向、跟进、成交和未转化五个阶段复盘客户进展。
- **分层群发**　按标签、分组和客户阶段筛选，混选已授权的好友与群。单任务最多 100 个对象，支持图文、活动和商品模板。发送前复核授权与退订状态，发送后逐项查看回执。
- **AI 知识库客服**　通过检索增强生成（RAG），把商品资料、售后规则和相关对话交给模型。每个账号独立设置回复策略，退款、投诉等敏感咨询可转人工。支持 OpenAI 兼容接口。
- **事件驱动的 SOP 编排**　用关键词、入群事件、定时计划或签名 Webhook 触发流程。通过条件分支串联商品查询、人工审批与跟进提醒。审批通过后从下一节点继续。
- **转化分析与执行追踪**　对照咨询人数、AI 回复量、任务成功率和成交趋势，逐层查看工作流节点与发送记录。异常任务可自动暂停，回执不明时留待人工核实。

![云桥桌面端运营概览，显示未接入账号时的实际页面](docs/images/overview.png)

**技术架构**　Vue 3 + FastAPI，使用 WebSocket 同步事件，以 APScheduler 调度任务。默认使用 SQLite，可选 PostgreSQL，支持 Docker Compose 私有化部署。[架构与数据模型](docs/architecture.md)

**接入说明**　后台可独立启动。收发 QQ 需要自备合法可用的 NapCatQQ 或兼容 OneBot 11 的协议端，扫码在协议端完成。主动加好友、邀请客户入群和主动申请加群需在 QQ 客户端操作。私聊、群发和 AI 回复按用途分别取得授权，商品与订单查询需接入网站接口。[协议与许可核对记录](docs/research.md)

## Windows 和 iPhone

在一台电脑或服务器部署一次。Windows 用 Edge 或 Chrome，iPhone 用 Safari。两台设备登录同一后台，消息、审批和任务状态实时同步。电脑进入 **系统设置 → 电脑和 iPhone**，用手机扫描访问码登录，再点 **分享 → 添加到主屏幕**。可在 **登录设备** 撤销另一个设备的登录。

手机需要能访问的 HTTPS 地址。电脑本机的 `127.0.0.1` 在手机上会指向手机自己。[查看双端图文操作步骤和私有网络示例](docs/devices.md)

## 一键启动

**[下载云桥 1.0.0 运行包](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/241a921d7b3c361f1f81b42981a8218633f6ef5b/v1.0.0/yunqiao-1.0.0.zip)**（约 2 MB） · [SHA-256 校验文件](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/241a921d7b3c361f1f81b42981a8218633f6ef5b/v1.0.0/yunqiao-1.0.0.zip.sha256) · [版本说明](https://github.com/x86begin-c/yunqiao-qq/releases/tag/v1.0.0)

运行包已包含编译好的前端和完整源码。使用 GitHub 的 **Code → Download ZIP** 下载源码时，可用 Docker 构建，或按[开发说明](docs/testing.md)安装 Node.js 并编译前端。

建议使用 Docker Desktop 的 Linux 容器或 Linux Docker Engine，以及支持 `--wait` 的 Compose v2。首次构建需要访问容器镜像、npm 和 Python 包源。

- Windows 解压到可写目录，双击 **start.cmd**。
- Linux 进入项目根目录，运行 **`sh start.sh`**。
- 脚本在 Docker 服务可用时运行 Compose。若 Docker 不可用，会尝试 Python 原生版。原生版要求 Python 3.11 及以上，建议 3.12。发布包已含构建好的前端。直接使用 GitHub 源码且不使用 Docker 时，首次启动需要 Node.js 22.12+ 和 npm，建议 Node.js 24。

打开 [http://127.0.0.1:3000](http://127.0.0.1:3000)。在“创建管理员”页输入启动脚本显示的一次性初始化码，自行设置用户名和密码。密码长度为 10 至 128 位，至少包含 5 种不同字符。没有通用默认密码。初始化码用后失效。

也可以直接在项目根目录执行以下命令。

```sh
docker compose up -d --build --wait
docker compose exec console cat /app/data/setup-code
```

第二行只用于首次初始化。原生版的码位于 `data/setup-code`。**两种运行方式使用不同的数据目录**，再次启动时请选择原来的方式。备份数据库时另行保管 `master.key`，丢失密钥会导致已保存的凭据无法恢复。

## 从群成员到好友私聊

1. 在 **QQ 账号管理 → 接入账号** 填 QQ 号、独立令牌和可选的扫码登录页。保存后将反向 WebSocket 地址和同一令牌配置到协议端。登录并完成握手后，先同步好友和群组。
2. 进入 **群组管理 → 添加群好友**，也可在某个群上点 **成员**。按群名片、昵称或 QQ 搜索。对可申请的成员点 **添加好友**，复制 QQ 号和可选验证消息。在 QQ 群内点开其资料，按对方的隐私设置提交好友申请。
3. 点 **已在 QQ 提交** 记录进度。也可先存为待添加。只有收到 `friend_add` 通知或 **群好友添加记录 → 同步核验** 查到真实好友关系，记录才进入 **已处理**。确认对方同意人工私聊后点 **登记私聊许可**，进入实时消息发送。未通过、拒绝或退订时不发私信。
4. **群发** 使用独立许可。先在好友或群的 **编辑 → 联系授权** 登记依据和 **定时通知**，群另需打开 **群运营规则 → 允许群内自动化和定时发送**。在好友、群组或客户管理点 **发起群发**，或在 **定时任务** 点 **新建群发**。按分组、标签等筛选，可混选好友和群，检查对象和内容再确认。每个任务最多 100 个对象，每次发送前重新核验。详见[运营手册](docs/guide.md)。

## 文档

|文档|适用场景|
|---|---|
|[Windows 和 iPhone](docs/devices.md)|手机扫码、安装到主屏幕、双端同步、退出设备和受控 HTTPS 接入|
|[部署与运维](docs/deployment.md)|Windows、Linux、Docker、可选 PostgreSQL、反向代理、备份、恢复及密码重置|
|[运营手册](docs/guide.md)|接入、扫码、审批、群好友、私聊、群发、AI、知识库、CRM、数据口径与故障定位|
|[工作流与网站适配器](docs/integrations.md)|节点连接、条件、人工审批、aizc.club 适配器合同、签名回调和本机联调|
|[调研与授权边界](docs/research.md)|四个指定项目、OneBot 11 及模型兼容性依据|
|[架构和数据结构](docs/architecture.md)|模块、表关系、时间、幂等与故障恢复|
|[开发和验证](docs/testing.md)|安装依赖、运行测试、浏览器检查、打包和真实环境验收|
|[前端第三方许可](docs/THIRD-PARTY-NOTICES.txt)|随构建产物分发的依赖与许可声明|

## 使用前检查

- 默认仅监听本机端口。跨主机接入请设置 TLS、访问控制及代理转发。只运行一个后端 worker。
- 管理用户角色在整个实例生效。能登录的只读成员也能查看全部账号的消息和客户资料。需要组织间隔离时分别部署。
- 登录令牌、API Key 和回调密钥加密保存。消息、客户资料、日志及备份含业务明文，请限制目录和卷权限，做好磁盘加密及定期外部备份。
- 网站真实接口需由网站方提供。未配置时不会向 aizc.club 发起猜测请求。使用 AI 和外部 API 前先核对数据处理授权。
- 协议回执只能证明请求被接受。服从 QQ 平台规则和对方隐私设置，尊重拒绝与退订。先用自己的测试账号验证接入，不要将试运行任务指向真实客户。

## 参与开发

请先阅读[贡献指南](CONTRIBUTING.md)、[复测步骤](docs/testing.md)和[安全说明](SECURITY.md)。报告问题时请删除真实 QQ 号、客户资料、登录码、访问令牌和完整回调内容。

项目原创代码采用 [MIT 许可证](LICENSE)。第三方依赖遵循各自的许可证，见[前端依赖声明](docs/THIRD-PARTY-NOTICES.txt)。本项目独立开发，与腾讯及各模型服务商没有官方隶属关系。
