# AI 开发与交接

仓库规则以根目录 AGENTS.md 为准；Codex 工作流见 docs/ai/CODEX_WORKFLOW.md。当前已检查项目根目录、父目录及已知 Codex 工作目录：未发现项目内 Antigravity 专用规则、GEMINI.md、.agent 或 .agents。不能仅凭提交作者或工具名称推断代码由哪个 AI 编写；项目源码 src/handsfree_os 和 tests 均以 Git 提交为准。Antigravity 私人缓存及会话未读取或归档。

切换 AI 工具时，先阅读 AGENTS.md、README、相关 Issue/PR 与本文件，核对 git status、HEAD 和远程引用；保留未提交工作，区分用户实测与自动化结果。Antigravity 使用同一项目规则；若未来发现其专用规则，应先核查来源及敏感信息，再经审阅纳入仓库，不要复制个人缓存或凭据。

目录：src/handsfree_os 为应用，tests 为测试，docs 为产品/架构/验收文档，models 存本地忽略的模型，.venv 为本地环境。

开发前从目标基线建立 feat/ 或 fix/ 分支，检查 diff，运行 `.venv\Scripts\python -m unittest discover -s tests`、`python -m pip check`、`python -m compileall -q src tests`、`git diff --check` 和 `python -m build --no-isolation`。按需补充真人验收；提交采用 Conventional Commits，创建包含背景、验证和风险的 Draft PR。用户明确授权后才合并。M1 依赖尚未合并的 M0，PR 以 feat/head-tracking-poc 为 base；M2 应从稳定标签创建独立开发分支。

M2 基线使用 `v0.2.0-m2-baseline` 和 `release/m2-baseline`；后续功能从稳定标签创建独立分支。诊断日志可能包含逐键输入和窗口信息，只在排障时开启，不纳入 Git。M2 验证状态与限制见 docs/releases/v0.2.0-m2-baseline.md。
