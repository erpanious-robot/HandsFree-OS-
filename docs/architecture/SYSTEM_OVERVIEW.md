# HandsFree OS 系统架构总览

- 状态：Proposed（候选架构，待技术 PoC 验证）
- 版本：0.2
- 更新日期：2026-12-03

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
| Head Pose | 估计头部 Yaw / Pitch，相对中立姿态计算偏移 | MediaPipe landmarks、几何姿态估计 | 待 PoC |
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
`control.py` 按相对中立姿态产生速度，实施死区、指数时间平滑、速度限幅；`windows.py` 仅封装 GetCursorPos / SetCursorPos 并检查返回值。
`app.py` 实施安全门：失脸、无效姿态、帧龄或处理间隔超过 250ms 时关闭控制且清除校准，须人工恢复。
同步推理期间不发送移动；ESC 要等当前推理返回，驱动/推理卡死时需终端中断或结束进程，不能宣称硬实时停止。
正常退出释放设备；驱动 read 永久阻塞时线程等待一秒后由进程退出回收资源。
摄像头构造、驱动配置、取帧和释放均处理异常；失败会清空缓存并发布停止状态，线程结束信号用于识别意外退出。已获得的对象统一尝试释放，释放失败显式记录。构造内部或原生调用永久阻塞时无法由 Python 保证资源即时回收。

## 8. 参考资料

- MediaPipe Python setup: https://developers.google.com/edge/mediapipe/solutions/setup_python
- MediaPipe Face Landmarker: https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
- Microsoft SendInput: https://learn.microsoft.com/zh-cn/windows/win32/api/winuser/nf-winuser-sendinput
