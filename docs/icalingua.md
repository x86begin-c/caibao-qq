# Icalingua++ 个人 QQ 接入

[返回财宝](../README.md) · [Windows 运行包](windows.md) · [NapCat 服务器版](server-qq.md) · [账号与联系授权](guide.md)

财宝 1.7.0 增加了 Icalingua++ 使用的 OICQ 客户端库。登录的是本人的个人 QQ。Windows 可直接运行，Linux 可随控制台部署。原有 NapCat 账号和任务按原配置保留。

|选择|Icalingua++|NapCat|
|---|---|---|
|首次登录|手机 QQ 扫码，Windows 本机另支持账号密码|托管模式用手机 QQ 扫码，外接模式首次配对需 WebUI 授权|
|运行环境|财宝托管独立 Node.js 进程，无需装桌面 QQ 或 NapCat|QQ 客户端和适配的 NapCat 组件|
|批量选择群友、导入群号、预检、核验|支持|支持|
|按号搜索、群内搜索|支持，按号添加无需同群|支持，取决于 QQ 返回的可见资料|
|主动加好友|核对名单后确认提交，支持按号搜索和批量选择群友|使用 [Linux 升级工具托管的 NapCat](server-qq.md#直接提交好友申请) 可在财宝单条或批量提交、核对外发记录。Windows 本机 NapCat 和普通外接连接仍需在 QQ 提交|
|申请本人入群|核对群号和验证消息后批量提交，不能预读陌生群提问|Windows 内置启动器管理的 QQ 可核对群名和问题后提交，服务器需支持对应扩展|
|审核收到的申请、消息和同步|由本机进程转接|OneBot 11 通用反向 WebSocket|

## 启动

**Windows 10 / 11 x64**　下载 Windows 运行包，校验后完整解压，双击 **启动财宝-Icalingua++.cmd**。启动时跳过桌面 QQ 和 NapCat，之后可在网页点 **用 NapCat 扫码** 启用本机配对。第一次运行用窗口里的一次性初始化码创建管理员。保持窗口打开。要同时使用其他账号的托管 NapCat，请关掉当前启动窗口后用 **启动财宝.cmd**，两种入口共用同一份财宝数据。不要同时启动两份后台。

**Linux Docker**　新建通用版时运行 `sh start.sh`。镜像在构建时从锁文件安装 Node 依赖，无需另配 NapCat 镜像。初次运行需联网。服务默认监听 `127.0.0.1:3000`，远程访问请用 [SSH 隧道或私有 HTTPS](devices.md)。

已有部署请保留原启动方式。通过 `sh start.sh qq` 部署的实例沿用原命令和位置数。使用 Linux 升级工具的实例请保留[附加 Compose 配置](server-qq.md#检查与回退)。添加其他 QQ 的 Icalingua++ 账号时，直接在网页操作即可，无需重建服务。

**源码与 Linux 原生**　准备 Python 3.11+、Node.js 22.12+ 和 npm。`sh start.sh native` 或 `python scripts/start.py` 会按锁文件安装依赖。已有 Python 环境自行启动时，先从项目根目录运行以下命令。

```sh
npm ci --prefix bridge --ignore-scripts
node bridge/worker.cjs --check
```

自检只加载依赖，输出 Node 和协议库版本。Windows 运行包使用 `start-windows.cmd --check`。如果运行包缺文件，请重新解压完整 ZIP。GitHub 自动生成的源码包不含预编译的运行环境。

## 扫码与协议切换

1. 管理员进入 **QQ 账号管理 → Icalingua++ 登录**，填写自己的 QQ 号，点 **获取登录二维码**。上游 [createClient](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/index.js#L31-L36) 在生成二维码前需要号码。已有账号可从卡片发起重新扫码，号码自动带入。无需提供 QQ 密码、OneBot 令牌或网络地址。
2. 建议先在电脑浏览器显示二维码，用同一账号的手机 QQ 扫描，核对登录设备后确认。完成后可用 iPhone Safari 管理。二维码仅在发起扫码的管理员会话中可见，约两分钟后失效。避免转发二维码、拍屏发给他人或在公用设备登录。
3. 只有客户端报告在线、账号和版本核对成功后才会建立连接。首次连接自动同步好友、群组。进入 **连接日志** 查看结果。QQ 可能要求同一网络、设备验证或限制第三方登录，按官方客户端提示核实，遇到阻拦请停止尝试。
4. 运行主机保持在线即可关闭浏览器。重启后台会尝试恢复已启用的账号。若本地会话失效，在对应账号卡片重新扫码。**停止接入** 会断开财宝连接并保留资料。彻底撤销设备授权请在手机 QQ 的登录设备管理中操作。

**同一 QQ 只使用一种接入方式。** 切换前先停止该账号，退出原客户端，核对将要登录的号码。在账号卡片点 **切至 Icalingua++** 或 **切至 NapCat**，按提示确认。切换到 NapCat 需有可用的兼容实例。成功后保留财宝账号 ID、联系人、跟进、申请记录、去重设置和任务。此前停用的账号将重新启用，请先核对待执行任务。旧反向连接令牌失效，切回 NapCat 后本地 Icalingua++ 登录资料会移除。只会更新能核对原实例、地址、名称及旧令牌的财宝连接，遇到第三方配置冲突时停止。不同 QQ 可分别使用不同协议。

## Windows 本机密码登录

财宝 1.8.2 支持在 **Windows 10 / 11 x64 本机**通过 Icalingua++ 登录个人 QQ。密码方式不需要先取登录二维码。QQ 仍可能另外要求使用手机验证设备。建议优先扫码，在自己控制的电脑上按需使用密码方式。

|首次选择登录方式|取码失败后沿用当前 QQ 号|
|---|---|
|[![Windows 本机密码入口](images/ica-password-form.png)](images/ica-password-form.png)|[![三项检查正常时的取码失败提示](images/ica-password-option.png)](images/ica-password-option.png)|

界面截图来自隔离测试环境，示例号码没有用于登录。

1. 双击 **启动财宝-Icalingua++.cmd**，用启动窗口打开的本机地址进入管理员后台。正在使用 **启动财宝.cmd** 的用户也能从同一后台进入。
2. 在 **QQ 账号管理 → Icalingua++ 登录** 选 **账号密码**，填本人的 QQ 号，点 **打开本机密码窗口**。若刚遇到 `ICA-NO-IMAGE`，直接点 **用账号密码登录**。如需切换协议，请先核对账号并明确确认。
3. 在电脑的 **财宝 · Icalingua++ 本机登录** 窗口核对 QQ 号，输入本人的 QQ 密码，点 **登录 QQ**。窗口在两分钟后关闭。若被浏览器遮住，按 `Alt + Tab` 切换。没有主动发起登录、显示的号码不对或来源不明时请取消。网页、反馈群及客服均不应索要 QQ 密码。
4. 若页面显示 **QQ 需要验证这台电脑**，请用对应的手机 QQ 扫码，核对设备并完成验证后，点 **已验证，继续登录**。只有 QQ 确认在线并核对身份成功后才会接入。点击继续本身不会将账号标为在线。
5. 登录过程中请保持网页打开。取消、错误、超时或中途失去管理会话时，未完成的登录会终止。已有账号在新连接核验成功前保留旧绑定。成功后由协议组件保存登录会话，重启会尝试恢复，无需另存密码。

**适用范围**　入口只对 Windows 桌面启动器提供的本地地址 `http://127.0.0.1:端口` 和管理员会话开放。使用 iPhone、Linux、Docker 或反向代理时请用扫码，或先在这台 Windows 电脑上登录再用手机管理。不要把后台转发到不可信网络。普通桌面软件无法保护已受恶意程序控制的电脑。

**未通过验证**　账号或密码错误时先核对号码。提示账号保护、滑块、需要额外验证、版本过旧或无法识别的设备验证地址时，停止尝试并在官方 QQ 检查账号状态。财宝不会代做验证、向外部服务提交验证资料或自动重试密码。

## 取码失败

没有收到二维码时，先看弹窗中的故障代码。点 **检查登录环境** 可检测运行财宝的设备。Windows 解压包支持在原窗口点 **用 NapCat 扫码**，启动器负责安装、启动和本机配对，首次安装需在 Windows 上确认来源及许可。切到内置 NapCat 后，可继续在财宝批量申请入群。主动加好友仍需在 QQ 内提交。

|弹窗代码|处理方法|
|---|---|
|`ICA-NETWORK-TIMEOUT`、`ICA-NETWORK`|检查电脑联网及防火墙的出站规则。默认地址检查只测试建立连接。无需开放任何入站端口。|
|`ICA-DNS`|确认运行财宝的电脑能解析 QQ 域名，检查网络和 DNS 设置。|
|`ICA-STORAGE`、`ICA-DISK-FULL`|检查数据盘空间、写入权限及安全软件拦截记录。在可写的短路径完整解压，保留既有数据与密钥。|
|`ICA-NO-IMAGE`|本次响应未提供可用图片，即使三项本机检查全通过仍可能出现。Windows 本机可点 **用账号密码登录**，也可选 **用 NapCat 扫码**。|
|`ICA-QR-ERROR`、`ICA-IMAGE-INVALID`|协议组件未能读取可用的图片。核对最新运行包并检查登录环境。|
|`ICA-VERSION`、`ICA-RUNTIME`|核对安装包完整性。Windows 在解压目录运行 `start-windows.cmd --check`，源码安装核对 Node.js 和依赖。|
|`ICA-PROTOCOL`、`ICA-VERIFY`|停止尝试，按 QQ 提示在官方客户端完成安全验证。不要把账号资料交给第三方代验证。|
|`ICA-MISMATCH`、`ICA-EXPIRED`|核对填写的 QQ 号、手机当前账号和二维码剩余时间，重新取码。|

只有手动发起的新扫码在**显示首张二维码前**遇到网络中断、解析失败或等候超时，财宝才会在结束原进程后使用 SDK 内置默认地址再试一次。已经明确用了默认地址、已收到图片、要求验证、拒绝下码或后台恢复连接时，不会自动反复取码。不会自动改用其他协议或重发申请。

检查功能使用独立临时目录验证写入和删除，并从运行财宝的设备向 SDK 默认地址 `msfwifi.3g.qq.com:8080` 发起一次 TCP 连接，不发送 QQ 账号或登录请求。默认地址与 SDK 自动分配的地址可能不同。检查通过不代表 QQ 一定允许登录。点击 **复制结果（不含账号）** 可分享故障代码、连接方式和检查结论。不要发二维码、设备文件、初始化码或原始日志。

## 群友和群申请

|操作|步骤|
|---|---|
|按号查找|进入 **申请中心 → 添加好友 → 按 QQ 号搜索**，输入号码并点 **搜索并核对**。无需同群。按号提交前再次核对好友名单和目标身份。|
|选群友|切到已在线的 Icalingua++ 账号，进入 **申请中心 → 添加好友 → 批量添加好友**，选已加入的群，只勾选同意接收申请的成员。支持搜索、排除群主和管理员、跨页全选和只看已选。仅提供群内等级时，启用最低 QQ 等级会排除所有等级未知的成员。|
|申请入群|进入 **申请中心 → 申请加群 → 批量申请加群**，粘贴群号，或导入 UTF-8 单列 CSV / TXT。请先核实群规则和入群条件。|
|核对名单|填写验证语，点 **预检名单**。按号查询和导入群号每次最多 100 项。检查成员身份、重复号码、本人、已有关系、拒绝联系、退订和未结束的申请。验证语替换后最多 100 字且最多 255 个 UTF-8 字节。|
|提交|点 **仅保存** 只生成待提交记录。点 **继续提交** 会先登记，再打开确认窗口。也可从待提交列表勾选，点 **提交所选**。核对发起账号、对象、来源群和逐条验证语，勾选确认后再点 **确认提交**。|
|核验|在申请中心查看进度。好友新增通知、本人入群通知或同步后的实际名单可确认关系。对方未同意前不能由申请记录进入私聊，确认好友后仍需单独登记联系许可。|

|群友申请确认|入群申请确认|
|---|---|
|[![手机端群友申请确认](images/ica-friends.png)](images/ica-friends.png)|[![手机端入群申请确认](images/ica-groups.png)](images/ica-groups.png)|

上图取自隔离的浏览器测试环境，号码和名称仅用于验证界面，无真实申请。

**执行与核验**　程序按账号逐条提交。入群和好友申请确认后均在后台执行，好友申请可设固定或随机间隔，见[添加任务与待答题](guide.md#添加任务与待答题)。遇到拒绝、回执不明、断线或操作员停止时，后续条目保留为待提交，不会后台补发。已发出的申请无法从财宝撤回。QQ 的限制和验证规则仍然有效。

|显示状态|可核验的事实|
|---|---|
|待提交|只保存了申请对象与验证语。|
|待验证|协议端已受理，或操作者登记了在 QQ 内的提交。仍需等待对方或群管理员处理。|
|待核实|未取得完整回执、发送期间断线，或托管 NapCat 未查到本次外发记录。先核对发起账号的 QQ，再同步名单。财宝不会自动重发。|
|提交失败|协议明确拒绝或未执行，记录具体原因。涉及问答、权限和设备验证时，请按 QQ 官方流程处理。|
|已核验|实际关系通知或同步名单已确认。添加好友、允许私聊和同意群发分别管理。|

## 运行和接口边界

- Windows 本机密码登录使用原协议库的 [Client.login](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/index.d.ts#L1699-L1706) 及 [NT 设备验证事件](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/ntlogin/index.js#L643-L668)，参考 Icalingua++ [显示设备验证](https://github.com/Icalingua-plus-plus/Icalingua-plus-plus/blob/1c86a9fca9a29f1d0be1443ac2f9982951b6d66a/icalingua/src/renderer/views/LoginView.vue#L156-L164)及[手动继续](https://github.com/Icalingua-plus-plus/Icalingua-plus-plus/blob/1c86a9fca9a29f1d0be1443ac2f9982951b6d66a/icalingua/src/renderer/views/LoginView.vue#L576-L583)的交互。只处理受信任的 `https://ti.qq.com/safe/` 路径下带 `is_nt=1` 的设备验证事件，使用本地 `qrcode-terminal` 和 `pngjs` 生成图片。二维码同样包含敏感验证内容，不要截图外传。
- 密码框由单独的 Windows 进程创建，按 SDK 接口生成 16 字节登录摘要，经专用匿名管道仅交给该账号的协议进程。该摘要具有凭证效力。网页、管理 API、命令行、日志和数据库均不接收密码或其摘要。关闭窗口、登录完成或失败时释放临时凭据。请妥善保护本机账户和登录会话文件。
- 使用未修改的 [oicq-icalingua-plus-plus 1.26.34](https://www.npmjs.com/package/oicq-icalingua-plus-plus/v/1.26.34)，采用 [MPL 2.0](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/LICENSE)。[对应源代码](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/tree/47f294be99d58ea46fc57eb516c309bcea6e7290) 和 [原始 npm 包](https://registry.npmjs.org/oicq-icalingua-plus-plus/-/oicq-icalingua-plus-plus-1.26.34.tgz) 可单独获取。Windows 包保留库源码和许可，Node 许可见 `runtime/Node-LICENSE.txt`。财宝的 MIT 授权只覆盖自有代码。
- 财宝 1.8.0 在 `bridge/package.json` 中用 npm `overrides` 固定该 SDK 的三个间接依赖。Axios 为 1.22.0，probe-image-size 为 7.5.0，ws 为 7.5.16。安装时遵守 `bridge/package-lock.json`，不要直接复制旧版 `node_modules`。可用 `npm test --prefix bridge` 验证实际解析到的版本、图像解析和离线协议功能。
- 按上游 [扫码示例](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/README.md#L38-L47) 和 [客户端接口](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/lib/client.js#L601-L616) 接入。主动申请使用 `addFriend(group_id, user_id, comment)` 和 `addGroup(group_id, comment)`。上游[类型说明](https://github.com/Icalingua-plus-plus/oicq-icalingua-plus-plus/blob/47f294be99d58ea46fc57eb516c309bcea6e7290/index.d.ts#L1839-L1842) 明示加群接口有风控。具体扫码、送达和通过情况以 QQ 实际返回与名单为准。请遵守平台约定，不要向无意愿的账号发送申请。
- FastAPI 通过本机标准输入输出与每个账号的独立进程通信。外部 OneBot 连接仍限 NapCat.Onebot v11，无法调用本地扩展动作。登录资料存于 `DATA_DIR/icalingua/` 的独立目录，由协议库维护。服务器限制文件读取权限，建议使用加密磁盘。SQLite 备份只包含数据库，请单独妥善保管主密钥。恢复到其他主机可重新扫码。不要公开数据目录、设备文件、令牌、初始化码或二维码。
- Icalingua++ 接入通过离线 SDK、自建本地协议测试进程和隔离数据库验证。真实扫码及申请送达需独立验收。正式启用前先让一位已同意的测试成员和一个自管测试群核实接收、审批和名单刷新。
