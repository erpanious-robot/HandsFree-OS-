# Changelog

本文件记录 HandsFree OS 的用户可见变化。

## Unreleased

### Fixed
- 摄像头初始化、驱动、读取和释放异常统一通知主循环并安全停止，故障时清除旧帧，避免后台异常未被发现。

### Added
- 增加头部姿态到 Windows 光标移动 PoC，默认关闭控制，支持校准、死区、平滑及失脸安全冻结；不包含点击和键盘注入。
- 初始化研发管理文档中心。
- 增加 Codex 仓库级协作规范。
- 增加 GitHub Issue 与 Pull Request 模板。
- 增加产品、架构、路线图、测试与 AI 研发工作流文档。
