# HandsFree OS

HandsFree OS 的产品研发管理中心。这里集中维护产品定义、技术决策、研发规范、问题追踪与 AI 编程协作规则。

> 当前阶段：研发管理基础设施初始化。产品定位、目标用户、核心场景、技术栈与 MVP 尚未在本仓库中得到确认。任何文档都不得把未确认的假设写成既定事实。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [项目章程](docs/PROJECT_CHARTER.md) | 目标、边界、原则与当前状态 |
| [产品简介](docs/product/PRODUCT_BRIEF.md) | 明确用户、问题、价值与使用场景 |
| [PRD 模板](docs/product/PRD_TEMPLATE.md) | 将想法转成可验收需求 |
| [系统架构](docs/architecture/SYSTEM_OVERVIEW.md) | 记录技术架构与关键约束 |
| [研发路线图](docs/roadmap/ROADMAP.md) | 管理阶段目标与优先级 |
| [研发流程](docs/management/WORKFLOW.md) | Issue、分支、PR 与完成定义 |
| [看板配置指南](docs/management/PROJECT_BOARD_SETUP.md) | GitHub Projects 字段与视图设置 |
| [每日研发记录](docs/management/DAILY_LOG_TEMPLATE.md) | 记录进展、问题和下一步 |
| [Bug 排查模板](docs/management/BUG_DIAGNOSIS_TEMPLATE.md) | 记录复现、证据、根因和回归验证 |
| [Codex 工作规范](AGENTS.md) | Codex 在本仓库必须遵守的规则 |
| [AI 研发工作流](docs/ai/CODEX_WORKFLOW.md) | 人与 AI 的协作步骤 |
| [AI 产品研发助手](docs/ai/PRODUCT_ASSISTANT_PROMPT.md) | ChatGPT 产品研发助手提示词 |

## 研发入口

- 需求 / 功能建议：GitHub Issues，使用 Feature Request 模板。
- Bug：GitHub Issues，使用 Bug Report 模板。
- 研发任务：GitHub Issues，使用 Task 模板。
- 代码变更：分支开发，通过 Pull Request 合并。
- 项目知识：以本仓库 docs/ 中的文档为准。

## 当前状态

- [x] 建立研发管理文档骨架
- [x] 建立 Codex 仓库级协作规范
- [x] 建立 Issue / Pull Request 模板
- [x] 建立每日研发记录、Bug 排查模板和 AI 产品研发助手提示词
- [x] 编写 GitHub Projects 看板配置方案
- [ ] 在 GitHub 网页端创建 Project V2 看板并配置字段
- [ ] 确认 HandsFree OS 的一句话产品定义
- [ ] 确认首批目标用户与最高优先级场景
- [ ] 定义 MVP 范围、验收标准与非目标
- [ ] 根据确认后的需求制定技术架构与迭代计划

## 基本原则

1. 先验证真实问题，再扩大功能范围。
2. 未确认的产品信息明确标记为 TBD，不自行脑补。
3. 每项研发工作都应有目的、验收标准和验证记录。
4. 小步提交，优先可运行、可测试、可回滚。
5. 用户决策优先于 AI 推测；AI 可以提出建议，但不能替用户决定产品方向。

## 文档语言

默认中文；代码、API、协议、库名和常见工程术语保留英文。