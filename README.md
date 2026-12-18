<p align="center">
  <img src="web/public/mark.svg" width="72" height="72" alt="云桥">
</p>

<h1 align="center">云桥 · QQ 运营中心</h1>

<p align="center">
  在 Windows 和 iPhone 上管理 QQ 客户、群组、消息任务与 AI 客服。<br>
  Vue 3 · FastAPI · OneBot 11 · Docker Compose
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/241a921d7b3c361f1f81b42981a8218633f6ef5b/v1.0.0/yunqiao-1.0.0.zip"><strong>下载运行包 1.0.0</strong></a> · <a href="#一键启动">快速部署</a> · <a href="docs/devices.md">电脑与手机</a> · <a href="docs/guide.md">运营手册</a> · <a href="docs/integrations.md">工作流示例</a> · <a href="LICENSE">MIT 许可</a>
</p>

> **AI 会员开通与充值 · [www.aizc.club](https://www.aizc.club/)**<br>
> 想续订 AI 会员或补充 Codex 点数？前往 [财宝 AI 资讯，查看套餐并充值](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)。<br>
> [ChatGPT Plus 充值](https://www.aizc.club/products/chatgpt-plus-cdk?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Claude Pro 订阅](https://www.aizc.club/products/claude-pro?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Gemini 充值](https://www.aizc.club/categories/gemini-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Codex 点数](https://www.aizc.club/categories/codex-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)<br>
> 这是项目维护方提供的可选付费服务，请在购买前核对套餐和使用条件。云桥可以免费自托管。AI 客服需单独配置模型 API，会员订阅和 API 计费相互独立。

![云桥桌面端运营概览，显示未接入账号时的实际页面](docs/images/overview.png)

## 可以做什么

- **多账号管理**　按 QQ 账号切换好友、群组、消息记录、工作流和客服配置。电脑与手机共用一套数据，支持远程撤销其他设备的登录。
- **客户跟进**　从可见的群成员发起添加跟进，在 QQ 中提交申请。通过通知或名单核验好友关系后，按对方的许可私聊。
- **分组群发**　面向已授权的好友和群聊发送文字、图片、链接和活动通知。可定时执行，逐项记录回执，检查退订、限额与重复内容。
- **可视化工作流**　组合关键词、条件分支、商品查询、人工审批和跟进提醒。可导入[站内审批示例](examples/review-reminder.json)，不必先发送 QQ 消息。
- **AI 客服与知识库**　按账号设置 OpenAI 兼容模型、人设和多轮上下文，敏感问题转人工。支持网站签名回调以及自定义商品和订单适配器。

**接入说明**　后台可以独立运行，初装没有预设客户、联系人或任务。收发 QQ 需要自行准备合法可用的 NapCatQQ 或兼容 OneBot 11 的协议端。扫码在协议端完成。主动添加好友、邀请客户入群和主动申请加群需在 QQ 客户端操作。请遵守平台规则并尊重拒绝与退订。详见[协议和许可核对记录](docs/research.md)。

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
