# Issue #4 PoC 验证记录

记录日期：2026-12-04（Asia/Shanghai）。代码已实现，真人交互验收未完成；Issue #4 保持开放，PR 为 Draft。

## 环境与分支

- Windows x64，Windows NT 10.0.19045（Windows 10 build 19045）。CIM 读取受限，版本来自系统 API。
- 原任务目录没有仓库；新克隆到任务的 `work/HandsFree-OS-`，未覆盖其他工作。
- 干净 main `ffc7945a9f141ed1c9558bb8ded8830b5f6c2a1e` 上创建 `feat/head-tracking-poc`；发布前再次检查远端 main 未变。
- 原环境 Python WindowsApps 入口不可执行，仅另有 Python 3.15。安装隔离的 CPython 3.12.10 x64，并创建 `.venv`。
- MediaPipe 0.10.21 的 cp312-win_amd64 wheel、OpenCV contrib 4.11.0.86、NumPy 1.26.4 实际安装并导入成功。
- 新版 JAX 要求更高 NumPy 版本，解析回溯明显；固定 JAX/JAXlib 0.4.35。uv 下载停滞后改用标准 pip 安装同一技术栈。完整环境版本固定在 requirements.txt（含构建工具）。
- 模型来源、许可与实际 SHA256 见 models/README.md；模型文件未纳入 Git。

## 已实际执行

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

### 真人测试仍待验收

1. 自然正视摄像头，窗口有焦点，确认启动 OFF，按 C 校准，按 M 开启。
2. 小幅左右/上下转头；确认与预期方向一致，必要时使用 invert 参数。调节滑块验证死区、灵敏度和平滑。
3. 遮挡人脸、走出画面、拔掉摄像头，确认不继续移动；失脸恢复后需再次 C、M。
4. 确认主屏边界、M 暂停、ESC 与关闭窗口退出、摄像头释放。
5. 记录有人脸时 FPS、端到端延迟和疲劳；禁止保存或上传真人帧。

尚未实测上述真人行为，也未实际拔线；相应安全逻辑已有模拟回归测试。同步推理卡死时 ESC 不能保证即时响应，需终端中断或结束进程。本 PoC 不应作为可独立使用的无障碍成品发布。
