"""校准、速度映射和故障关闭状态机，不接触操作系统。"""
import math
from .vision import Pose


class Controller:
    def __init__(self, sensitivity=35.0, deadzone=2.0, smoothing=0.12):
        if not all(math.isfinite(v) for v in (sensitivity, deadzone, smoothing)):
            raise ValueError("参数必须有限")
        if not (1 <= sensitivity <= 100 and 0 <= deadzone <= 15 and 0.01 <= smoothing <= 1):
            raise ValueError("控制参数超出范围")
        self.sensitivity, self.deadzone, self.smoothing = sensitivity, deadzone, smoothing
        self.neutral = None
        self.enabled = False
        self.filtered = (0.0, 0.0)

    def freeze(self):
        self.enabled = False
        self.neutral = None
        self.filtered = (0.0, 0.0)

    def calibrate(self, pose):
        self.freeze()
        if pose and all(math.isfinite(v) for v in (pose.yaw, pose.pitch)):
            self.neutral = pose

    def toggle(self):
        if self.neutral is not None:
            self.enabled = not self.enabled
            self.filtered = (0.0, 0.0)

    def step(self, pose, age, dt, position, size, invert_x=False, invert_y=False):
        if (pose is None or not all(math.isfinite(v) for v in (pose.yaw, pose.pitch, age, dt))
                or age < 0 or age > 0.25 or not 0 < dt <= 0.25):
            self.freeze()
            return None
        if not self.enabled or self.neutral is None:
            return None
        offsets = (pose.yaw - self.neutral.yaw, pose.pitch - self.neutral.pitch)
        alpha = 1 - math.exp(-dt / self.smoothing)
        speeds = []
        for offset, previous, reverse in zip(offsets, self.filtered, (invert_x, invert_y)):
            # 中立死区立即停止，不让旧滤波速度残留导致漂移。
            speed = 0.0 if abs(offset) <= self.deadzone else math.copysign(
                min((abs(offset) - self.deadzone) * self.sensitivity, 1000), offset)
            speed *= -1 if reverse else 1
            speeds.append(0.0 if speed == 0 else previous + alpha * (speed - previous))
        self.filtered = tuple(speeds)
        return tuple(max(0, min(limit - 1, round(p + speed * dt)))
                     for p, speed, limit in zip(position, speeds, size))
