# 研发管理工作流

## 1. 任务入口
可追踪工作尽量建立 GitHub Issue：
- Bug：Bug Report 模板；
- 新功能 / 产品需求：Feature Request 模板；
- 工程、文档、调研和维护：Task 模板。

聊天中的想法可以先讨论；决定执行后转成 Issue，避免任务散落在聊天记录里。

## 2. 看板状态
| 状态 | 含义 | 进入条件 |
|---|---|---|
| Backlog | 待评估 | 已记录，尚未排期 |
| Ready | 可以开始 | 目标、范围、验收标准明确 |
| In Progress | 正在进行 | 已开始执行 |
| Review | 等待检查 | 实现完成，等待验收 |
| Blocked | 被阻塞 | 存在依赖或决策阻塞 |
| Done | 已完成 | 满足完成定义 |

## 3. 建议标签
类型：type: feature、type: bug、type: task、type: docs、type: research。
优先级：priority: P0、priority: P1、priority: P2、priority: P3。
特殊：needs-spec、blocked、good first issue。

P0：核心服务不可用、数据风险或严重安全问题。
P1：阻塞 MVP 核心流程。
P2：重要但有临时替代方案。
P3：体验优化或低紧急度事项。

## 4. 分支与 Pull Request
1. 一个 Issue 对应一个尽可能聚焦的分支。
2. 分支命名：feat/、fix/、docs/。
3. PR 说明背景、方案、测试结果、风险，并关联 Issue（例如 Closes #12）。
4. 检查和审查通过后合并到 main。
5. 合并后关闭 Issue，并同步文档。

## 5. Definition of Ready
- 问题和目标清楚；
- 范围与非目标清楚；
- 验收标准可验证；
- 依赖和风险已知；
- 任务大小适合一次迭代。

## 6. Definition of Done
- 需求验收标准满足；
- 相关测试已运行并记录；
- 文档已同步；
- PR 已检查并合并；
- Issue 已关闭或注明剩余工作。

## 7. 每日研发记录
记录今日目标、已完成事项（Issue / PR）、遇到的问题与决策、测试结果和下一步最重要的一件事。