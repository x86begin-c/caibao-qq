# 参与财宝开发

欢迎反馈兼容性问题、修正文档、补充回归用例，以及改进 Windows 或 iPhone 的操作体验。

## 提交问题

请描述版本或提交号、系统、浏览器、部署方式、操作步骤、预期行为和实际结果。QQ 接入问题请附协议端报告的版本、标准动作名称和已脱敏的返回码。不要公开真实账号、联系人、聊天记录、密钥或数据库。安全问题请先看[安全说明](SECURITY.md)。

## 提交改动

1. 从 `main` 建立独立分支，说明改动目的和关联问题。
2. 按[开发和验证](docs/testing.md)准备 Python 和 Node.js 环境。修改发送、审批或回调逻辑时，补充授权范围、退订和重复事件测试。
3. 运行 `python -m pytest -q` 和 `python -m ruff check app scripts tests`。前端改动请在 `web` 中运行 `npm run build`、`npm run test:ui` 和 `npm run test:phone`。测试使用临时数据库与隔离的协议对端。
4. 修改 Icalingua++ 接入时，在根目录运行 `npm ci --ignore-scripts --prefix bridge` 和 `npm test --prefix bridge`，在 `web` 中运行 `npm run test:icalingua`。自动测试应始终使用本地隔离的协议进程，避免连接真实账号或发送申请。
5. 提交源文件与对应文档。在拉取请求里列出已执行的验证、未覆盖的真实端限制和升级注意事项。新增依赖需保留原有许可声明。
5. 不要提交运行时数据、个人预览二维码、真实配置、压缩包和本机测试结果。界面截图只使用测试数据。

项目原创代码使用 [MIT 许可证](LICENSE)。提交前请确保有权贡献相关内容。
