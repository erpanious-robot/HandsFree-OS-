# Issue #4 PoC 验证记录

记录日期：2026-12-04（Asia/Shanghai）。用户已完成真人四方向测试，剩余交互和安全验收未完成；Issue #4 保持开放，PR 为 Draft。

## 最新：Head Angular Velocity Control 与 M 暂停修复

用户最新反馈：旧算法保持偏头时光标持续移动，且真人测试中 M 暂停无效。先前四方向确认保留为旧版本历史证据，不能当作新算法已真人通过。

### 实现与参数

- 每对不同时间戳的有效帧计算 omega=delta(Yaw/Pitch)/delta(采集时间)，使用摄像头 read 返回时的 monotonic 时间戳；不使用主循环执行时间，也不把中立偏角当速度。
- omega（deg/s）乘灵敏度（px/deg）得到鼠标速度，再乘真实帧间隔积分；保留水平反转、上下原方向，单轴限速 1000px/s，主屏限幅。
- 停止阈值默认 5deg/s、启动阈值 7.5deg/s，按轴迟滞；停止阈值命中就清空滤波、活动状态和亚像素余量，静止不积分。阈值是待真人调优的初值。
- C 保存自然姿态并关闭控制、清空运动历史；M 暂停不依赖当前人脸，开启需新鲜有效人脸和校准。恢复第一帧仅建基线，不能跨暂停积分。
- M/ESC 在推理前处理，推理后、实际移动前再次读取排队按键，重复帧也处理暂停。窗口需有焦点；原生推理卡死时仍不保证全局或硬实时停止。
- 失脸或帧龄超过250ms会清除校准。相邻帧间隔须为1–250ms，倒退时间戳或超过300deg/s的姿态跳变安全冻结；重复帧不重复积分。
- 新工作目录含中文，真实模型测试暴露 MediaPipe 0.10.21 的路径读取失败，已改用官方 BaseOptions.model_asset_buffer 加载 Python 读取的模型字节，测试通过。未提交模型。

### 本轮实际验证

- 44项测试全部通过，无skip。覆盖用户要求的12类控制行为，以及应用层推理前/后/重复帧/无脸时 M 先于移动生效；两次采集之间可凭最近的新鲜有效检测结果处理开启，仍不重复积分或跳动。
- pip check、compileall、git diff --check、wheel与sdist构建通过；Windows --help 正常显示角速度单位与反转选项。
- 本轮在新的干净功能分支副本开发；创建本地venv并只读复用旧venv的已锁定依赖，确认导入的是新副本源码，未声称重新全量安装依赖。依赖清单无变化。
- 测试仅使用合成姿态、mock设备/窗口/光标及真实模型空白帧；没有开启真实鼠标、真实摄像头或保存/上传真人画面。没有新增点击、拖动或键盘注入。
- 最初边界测试误期望在已贴边时输出相同坐标，已修正为贴边无重复输出；中文路径模型失败也已修复后重跑全套。以下FPS与真人方向记录均为历史结果，本轮没有新FPS/端到端延迟结论。

### 新版待用户重新验收

1. 默认OFF，C校准后M开启；持续左右/上下转头应移动，停在任意偏头角度应停止且无漂移，再次转头应恢复。
2. 分别在正在转头、静止和暂时无脸时按M，确认立刻暂停；重新开启不跳动。验证窗口有焦点与ESC退出。
3. 遮挡/离开画面后冻结，回到画面仍不能直接M恢复，必须C、M；实际拔线和异常退出后检查摄像头释放。
4. 调整角速度停止阈值/灵敏度/平滑，确认微抖不会移动；复核方向、屏幕边界，并记录有人脸时FPS、停止延迟和舒适度，不保存图像。

以下各节为先前开发与旧版本硬件反馈的历史记录。

## 环境与分支

- Windows x64，Windows NT 10.0.19045（Windows 10 build 19045）。CIM 读取受限，版本来自系统 API。
- 原任务目录没有仓库；新克隆到任务的 `work/HandsFree-OS-`，未覆盖其他工作。
- 干净 main `ffc7945a9f141ed1c9558bb8ded8830b5f6c2a1e` 上创建 `feat/head-tracking-poc`；发布前再次检查远端 main 未变。
- 原环境 Python WindowsApps 入口不可执行，仅另有 Python 3.15。安装隔离的 CPython 3.12.10 x64，并创建 `.venv`。
- MediaPipe 0.10.21 的 cp312-win_amd64 wheel、OpenCV contrib 4.11.0.86、NumPy 1.26.4 实际安装并导入成功。
- 新版 JAX 要求更高 NumPy 版本，解析回溯明显；固定 JAX/JAXlib 0.4.35。uv 下载停滞后改用标准 pip 安装同一技术栈。完整环境版本固定在 requirements.txt（含构建工具）。
- 模型来源、许可与实际 SHA256 见 models/README.md；模型文件未纳入 Git。

## 首轮开发者执行记录（历史数据）

| 验证 | 命令 / 输入 | 结果 |
|---|---|---|
| 自动化测试 | `.venv\Scripts\python -m unittest discover -s tests -v` | 12 项通过，包含真实 Tasks 模型空白帧推理，无 skip |
| 依赖检查 | `.venv\Scripts\python -m pip check` | No broken requirements found |
| 语法检查 | `.venv\Scripts\python -m compileall -q src tests` | 通过 |
| 构建 | `.venv\Scripts\python -m build --no-isolation` | wheel 与 sdist 成功 |
| 摄像头诊断 | `python -m handsfree_os.app --headless --seconds 10` | 退出码 0，111 帧，face_frames=0，10.75 FPS，平均帧龄 6.6ms |
| 窗口启动退出 | `python -m handsfree_os.app --seconds 5` | 退出码 0，40 帧，face_frames=0，7.51 FPS，平均帧龄 8.9ms |
| 真实正样本推理 | Google `https://storage.googleapis.com/mediapipe-assets/portrait.jpg`，临时本地样例，不提交 | 478 关键点；Yaw=1.793°、Pitch=3.893°，断言通过 |
| 变更格式 | `git diff --check` | 通过 |

帧龄从采集 read 返回后计时，包含到推理返回的时间，不代表曝光到屏幕显示或人体到光标的端到端延迟。
摄像头测试无可用人脸，不能据其 FPS 推断有人脸时性能。鼠标始终保持关闭，未执行真实移动、点击、拖动或键盘注入。
正样本只验证公开图像可得到有效姿态，不证明个体准确性或连续运动方向。

MediaPipe 输出 XNNPACK / feedback manager 警告，但检测测试成功；protobuf 有未来 Python 3.14 相关弃用警告，本项目仅支持 Python 3.12。
沙箱下 Matplotlib 默认缓存目录不可写，会使用临时缓存；不涉及摄像头帧落盘。

## 2026-12-04 摄像头异常处理修复

- VideoCapture 构造、isOpened、驱动参数设置、read 均纳入 try/except；构造未返回对象时不尝试释放未知对象，其内部资源回收由 OpenCV/驱动负责。
- 已返回的对象在 finally 中调用 release；release 自身抛异常时保留原始故障并追加释放错误，不能宣称驱动拒绝释放时仍已成功释放。
- 失败时清除最新帧、设置停止信号；线程结束信号使主循环能识别异常终止，read 不返回故障前的旧帧。
- 主循环及发送光标移动前显式检查摄像头状态。故障走统一安全退出，关闭控制、清除校准，不自动恢复。
- 驱动原生调用永久阻塞仍无法由 Python 强制终止；关闭最多等待一秒后报告未响应，守护线程不会阻止进程退出。未改成硬实时保证。
- 全部 20 项自动化测试通过，无 skip：新增无法打开、构造异常、驱动检查/设置异常、读异常/空帧/断开、释放异常、阻塞驱动有界退出，以及应用故障后零移动调用与关闭控制测试。
- 本轮全部摄像头故障测试使用 mock，不启动真实摄像头、不调用真实光标、不保存或上传画面。前文摄像头 FPS 是上一轮历史数据，未重新实测。
- pip check、compileall、git diff --check 全部通过，wheel 与 sdist 重新构建成功。pyproject.toml 与 requirements.txt 无变动，没有新增依赖；源码未新增网络、图像保存、点击、键盘注入或拖动接口。

## 2026-12-04 用户真人反馈与默认方向修复

来源为用户本轮明确反馈，不是开发助手重新进行的硬件测试：

- 已确认头部左右、上下均能控制鼠标。
- 已确认旧版本默认水平控制与用户预期相反。
- 已确认旧版本添加 `--invert-x` 后四方向全部正确；未报告新的人脸场景 FPS 或延迟数据。

据此将启动参数 invert_x 默认设为 True，保留 `--invert-x`，新增 `--no-invert-x` 可恢复原方向；invert_y 默认 False 不变。README 的普通启动命令无需反转参数。
新增启动参数到控制映射的自动化回归，确认新默认四方向与此前显式 `--invert-x` 等效；新版本不带参数的真人复核仍待用户执行。

本轮全部 25 项自动化测试通过，无 skip；默认关闭、失脸后清除校准、暂停后无输出及摄像头异常零移动调用的回归测试仍通过。pip check、compileall、git diff --check 均通过，无新增依赖或输入注入接口。
Windows 仓库根目录执行 `.venv\Scripts\python -m handsfree_os.app --help` 成功，列出 `--invert-x | --no-invert-x`。实际运行仍用 README 的 `.venv\Scripts\python -m handsfree_os.app --camera 0`，不需要反转参数。
首次构建因旧 dist 产物无法覆盖而报 WinError 5；改用 `python -m build --no-isolation --outdir ../dist-direction-default` 后 wheel 与 sdist 成功，未删除原产物。本轮没有重新开启真实鼠标控制，也未采集或保存真人画面。

### 剩余真人测试待验收

1. 自然正视摄像头，窗口有焦点，确认启动 OFF，按 C 校准，按 M 开启。
2. 不加 `--invert-x` 启动新版，快速复核四方向；此前显式反转后的方向已由用户确认。调节滑块验证死区、灵敏度和平滑。
3. 遮挡人脸、走出画面、拔掉摄像头，确认不继续移动；失脸恢复后需再次 C、M。
4. 确认主屏边界、M 暂停、ESC 与关闭窗口退出、摄像头释放。
5. 记录有人脸时 FPS、端到端延迟和疲劳；禁止保存或上传真人帧。

除上述用户明确确认的方向与控制能力外，其余真人安全项目（特别是遮挡、拔线、暂停、退出及重新校准）未获确认；相应逻辑已有自动化回归测试。同步推理卡死时 ESC 不能保证即时响应，需终端中断或结束进程。本 PoC 不应作为可独立使用的无障碍成品发布。
