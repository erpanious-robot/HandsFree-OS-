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

## 运行头部追踪 PoC（Issue #4）

Windows x64，CPython **3.12.10**；Python 3.15 不属于本次验证组合。在仓库根目录执行：

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install --no-deps -e .
```

按 [模型说明](models/README.md) 下载并核对模型，然后运行：

```powershell
.venv\Scripts\python -m handsfree_os.app --camera 0
```

- 预览窗口有焦点时，**C** 校准中立姿态并关闭控制，**M** 开启/关闭鼠标，**ESC** 或关闭窗口退出；终端 Ctrl+C 也可停止。
- 启动默认关闭。自然正视摄像头按 C，再按 M。失脸或过期帧关闭控制并清除校准，恢复后需再次 C、M。
- 当前采用 **Head Angular Velocity Control**：相邻有效摄像头帧的 Yaw/Pitch 变化除以帧时间差得到角速度，再转换为鼠标速度并积分。持续转头时移动，保持任何固定偏头角度都会停止；中立角度不再直接决定鼠标速度。
- 滑块调节灵敏度、角速度死区和平滑时间；命令行对应 `--sensitivity 35 --deadzone 5 --smoothing 0.12`。灵敏度为像素/度，死区为度/秒（deg/s），平滑为秒。`Stop deg/s` 是停止阈值，启动阈值为其 1.5 倍；默认 5 / 7.5 deg/s 是待真人调优的初值。
- 每轴角速度降至停止阈值时，立即清空该轴滤波速度和亚像素余量，不产生惯性滑行。M 暂停同样清空全部运动历史；恢复后的首帧只建立基线，下一张不同时间戳的帧才可能移动。
- 预览镜像，推理不镜像。**水平反转默认开启**，上方启动命令无需添加 `--invert-x`；用 `--no-invert-x` 恢复原水平方向。上下方向保持原行为，`--invert-y` 仍为可选反转。保留 `--invert-x` 兼容已有启动命令。
- 用户已确认旧版本添加 `--invert-x` 后真人四方向正确；当前保留相同方向符号，但新角速度算法的方向、手感及安全行为仍须复验，不能由旧版结果推断已通过。
- 用户反馈旧版 M 暂停无效。本版在每轮推理前和推理后、鼠标移动前读取按键；即使无脸或重复帧也可暂停，开启则要求当前人脸和画面新鲜且已校准。按键需预览窗口有焦点，并非全局热键；新算法和 M 修复须重新真人验收。
- 只移动主屏幕内光标，每轴速度上限 1000 像素/秒；没有自动点击、拖动或键盘注入。
- 帧仅在本地内存处理，不保存、不上传；应用不联网下载模型。
- 开发原型需要物理键盘，不宣称可供无法使用键盘的用户独立使用。

诊断模式始终禁止移动，不显示、不保存图像：

```powershell
.venv\Scripts\python -m handsfree_os.app --headless --seconds 10
.venv\Scripts\python -m unittest discover -s tests -v
.venv\Scripts\python -m pip install build==1.2.2.post1 setuptools==80.9.0 wheel==0.45.1
.venv\Scripts\python -m build --no-isolation
```

实际环境、测试与硬件限制见 [验证记录](docs/testing/HEAD_TRACKING_POC_RESULTS.md)。
