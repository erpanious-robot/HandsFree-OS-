# M0 技术任务：头部追踪与鼠标光标控制 PoC

- 状态：Ready for implementation
- 平台：Windows x64
- 关联 Issue：#4
- 产品文档：docs/product/PRD_MVP_V0.1.md
- 架构文档：docs/architecture/SYSTEM_OVERVIEW.md

## 1. 目标
实现一个最小可运行 Python 程序：通过电脑摄像头实时识别人脸与头部姿态，经过中立姿态校准、死区和滤波后，将头部动作映射为 Windows 鼠标光标移动。

## 2. 本次范围
- 第四版：Yaw±55度/Pitch±70度独立范围；区分四类追踪状态。姿态超限暂停且保留neutral，恢复后需M，真实失脸/无效姿态仍需C、M。Y轴独立增益/偏角死区/运动门限，默认X×1.3、1.5度、1.5/0.8deg/s；不变更第三版运动门控偏角映射。
- 当前控制模式为 Motion-Gated Head Offset Control：用相邻有效帧角速度逐轴门控（默认启动2/停止1deg/s）；用相对中立偏角决定目标速度（默认偏角死区2度、增益35px/s/deg）。返回中立期间仍按所在偏移侧移动，进中立死区或停止时硬清速度和余量。
- C 校准并清历史，M 开启/暂停，ESC 退出；按键在移动前处理。五个独立参数均有GUI滑块和CLI配置；暂停再开启首帧不移动。混合模式仍须真人复验。
- 摄像头设备选择/打开、实时取帧、关闭释放资源。
- MediaPipe Face Landmarker Tasks 实时检测单张人脸。
- 获取稳定的面部 landmarks，并估计头部 Yaw / Pitch 或其他有依据的姿态指标。
- 提供中立姿态校准。
- 将相对头部动作映射为屏幕光标移动，支持灵敏度、死区和平滑参数。
- 显示摄像头预览、检测状态、Yaw/Pitch、FPS、控制开关状态。
- 支持控制启停和退出。
- 提供最小运行说明与依赖锁定。

## 3. 明确不做
- 不做点击、双击、拖动或键盘输入。
- 不做虚拟键盘、中文输入法、自定义面部动作。
- 不做 PySide6 完整产品界面。
- 不做云端处理、账号系统、数据上传或视频录制。
- 不把识别成功率等同于产品适用性。

## 4. 交互与安全要求
- 程序启动后鼠标控制默认关闭。
- 只有用户主动启用后才移动光标。
- 预览窗口内提供清晰的控制状态和按键提示；例如按 C 开启/关闭控制，按 ESC 退出。若采用其他按键，必须在 README 中说明。
- 第一版只允许移动光标，不得发送鼠标按钮或键盘事件。
- 人脸丢失、检测置信度不足、摄像头断开或程序异常时，立即冻结光标并停止控制。
- 光标坐标始终限制在主屏幕有效范围内。
- 提供防止过度抖动的死区与平滑处理。
- 摄像头画面只在本地内存处理，不落盘、不上传。
- 用户应能用物理键盘随时停止 PoC；这是开发测试原型，不应宣称已可供无法使用键盘的终端用户独立使用。

## 5. 技术实现要求
- 先检查仓库、当前 Python 环境和 Windows 版本，不覆盖已有工作。
- 使用 Python 虚拟环境。
- 使用官方 MediaPipe Tasks Python API；核实当前 Windows x64 wheel 与 Python 版本兼容性。
- Face Landmarker 模型文件放入本地模型目录或按 README 下载，不提交未经许可的二进制模型。
- 摄像头采集优先使用 OpenCV。
- 鼠标移动采用明确、可测试的 Windows 输入适配层；若使用 SendInput，检查 API 返回值并处理失败。
- 将摄像头、追踪、姿态估计、校准、光标映射和安全开关拆分为清晰模块。
- 依赖版本固定，记录模型来源与许可。
- 如果 MediaPipe 在当前环境安装或运行失败，先报告真实错误与备选路线，不要静默切换成未经评估的技术。

## 6. 建议目录
src/handsfree_os/
  camera/
  vision/
  control/
  platform/
  app.py
tests/
models/                 # 模型文件按许可下载，不提交未获许可的模型
docs/
requirements.txt        # 或 pyproject.toml，依项目实际结构决定
README.md

Codex 可根据仓库实际结构调整，但需避免不必要的复杂化。

## 7. 验收标准
- [ ] 新环境按 README 步骤能够安装并启动。
- [ ] 摄像头打开成功，关闭时正确释放。
- [ ] 能实时显示人脸检测结果及头部姿态指标。
- [ ] 用户完成中立姿态校准后，头部左右/上下动作方向与光标移动方向一致。
- [ ] 灵敏度、死区和平滑参数可调整。
- [ ] 鼠标控制默认关闭，启用状态明确可见。
- [ ] 失脸或摄像头断开时光标立即冻结。
- [ ] 光标不越出屏幕范围。
- [ ] 全程没有自动点击或键盘输入。
- [ ] ESC 或约定的物理键盘操作可立即退出。
- [ ] 至少有姿态估计、映射和失脸安全逻辑的自动化测试；硬件依赖测试需注明手工验证步骤。
- [ ] Codex 汇报实际测试结果、已知问题、FPS/延迟观测值，不得编造测试通过。

## 8. 官方技术参考
- MediaPipe Python setup: https://developers.google.com/edge/mediapipe/solutions/setup_python
- Face Landmarker: https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker
- Windows SendInput: https://learn.microsoft.com/zh-cn/windows/win32/api/winuser/nf-winuser-sendinput
