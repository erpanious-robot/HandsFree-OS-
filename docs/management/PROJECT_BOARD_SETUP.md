# GitHub Projects 看板配置

- 适用仓库：erpanious-robot/HandsFree-OS-
- 状态：配置方案已准备；Project V2 看板需在 GitHub 网页端创建
- 目的：让产品、研发、Bug 和调研工作拥有统一状态与优先级视图。

## 1. 建议创建的项目

项目名称：**HandsFree OS · Product & Engineering**

建议选择 Board 布局，并将项目关联到仓库 `erpanious-robot/HandsFree-OS-`。

## 2. 字段配置

| 字段 | 类型 | 选项 |
|---|---|---|
| Status | Single select | Backlog、Ready、In Progress、Blocked、In Review、Done |
| Priority | Single select | P0、P1、P2、P3 |
| Work type | Single select | Product、Feature、Bug、Research、Engineering、Docs |
| Area | Single select | Product、Cursor、Keyboard、Input、Calibration、Accessibility、Platform、Privacy、Testing、Docs、Build |
| Target date | Date | 预计完成日期 |
| Iteration | Iteration | 可选；有稳定迭代节奏后再启用 |

说明：Area 是管理分类建议，不代表对应功能已经实现或技术方案已经确定。

## 3. 建议视图

### Board：研发流程
- Layout：Board
- Group by：Status
- Sort：Priority（P0 在前）
- Filter：关闭状态隐藏

### Table：全部任务
- Layout：Table
- 显示字段：Title、Status、Priority、Work type、Area、Assignees、Target date
- 按 Priority 排序

### Bugs：问题追踪
- Filter：Work type = Bug
- 显示字段：Title、Status、Priority、Area、Assignees

### Product discovery：产品探索
- Filter：Work type = Product 或 Research
- 显示字段：Title、Status、Priority、Target date

## 4. 状态定义

- Backlog：已记录，尚未评估或排期。
- Ready：目标、范围和验收标准明确，可以开始。
- In Progress：正在执行。
- Blocked：等待外部依赖、用户决策或技术条件。
- In Review：等待代码审查、测试或产品验收。
- Done：满足 Definition of Done。

## 5. GitHub 网页端创建步骤

1. 打开仓库：https://github.com/erpanious-robot/HandsFree-OS-
2. 进入仓库的 Projects 区域，选择创建或关联 Project。
3. 创建名为 **HandsFree OS · Product & Engineering** 的 Project。
4. 选择 Board 布局，并将仓库中的 Issues 添加到项目。
5. 按上表建立 Priority、Work type、Area、Target date 字段。
6. 创建 Board、Table、Bugs、Product discovery 视图。
7. 将 Issue #1 添加到项目，Work type 设为 Product，Area 设为 Product，Status 设为 Ready。

## 6. 当前工具边界

当前连接的 GitHub 操作能力可以读取仓库、创建文件和 Issue、更新 Issue，但没有提供创建 Project V2、创建仓库 Label 或配置 Project 字段的写入动作。因此，本文件先提供可照做的配置蓝图；需要仓库管理员在 GitHub 网页端完成 Project 和字段创建。完成后把 Project 链接发给 AI 助手，再继续配置和使用。