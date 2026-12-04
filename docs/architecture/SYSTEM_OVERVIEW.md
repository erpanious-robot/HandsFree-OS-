# HandsFree OS 系统架构总览

- 状态：Proposed（候选架构，待技术 PoC 验证）
- 版本：0.5
- 更新日期：2026-12-04

## 1. 架构目标
第一阶段验证：普通 Windows 电脑摄像头能够实时估计用户头部姿态，并将头部动作映射为鼠标光标移动。先建立最小可运行链路，再扩展点击、面部动作和虚拟键盘。

## 2. 第一阶段数据流

摄像头 → OpenCV 帧采集 → MediaPipe Face Landmarker → 头部姿态估计 → 个性化校准与映射 → 死区/平滑/限幅 → 安全控制开关 → Windows 鼠标输入

调试阶段显示摄像头画面、关键点、Yaw/Pitch、校准基准、控制状态和 FPS。第一版不保存摄像头帧。

## 3. 候选组件

| 组件 | 职责 | 候选技术 | 当前状态 |
|---|---|---|---|
| Camera | 摄像头枚举、采集、错误处理 | OpenCV VideoCapture | 待 PoC |
| Face Tracking | 人脸关键点与 3D landmarks | MediaPipe Face Landmarker Tasks | 待 PoC |
| Head Pose | 估计头部 Yaw / Pitch，结合相邻有效帧时间计算角速度 | MediaPipe landmarks、几何姿态估计 | 待真人复验 |
| Calibration | 记录用户中立姿态和控制范围 | Python、JSON | 待 PoC |
| Cursor Mapping | 死区、灵敏度、平滑、屏幕坐标映射 | Python | 待 PoC |
| Safety Gate | 控制启停、失脸冻结、边界限幅 | 状态机 | 待 PoC |
| Windows Input | 移动鼠标，不点击 | Windows API / SendInput 或经验证的轻量封装 | 待 PoC |
| Debug UI | 摄像头预览和参数叠加 | OpenCV 窗口；后续 PySide6 | 待 PoC |

## 4. 第一 PoC 安全边界
- 启动时鼠标控制默认关闭。
- 用户主动开启控制后才允许移动光标。
- 第一 PoC 仅移动鼠标，不发送点击或键盘事件。
- 提供明确的物理键盘停止/退出方式。
- 人脸丢失或追踪质量不足时冻结光标，不沿用不可信坐标。
- 光标坐标必须限制在屏幕边界内。
- 摄像头帧仅在本地内存处理，不上传、不持久化。
- 错误或异常时默认停止控制，而不是继续发送输入。

## 5. 关键技术约束
- 在 Windows x64 上验证 MediaPipe Python Tasks 的当前可用 wheel、Python 版本和依赖组合；将验证通过的版本固定到项目依赖文件。
- Face Landmarker 需要本地模型文件。模型来源、许可、下载方式和校验值需记录；不要提交未经许可或来源不明的模型文件。
- 需确认摄像头索引、分辨率、帧率、镜像显示与实际控制方向一致。
- 头部姿态估计需区分相机画面中的脸部位置变化与真正的头部旋转；PoC 记录所用方法与限制。
- Windows 输入注入需处理 API 返回值和失败状态，不得假设调用必然成功。

## 6. 后续扩展（不属于第一 PoC）
- Dwell Click 与可配置面部动作
- 虚拟键盘、Windows 输入法兼容
- PySide6 校准向导与设置界面
- 本地用户配置、配置导入导出
- 多输入模式和个性化适配

## 7. Issue #4 实现说明

`camera.py` 后台采集只保留最新帧；`vision.py` 使用官方 Tasks VIDEO 模式，单脸、0.6 置信阈值。
由 canonical-to-observed face 变换矩阵经 SVD 去尺度后分解 Yaw/Pitch；不以脸部平移代替转头。
姿态是通用模型下的近似，脸型、镜头畸变、遮挡和大角度影响精度，不是医学测量。
`control.py` 使用第三版 Motion-Gated Head Offset Control。omega=(当前角度-上一有效帧角度)/采集时间差（deg/s），逐轴决定运动门：关闭时abs(omega)>=启动阈值才开启，开启时abs(omega)<=停止阈值立即关闭，默认2/1deg/s。门控之外，offset=当前角度-中立角度；目标速度=sign(offset)×sensitivity×max(0,abs(offset)-offset_deadzone)，默认35px/s/deg与2度。角速度的符号不决定光标方向，因此从左偏位置返回中立时，只要还在左偏区域且门开着，仍向左移动。
门关闭或进入偏角死区时，该轴速度、滤波和亚像素余量硬清零；门仍开启且离开死区才平滑目标速度。偏角穿越两侧时清旧方向滤波。X默认反转、Y不反转，单轴1000px/s限速、按帧间隔积分、主屏限幅不变。
界面提供五个独立滑块，启动/停止阈值及偏角死区精度0.1；停止阈值必须低于启动阈值，GUI超限时限制到启动阈值减0.1并回显，CLI非法组合直接拒绝。噪声通过偏角死区和运动迟滞抑制；合成噪声测试不能保证真实摄像头抖动被完全过滤，阈值仍待真人调优。
第四版增加独立Y增益、偏角死区、启动/停止门限，默认初始X增益×1.3、1.5度、1.5/0.8deg/s；X第三版配置完全不变，平滑共用。四个Y滑块精度0.1，之后X/Y独立配置。
`tracking.py` 统一Pose、TrackingStatus及Yaw55/Pitch70度范围。`estimate_pose` 与Controller共用同一范围，Tracker.detect返回明确TrackingResult（status/pose/landmarks/detail）。无脸为FACE_NOT_FOUND，几何缺失/退化/非有限/关键点出画面为POSE_INVALID；只有可靠几何分解出的超范围姿态才为POSE_OUT_OF_RANGE。
超限只pause并重置速度/余量/上一帧，保留neutral。恢复TRACKING_OK不自动启用，须M；首帧重建基线，不跨越超限区计算速度。FACE_NOT_FOUND及POSE_INVALID仍freeze并清neutral，不引入失脸宽限窗口。超限时C不记录无效姿态，也不丢弃旧校准。
欧拉分解顺序仍为Rz*Ry*Rx；Yaw支持域远离±90度奇异点，Pitch支持域远离atan2的±180度分支。合成矩阵验证±55/±65/±70度及组合Yaw的连续性；支持域外/分支附近不接受控制，支持域内不可信跨帧跳变仍由300deg/s保护拒绝并归类POSE_INVALID。扩范围不等于MediaPipe在所有极端姿态下都可靠，置信阈值与几何校验未放松。
`app.py` 在推理前处理无条件暂停/退出，在新结果后、移动前再处理排队按键。M 关闭不依赖人脸，开启要求新鲜有效人脸及校准；C 清除运动历史并关闭控制。暂停/恢复均重置上一帧姿态和时间，恢复首帧不移动。重复时间戳不重复推理或积分。
失脸、无效姿态、帧龄超过 250ms、相邻有效帧间隔不在 1–250ms、时间倒退或角速度超过 300deg/s 时关闭控制且清除校准，须 C、M 人工恢复。`windows.py` 仍仅封装 GetCursorPos / SetCursorPos 并检查返回值。
同步推理期间不发送移动；ESC 要等当前推理返回，驱动/推理卡死时需终端中断或结束进程，不能宣称硬实时停止。
正常退出释放设备；驱动 read 永久阻塞时线程等待一秒后由进程退出回收资源。
摄像头构造、驱动配置、取帧和释放均处理异常；失败会清空缓存并发布停止状态，线程结束信号用于识别意外退出。已获得的对象统一尝试释放，释放失败显式记录。构造内部或原生调用永久阻塞时无法由 Python 保证资源即时回收。
新工作区包含中文路径，MediaPipe 0.10.21 原生路径读取失败；改用 Python Path.read_bytes 加载本地模型并传给官方 BaseOptions.model_asset_buffer，运行时不下载模型。

## 8. Issue #6 (M1) 停留点击实现说明

`dwell.py` 实现与操作系统完全解耦的纯停留点击状态机 `DwellClickController`（`OFF` / `WAITING_STABLE` / `COUNTING` / `CLICKED` / `WAITING_REARM` / `CANCELLED`）与输出门控 `DwellClickOutput`。默认关闭且默认 `dry_run=True`，参数默认停留 1.2s、稳定半径 10px、重武装距离 20px、最大采样间隔 0.25s；重复帧时间戳不累计时间，超间隔或失脸/暂停/摄像头异常立即取消，点击后保留 `click_anchor` 防重复锁直至移动离开至少 20px。
`click_windows.py` 为 M1 唯一鼠标按钮适配层 `WindowsLeftClick`，仅构造 `INPUT_MOUSE` 发送单次左键 down/up，无右键、双击、拖动与键盘注入。异常分两级：`ClickConditionBlocked`（按住鼠标/修饰键、系统双击时间内、左右键交换）仅取消本次点击，不锁定也不退出程序；`ClickExecutionFailed`（`SendInput` 失败或部分成功）尝试补发左键释放，随后永久锁定点击输出并在 UI/stderr 报错。
`desktop_feedback.py` 提供 `GlobalEmergencyPause`（基于 `GetAsyncKeyState` 边沿检测与防抖的只读 `Ctrl+Alt+F12` 全局紧急暂停，绝不使用 `RegisterHotKey` 拦截系统按键）与 `CursorHint`（`WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TRANSPARENT` 不抢焦点、点击穿透提示窗）。
`app.py` 保留原有 M0 控制算法与 `M`/`C`/`ESC` 窗口焦点键处理，新增 `D` 键切换停留点击、`dispatch_dwell` 二次安全门、重复帧 `CursorHint` 立即刷新及紧急暂停主动恢复机制。

## 9. 参考资料

- MediaPipe Python setup: https://developers.google.com/edge/mediapipe/solutions/setup_python
- MediaPipe Face Landmarker: https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
- Microsoft SendInput: https://learn.microsoft.com/zh-cn/windows/win32/api/winuser/nf-winuser-sendinput
