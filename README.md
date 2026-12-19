<p align="center">
  <img src="web/public/mark.svg" width="56" height="56" alt="财宝">
</p>

<h1 align="center">财宝 QQ 机器人</h1>

<p align="center">
  <strong>多账号管理 · 群好友管理 · 定时群发 · AI 客服</strong>
</p>

[![AI 会员开通与充值 · www.aizc.club · 查看套餐](docs/images/aizc-membership.png)](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)

> **[www.aizc.club](https://www.aizc.club/)** · **[AI 会员充值入口](https://www.aizc.club/products?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)**<br>
> [ChatGPT Plus 充值](https://www.aizc.club/products/chatgpt-plus-cdk?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Claude Pro 订阅](https://www.aizc.club/products/claude-pro?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Gemini 充值](https://www.aizc.club/categories/gemini-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao) · [Codex 点数](https://www.aizc.club/categories/codex-direct?utm_source=github&utm_medium=readme&utm_campaign=yunqiao)<br>
> 财宝开源免费。会员服务由维护方提供，按需选购。模型 API 单独计费。

<p align="center">
  <a href="https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0-windows-x64.zip"><strong>Windows x64 下载</strong></a> · <a href="https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0.zip"><strong>通用 / 服务器版下载</strong></a> · <a href="docs/windows.md">Windows 扫码</a> · <a href="docs/server-qq.md">服务器扫码</a> · <a href="docs/deployment.md">部署文档</a> · <a href="docs/guide.md">操作手册</a> · <a href="docs/images/caibao-share.png">功能海报</a>
</p>

**1.5.0　Windows 个人 QQ 扫码**　双击 **启动财宝.cmd**，首次核对来源后确认自动安装。支持 **QQ 9.9.38 + NapCat 4.20.0** 和小鲸鱼同版 **QQ 9.9.31 + NapCat 4.18.42** 一键切换，也能生成个人离线整合包。公开下载包不含 QQ 与 NapCat 程序。NapCat 许可限制商用，详见[组件来源与授权范围](docs/qq-components.md)。

## 功能清单

### 01　个人 QQ 扫码登录与多账号管理

- **Windows 本机扫码**　自动准备个人 QQ 客户端组件，支持复用已有安装，独立管理 1 至 3 个账号的进程、端口、密钥和登录目录。关闭浏览器后保持连接，关闭电脑则离线。
- **组件管理**　固定版本下载、SHA-256 校验、本机安装、切换与回退。离线打包仅收录已核对的程序，排除账号会话、数据库、插件和个人配置。
- **服务器扫码登录**　手机 QQ 扫码并确认，首次自动接入。登录窗口无需填写 QQ 号、令牌或连接地址。支持刷新二维码、识别已登录账号和设备验证。
- **服务器在线与恢复**　关闭浏览器后 QQ 可继续在线。支持独立保存登录状态、重启后尝试恢复、原设备账号迁移。设备验证由 QQ 决定。
- 自动生成独立通信令牌、配置反向连接、回读设置并核验在线状态。仅支持个人 QQ，无官方机器人登录入口。
- 多账号接入与切换，头像、昵称、QQ 号、账号别名、协议端版本、在线状态与最近检查时间。
- 每个账号独立设置好友规则、群规则、消息限额、任务和 AI 参数。
- 启用或停止接入、重新连接、异常提醒、接口返回码和响应耗时。支持选择多个 NapCat 实例。

### 02　好友管理

- 好友列表同步，按 QQ 号、昵称、标签和来源搜索，分组、备注和互动历史。
- 好友申请人工审核、验证信息关键词匹配、符合条件的申请自动通过。
- 自定义欢迎语、新好友首条私聊回复、联系授权、拒绝联系与退订记录。

### 03　群组管理

- 已加入群列表、群头像、群名、群号、成员数、分组、标签与群号收藏。
- 有权限的群成员查询，按 QQ 号、昵称、群名片和好友关系筛选。
- 群好友申请登记、验证信息复制、进度跟踪。好友关系由新增好友通知或同步名单核验，主动申请在 QQ 客户端提交。
- 入群申请人工审核、管理员关键词审批、入群欢迎语、邀请记录与群自动化权限。

### 04　实时消息

- 好友私聊、群聊、群内定向 @，消息实时更新、暂停刷新与历史记录。
- 按号码、关键词、来源、会话和状态筛选，发送回执、消息编号和失败详情。
- 人工回复、客服接管和处理结果登记。人工接管期间暂停对应会话的自动回复。

### 05　消息模板

- 纯文本、图片、图文组合、网站链接、商品介绍和活动通知六类模板。
- 模板新建、编辑、搜索、类型筛选、预览和删除。已排期任务保留原消息内容。
- PNG、JPEG、WebP、GIF 图片，浏览器本地压缩与发送前预览。单条消息最多 4,000 字，单张图片上限 2 MiB。

### 06　定时任务

- 已授权的好友和群聊可混选，支持分组、标签和客户阶段筛选、跨页选择、排除项统计。单个群发任务最多 100 个对象。
- 立即、指定时间、每天、每周、每月、五段式 Cron，支持下次执行时间预览。
- 任务编辑、复制、暂停、恢复和取消。批量任务暂停时保留剩余进度。
- 逐个对象的发送结果、失败原因、授权复核、退订过滤、频率限制、重复消息拦截与连续失败自动暂停。

### 07　自动化工作流

- 可视化画布、节点拖放与连线、条件分支、变量引用、JSON 导入导出、逐节点执行记录。
- 7 类触发器包括好友申请、好友消息、群消息、关键词、新成员入群、定时计划和网站 Webhook。
- 9 类动作包括文字回复、图片发送、添加标签、AI 回复、商品查询、网站 API、创建跟进、通知管理员和人工审批。
- 每条流程支持 2 至 40 个节点、最多 80 条连线。审批状态持久化，支持审批后继续执行。

### 08　AI 智能客服

- OpenAI 兼容接口。内置 OpenAI、Gemini、DeepSeek、Grok、Claude 的配置选项，支持自定义 API 地址和模型名称。
- 账号独立人设、系统提示词、回复开关与敏感词。上下文可设为 0 至 32 条历史消息，按账号、会话和群内发言人隔离。
- 私聊、群内 @、已授权群消息和工作流触发策略，支持客服试答、敏感词转人工和模型异常处理。

### 09　知识库

- 知识条目新增、编辑、分类、启停与删除，支持账号专属和多账号共享。
- 中英文关键词检索、命中测试、标题和分类优先匹配。每次 AI 回复最多检索 4 条启用资料。

### 10　客户管理

- 客户来源、分组、备注、咨询历史、跟进记录、到期提醒与处理结果。
- 线索、有意向、跟进中、已成交、未转化五个阶段。每位客户最多 32 个标签。
- 联系状态、授权范围、授权时间和授权依据。CSV 导入导出，单次导入最多 5,000 行。

### 11　网站接口

- 商品、价格、库存和订单状态查询适配器，咨询提交、自定义 API 和接口测试。业务数据依赖网站方提供的接口。
- 订单完成、工单更新、咨询、活动和自定义事件回调。
- HMAC-SHA256 签名校验、时间戳校验、按账号与事件 ID 去重。

### 12　运营概览

- 在线 QQ 数、好友总数、群组总数、今日新增好友、今日咨询人数。
- 今日发送量、AI 回复次数、任务成功率与失败率、客户转化趋势。
- 数据库状态、实时连接、调度器状态、运行中的任务与到期跟进。
- 群发、添加群好友和新建任务快捷入口，消息与客户趋势切换、图例筛选和逐日明细。

### 13　数据统计

- 按账号或全部账号汇总，支持近 7、14、30、90 天统计。
- 新增好友、去重咨询人数、发送量、AI 回复量、任务结果、客户转化率与成交趋势。

### 14　系统日志

- 账号连接记录、管理操作审计、异常信息、操作者与事件时间。
- 自动刷新，按账号、模块、级别、操作者和关键词筛选。

### 15　系统设置

- 管理员、运营人员、只读成员三级角色，登录认证、成员启停、修改密码、登录设备管理与远程退出。
- API Key、协议令牌与签名密钥加密存储。SQLite 支持手动备份和每日自动备份，保留最近 14 份。
- 海湾蓝、暮紫、松绿三套配色，均支持浅色和深色。可折叠侧栏、快捷搜索、iPhone 触控导航。

## 管理后台

[深色模式](docs/images/overview-dark.png) · [手机概览](docs/images/phone-overview.png) · [登录界面](docs/images/setup.png) · [配色对照](docs/images/themes.png)

![财宝 QQ 运营中心 · 海湾蓝](docs/images/overview.png)

截图来自隔离联调环境。首次安装无预置账号、客户或任务。

## 平台与接口

|项目|支持范围|
|---|---|
|操作端|Windows Edge、Chrome，iPhone Safari、主屏幕入口|
|服务端|Windows 10 / 11 x64 运行包内置 Python。通用版支持 Windows、Linux、Docker Compose，原生部署需 Python 3.11+|
|前后端|Vue 3、TypeScript、Element Plus、FastAPI、WebSocket、APScheduler|
|数据库|SQLite，支持 PostgreSQL|
|QQ 协议|Windows 本机扫码支持自动安装或导入获许可的 NapCat Windows Node 组件。服务器扫码版需由部署人员提供获许可的本地 NapCat-Docker 镜像。外接版支持现有的 NapCatQQ 与电脑 QQ。扫码需兼容 WebUI，消息连接仅接受 NapCat.Onebot v11。第三方许可限制见[接口核实](docs/research.md)|
|联系权限|人工消息、定时通知、工作流回复、欢迎语和 AI 回复分别授权。群内定向 @ 同时校验群和成员权限|
|项目许可|[MIT](LICENSE) · [第三方依赖声明](docs/THIRD-PARTY-NOTICES.txt)|

## 下载与文档

|财宝 1.5.0|下载|文件校验|说明|
|---|---|---|---|
|Windows 10 / 11 x64 本机运行|[Windows 版 ZIP](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0-windows-x64.zip)|[SHA-256](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0-windows-x64.zip.sha256)|[本机扫码与升级](docs/windows.md)|
|Linux、Docker 或自行安装依赖|[通用版 ZIP](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0.zip)|[SHA-256](https://raw.githubusercontent.com/x86begin-c/yunqiao-qq/downloads/v1.5.0/caibao-1.5.0.zip.sha256)|[服务器扫码与升级](docs/server-qq.md)|

[版本说明](https://github.com/x86begin-c/yunqiao-qq/releases/tag/v1.5.0)

[Windows 本机版](docs/windows.md) · [版本与组件校验](docs/qq-components.md) · [部署与备份](docs/deployment.md) · [个人 QQ 扫码](docs/guide.md#个人-qq-扫码登录) · [Windows 与 iPhone](docs/devices.md) · [操作手册](docs/guide.md) · [工作流与网站接口](docs/integrations.md) · [QQ 协议支持范围](docs/research.md)

[架构与数据结构](docs/architecture.md) · [开发与测试](docs/testing.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md)

财宝为独立开源项目，与腾讯及各模型服务商无官方隶属关系。
