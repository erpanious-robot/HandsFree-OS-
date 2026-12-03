# HandsFree OS

HandsFree OS 是面向部分上肢活动受限人士的 Windows 电脑辅助交互软件项目。目标是通过摄像头识别用户能够自主控制的头部或面部动作，帮助用户完成鼠标和键盘操作。

> 当前阶段：技术可行性验证与第一个 Windows 原型。产品方向已选定，用户需求与性能仍需在后续真实试用中验证。

## 从这里开始

| 入口 | 用途 |
|---|---|
| [项目章程](docs/PROJECT_CHARTER.md) | 目标、边界、原则与当前状态 |
| [产品简介](docs/product/PRODUCT_BRIEF.md) | 用户假设、核心场景与 MVP 范围 |
| [MVP 产品需求文档](docs/product/PRD_MVP_V0.1.md) | 第一版需求与验收标准 |
| [系统架构](docs/architecture/SYSTEM_OVERVIEW.md) | 候选技术架构与安全边界 |
| [头部追踪 PoC 方案](docs/technical/HEAD_TRACKING_POC.md) | 第一个技术原型的任务和验收标准 |
| [研发路线图](docs/roadmap/ROADMAP.md) | 阶段目标与优先级 |
| [研发流程](docs/management/WORKFLOW.md) | Issue、分支、PR 与完成定义 |
| [Codex 工作规范](AGENTS.md) | Codex 在本仓库必须遵守的规则 |

## 当前研发里程碑

**M0：头部动作控制鼠标光标**
1. 摄像头接入与实时画面
2. 人脸关键点与头部姿态估计
3. 中立姿态校准
4. 死区、平滑和灵敏度调节
5. 安全开关控制光标移动

第一 PoC 只移动光标，不执行点击或键盘输入。

## 协作方式
- 需求、任务与 Bug：GitHub Issues。
- 代码变更：功能分支开发，通过 Pull Request 合并。
- Codex：先阅读 AGENTS.md 和相关文档，按 Issue 验收标准实现并测试。
- 项目知识：以 docs/ 中的文档为准。

## 基本原则
1. 先做最小可运行、可测试的核心链路。
2. 未验证的用户与性能判断明确标记为假设。
3. 摄像头数据默认本地处理，不上传、不保存原始画面。
4. 追踪丢失或异常时停止控制。
5. 小步提交，优先可运行、可测试、可回滚。

默认使用简体中文；代码、API、协议、库名和常见工程术语保留英文。
