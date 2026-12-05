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

**M1：停留点击（Dwell Click，Issue #6）**
1. 独立停留状态机（默认关闭，停留 1.2s、稳定半径 10px、重武装距离 20px）
2. 默认 Dry-run 模式；仅显式 `--allow-real-clicks` 允许单次左键点击
3. 全局只读紧急暂停组合键 `Ctrl+Alt+F12`（不拦截系统按键）
4. 不抢焦点、点击穿透的光标旁倒计时提示
5. 不实现双击、右键、拖动与键盘注入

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

- **预览窗口快捷键（需要预览窗口获得焦点）：** `M` 切换鼠标控制，`D` 切换停留点击，`C` 重新校准，`V` 显示或隐藏虚拟键盘，`ESC` 安全退出。关闭预览窗口或终端 Ctrl+C 也可停止。
- **全局快捷键（不受窗口焦点限制，仅非 headless 模式）：** `Ctrl+Shift+F6` 切换鼠标控制，`Ctrl+Shift+F7` 切换停留点击，`Ctrl+Shift+F8` 重新校准，`Ctrl+Shift+F9` 安全退出，`Ctrl+Alt+F12` 紧急暂停。紧急暂停会停止鼠标、取消停留并关闭停留点击；可在追踪和校准有效时用 `M` 或 `Ctrl+Shift+F6` 主动恢复鼠标控制。
- M1 停留点击默认关闭且默认启用 **Dry-run**（仅计数，不发送真实点击）；仅显式传入 `--allow-real-clicks` 且在可见界面下才允许单次左键点击。支持 `--dwell-time 1.2`、`--cursor-stability-radius 10`、`--rearm-distance 20` 及 `--cursor-hint` / `--no-cursor-hint`。点击后必须移动离开至少 20px 才能再次触发。
- 启动默认关闭。自然正视摄像头按 C，再按 M。失脸或过期帧关闭控制并清除校准，恢复后需再次 C、M。
- 当前采用第三版 **Motion-Gated Head Offset Control**：相邻有效帧角速度只判断是否运动；鼠标速度由相对中立姿态的角度偏移决定。运动且超出偏角死区才移动，保持偏头不动会停止。偏在左侧时，向左转及从左侧返回都继续向左移动，进入中立死区则停止；右侧同理。
- 五个参数均可在界面独立调节：`Cursor sensitivity`（速度灵敏度，默认35像素/秒/度）、`Offset DZ x0.1 deg`（偏角死区，默认2度）、`Motion start x0.1 deg/s`（启动阈值，默认2deg/s）、`Motion stop x0.1 deg/s`（停止阈值，默认1deg/s）及 `Smooth ms`（平滑，默认120ms）。带 x0.1 的滑块整数需除以10；停止阈值必须低于启动阈值，界面会将超限值限制到启动阈值减0.1deg/s。
- 第四版保留上述X轴参数及第三版算法，新增四个独立Y滑块：`Y sensitivity x0.1` 默认45.5（启动时水平值×1.3）、`Y offset DZ x0.1 deg` 默认1.5度、`Y motion start x0.1 deg/s` 默认1.5deg/s、`Y motion stop x0.1 deg/s` 默认0.8deg/s。Y滑块均需除以10读取实际值；启动后调X不会连带改变Y，平滑时间共用。
- CLI对应 `--vertical-sensitivity 45.5 --vertical-offset-deadzone 1.5 --vertical-motion-start-threshold 1.5 --vertical-motion-stop-threshold 0.8`。不提供vertical-sensitivity时按初始水平灵敏度×1.3计算。
- 姿态支持范围现在独立为Yaw ±55°、Pitch ±70°。UI显示 `TRACKING_OK`、`POSE_OUT_OF_RANGE`、`POSE_INVALID` 或 `FACE_NOT_FOUND`；超限立即暂停但保留neutral，回到有效范围后须手动M恢复，不会自动移动。真正失脸、无效几何或旧帧仍清校准，须C、M。本版不增加失脸宽限窗口；无法可靠识别的极端姿态不会因放宽角度而被强行接受。
- 命令行对应 `--sensitivity 35 --offset-deadzone 2 --motion-start-threshold 2 --motion-stop-threshold 1 --smoothing 0.12`；旧版 `--deadzone` 已由这些独立参数替代。阈值是待真人调优的初值，超过运动阈值的识别噪声仍可能误开门。
- 每轴角速度降至停止阈值时，立即清空该轴滤波速度和亚像素余量，不产生惯性滑行。M 暂停同样清空全部运动历史；恢复后的首帧只建立基线，下一张不同时间戳的帧才可能移动。
- 预览镜像，推理不镜像。**水平反转默认开启**，上方启动命令无需添加 `--invert-x`；用 `--no-invert-x` 恢复原水平方向。上下方向保持原行为，`--invert-y` 仍为可选反转。保留 `--invert-x` 兼容已有启动命令。
- 用户反馈第一版易远移但保持偏头会持续移动，第二版停得住但慢小动作难触发。第三版保留已验证的方向符号，混合算法的慢动、返回动作和静止噪声仍须真人复验，不能由前两版结果推断已通过。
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

### M2 虚拟键盘原型

默认显示置顶、不抢焦点的键盘，支持物理鼠标点击；在预览窗口按 V 显示或隐藏。M 开启鼠标、D 开启停留后，停留在键盘按键上会选择按键；其他位置保留 M1 点击流程。键盘输出默认 dry-run，明确指定 `--allow-real-keyboard` 才发送真实键盘事件；真实鼠标点击仍须独立指定 `--allow-real-clicks`。键盘使用虚拟键码以支持输入法，目标窗口改变或发送失败时停止输出。Ctrl+Alt+F12 紧急暂停仍有效。记事本焦点、输入法和真实设备行为须在 Windows 上人工验收。

虚拟键盘顶部提供中/英（Shift）、中英标点（Ctrl+.）、候选上/下（方向键）和用于确认候选词的 Space；Caps Lock 使用系统实际大小写状态。实际效果取决于 Windows 和微软拼音的当前快捷键设置；这些按键同样默认 dry-run，真实输入须显式启用 `--allow-real-keyboard`。

头部拖动键盘：开启鼠标控制和停留点击后，在顶部拖动区域停留抓取；移动光标带动窗口，再停留确认释放。释放后移出顶部区域，恢复普通停留点击。人脸丢失、暂停或紧急暂停会结束拖动。
