# Windows 个人 QQ 组件来源与验证

独立的 [Icalingua++ 接入](icalingua.md) 随包附上原始协议库源码和许可。Node.js 使用[官方 Windows x64 24.22.3](https://nodejs.org/dist/v24.22.3/SHASUMS256.txt)，打包前复核压缩包与 node.exe 的 SHA-256。下文说明可选的桌面 QQ 与 NapCat。

[财宝 Windows 版](windows.md) · [本机安装器](../scripts/windows_sources.py) · [扫码接口](research.md)

财宝 1.8.19 的公开 Windows ZIP 包含管理后台、Python、Node.js、Icalingua++ 协议库和本机安装器。QQ 与 NapCat 由电脑上的用户确认后安装，也可选择已有的获许可安装。**离线指安装不需要联网，扫码和保持在线仍需访问 QQ 服务。** 这些程序可以读取本次 QQ 会话，请只在可信电脑上使用。不要把含第三方程序的整合包、登录文件或密钥发到公开仓库。

## 版本选择

|Windows 入口|QQ 与协议组件|核对结果|
|---|---|---|
|启动财宝.cmd|已有安装优先。全新安装默认 QQ 9.9.31-49738、Node.js 22.11.0、NapCat 4.18.42|与[小鲸鱼安装器](https://github.com/HaireXe-d/HaireXe-dsh-qq-whale/blob/f861f0ed89bc4d77f8a900b19c8fa64ecd6fecf1/install.mjs#L315-L455)锁定的版本和 Windows Node 打包形式相同。小鲸鱼脚本从上游获取组件。原发布地址核对时返回 404。|
|使用新版 QQ 核心.cmd|QQ 9.9.38-55398、Node.js 22.11.0、[NapCat 4.20.0 社区 Shell](https://github.com/laowumdzz/NapCatQQ-Latest/releases/tag/v4.20.0)|2026-12-17 发布的社区 Shell，版本配置中列出这个 Windows 客户端构建号。只沿用原 Node 和两个启动文件，QQ 组件与 Shell 均独立安装。|
|切回小鲸鱼版本.cmd|4.18.42|仅切换本机程序。已登录位置、财宝数据库和原始安装仍保留，QQ 可能要求重新验证。|
|`.\start-windows.cmd --edition m`|[NapCat-M 4.18.45](https://github.com/Ming-QWQ520/NapCatQQ-M/releases/tag/v4.18.45)|独立的 Windows Node 发行包，WebUI 使用用户名与密码。只对这个已核验的本机版本启用对应认证。未放进双版本离线包。|

核对日期为 2026-12-19。版本号来自各自的社区维护者。另可用 `.\start-windows.cmd --edition community` 为 QQ 9.9.31 选择 4.20.0 核心。仓库名、版本号和摘要均不能证明发布者身份或保证账号安全。

[另一份带 QQ 9.9.38-55539 的 4.18.43 适配包](https://github.com/myxxcd/NapCat/releases/tag/NapCat)声明内部核心仍为 4.18.42，需由 AstriaX 导入，同版本只支持一个实例，且关闭了 packetBackend。其入口依赖根目录下独立的 `napcat.mjs`。财宝按标准 Windows Node 结构导入，不会自动选用该包。仅有 Shell、Docker 文件或缺少独立 QQ 数据目录能力的旧版也不能单独导入。

[WhaleLife QQ v0.31.0](https://github.com/iinukami/whalelife-plugin-qq/releases/tag/v0.31.0) 发行时间更晚，但[锁定文件](https://github.com/iinukami/whalelife-plugin-qq/blob/v0.31.0/engine.lock.json)仍指向 4.18.41，其桌面模式另需安装和登录 QQ。插件版本与协议核心版本分开计数。

## 入群组件与兼容性

Windows 1.8.4 增加 [财宝本机 QQ 启动入口](../scripts/windows-groups.mjs) 和 [私有管道](../scripts/windows_groups.py)。已核验的 Windows Node 程序仍用原始 `index.js` 启动扫码与 OneBot。启动器采用上游支持的单进程模式，每个 QQ 独立运行。群查询和提交通过同一 QQ 实例的客户端接口处理。不会复制登录态、修改原程序、改变插件准入规则或新增开放端口。

默认 4.18.42 与所核对的 4.20.0、NapCat-M 4.18.45 都限制加载第三方插件，因此 Windows 端不依赖自定义 NapCat 插件。独立导入的未知运行环境继续保留原启动入口。已登录前不能确认群服务可用性，收到明确回执才记录为已受理。客户端接口属于非公开稳定契约，版本升级可能影响兼容性。详见[接口与验证记录](research.md#好友与群申请)。

## 下载核验

安装器只获取下表固定版本，仅允许指定的 GitHub 和 NuGet HTTPS 域名，逐次核对重定向，核验字节数与 SHA-256。不会跟随 latest 自动升级。连接失败可尝试下一个相同内容的存档。校验失败立即停止，不会忽略异常或执行不匹配的文件。

从 1.8.3 起，临时文件按完整 SHA-256 命名。切换同版本来源或重启后按实际字节位置发送 HTTP Range 请求，核对响应区间、长度与内容编码。若站点返回整包，则比对已有前缀后再写入剩余内容。只有长度和 SHA-256 都正确才会改名并交给安装器。默认组件另有 60 个连续分块的摘要，每块 2 MiB，最后一块按实际长度计算。仅用它们识别旧版遗留的匿名下载，原文件保持不变。

|组件与取样来源|字节|SHA-256|
|---|---:|---|
|Windows Node 4.18.42，分别下载核对了 [XueyuanPang-Google](https://github.com/XueyuanPang-Google/NapCatQQ/releases/tag/v4.18.42)、[kongdaokeji](https://github.com/kongdaokeji/NapCatQQ/releases/tag/v4.18.42)、[juju114514](https://github.com/juju114514/napcat-mirror/releases/tag/v4.18.42) 的 `NapCat.Shell.Windows.Node.zip`，三份逐字节一致|124162399|`77397ac38d66f46383e48f08f35d5f9d37ec575c22069f62d6c600e73b4521ed`|
|laowumdzz · 4.20.0 · `NapCat.Shell.zip`|35998041|`c91290e46ed8ee9f02bb4654687f44e8e99c15fc6d94ec2076fc396df671d497`|
|[QQ 9.9.38-55398 腾讯安装器存档](https://github.com/laowumdzz/NapCatQQ-Latest/blob/0b9d88c7c2f28ad40f8492a97c0e17a743984886/install_package/QQ_9.9.38_261207_x64_01.exe)|334427824|`5696a689401cfd722d9e2e6008e887e19c26b95420b198c06b7d982f57c279d7`|
|[NuGet 7-Zip.CommandLine 25.1.0](https://www.nuget.org/packages/7-Zip.CommandLine/25.1.0) · 仅用于提取新版 QQ 文件|1817218|`ff4901e41cecf902c2d49b06cc836a2cb170d09ab934dc9e5d2fc5bfed7878a9`|
|Ming-QWQ520 · 4.18.45 · `NapCat.Shell.Windows.Node.zip`|124175008|`a001d8694226b9503c5cbf637be6976a6a84c6717494e4766475ece17f1e0db8`|

- 新版安装器的 Windows 代码签名验证通过，签名主体为 Tencent Technology (Shenzhen) Company Limited。本次没有在线核对证书吊销列表。财宝对完整安装器进行 SHA-256 校验，另对其内嵌 7z 资源及[16 个指定文件](../scripts/windows_qq.py)逐项校验。不会执行腾讯安装向导，也不会扫描系统 QQ 的聊天或登录目录。
- Windows x64 取 `tools/x64/7za.exe`，SHA-256 为 `574bb90d17732f3cc4145fd4ba12d8f29b9d63400881c0e6fe3110c88b0485de`。已与 [7-Zip 25.01 原始发行文件](https://github.com/ip7z/7zip/releases/tag/25.01)的 `7z2501-extra.7z` 中 `x64/7za.exe` 逐字节核对。工具只处理固定摘要的资源，不接受用户指定的解包指令。公开版与离线整合包均不附带 7-Zip。
- 基础包的 `node.exe` 与 [Node.js 22.11.0 官方 x64 ZIP](https://nodejs.org/dist/v22.11.0/) 内的程序逐字节一致。QQ 原生文件中有 16 个与 [WinGet 历史清单](https://github.com/microsoft/winget-pkgs/blob/5dff6b83fbfbd1c30cc70d1864cbb430499fbaf2/manifests/t/Tencent/QQ/NT/9.9.31.49738/Tencent.QQ.NT.installer.yaml)记录的安装器解包文件一致。QQ 安装器校验不代表整个社区包有腾讯签名。
- `QQNT.dll` 和启动入口另与 [NapCat 历史来源](https://github.com/NapNeko/NapCatQQ/tree/9335843246e3b7a17944861f3ac8731a259732c2/packages/napcat-develop)比对，脚本比对统一了换行。安装器导入后按文件名与文件内容计算程序摘要，再切换生效目录。后续启动重新校验。
- 在隔离、无外网的 Wine x64 环境启动过这三个 NapCat 版本的真实程序，包含 QQ 9.9.38-55398 与 4.20.0 组合，核验了 `auth/login`、`base/GetNapCatVersion`、`base/QQVersion`、`QQLogin/CheckLoginStatus` 与退出管理授权。测试处于未登录状态，此时版本接口可能返回 `unknown`。客户端版本另据签名程序内的 `package.json`、`config.json` 与文件摘要核验。仍须在 Windows 真机由账号本人确认腾讯发码、设备验证、登录和连接结果。不能据此保证任何账号都可登录。

## 许可与使用边界

- 财宝原创代码使用 [MIT](../LICENSE)。第三方程序和资料各自适用其许可。财宝公开发行包不附带 QQ 客户端程序或 NapCat 可执行组件。
- NapCat © 2024 Mlikiowa，源自 [NapNeko/NapCatQQ](https://github.com/NapNeko/NapCatQQ)。请阅读 [Limited Redistribution License for NapCat 全文](NapCat-LICENSE.txt)和所选发行版的条款。**许可明确禁止商业用途。涉及商业推广、收费服务等场景，需事先取得权利人的额外授权。** 转发也受来源、署名、保留许可和代码修改等限制。
- QQ 与相关组件权利归腾讯及相应权利人。遵守[腾讯 QQ](https://im.qq.com/)的使用协议、账号安全规则及相关授权限制。使用第三方协议端可能导致验证、掉线或账号限制。请勿公开分发 QQ 程序。仅在取得使用、复制等必要授权后制作本人自用的离线副本。
- [7-Zip 许可](https://www.7-zip.org/license.txt)归 Igor Pavlov 等权利人所有。临时解包工具不随财宝分发。
- Node.js 及所含依赖的版权和许可见 [原始许可汇编](Node-LICENSE.txt)。[前端依赖声明](THIRD-PARTY-NOTICES.txt)另附。
- 管理账号无需向上述社区仓库提供 QQ 号、QQ 密码或会话。遇到二维码、登录设备或来源异常，停止操作，在手机 QQ 管理已授权设备。
