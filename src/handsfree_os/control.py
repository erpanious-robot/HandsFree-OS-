"""Motion-Gated Head Offset Control：运动开门，偏角定速度。"""
import math


class Controller:
    def __init__(self, sensitivity=35.0, offset_deadzone=2.0, smoothing=0.12,
                 motion_start_threshold=2.0, motion_stop_threshold=1.0):
        self.configure(sensitivity, offset_deadzone, smoothing,
                       motion_start_threshold, motion_stop_threshold)
        self.neutral = None
        self.enabled = False
        self.reset_motion()

    def configure(self, sensitivity, offset_deadzone, smoothing, motion_start_threshold,
                  motion_stop_threshold):
        values = (sensitivity, offset_deadzone, smoothing, motion_start_threshold, motion_stop_threshold)
        if not all(math.isfinite(v) for v in values):
            raise ValueError("参数必须有限")
        if not (1 <= sensitivity <= 100 and 0 <= offset_deadzone <= 15
                and .01 <= smoothing <= 1
                and 0 <= motion_stop_threshold < motion_start_threshold <= 50
                and motion_start_threshold > 0):
            raise ValueError("控制参数超出范围")
        self.sensitivity, self.offset_deadzone, self.smoothing = sensitivity, offset_deadzone, smoothing
        self.motion_start_threshold = motion_start_threshold
        self.motion_stop_threshold = motion_stop_threshold

    def reset_motion(self):
        self.previous = None
        self.filtered = (0.0, 0.0)
        self.active = (False, False)
        self.remainder = (0.0, 0.0)

    def pause(self):
        self.enabled = False
        self.reset_motion()

    def freeze(self):
        self.pause()
        self.neutral = None

    @staticmethod
    def valid_pose(pose):
        return pose is not None and all(math.isfinite(v) and abs(v) <= 55
                                        for v in (pose.yaw, pose.pitch))

    def calibrate(self, pose):
        self.freeze()
        if self.valid_pose(pose):
            self.neutral = pose

    def toggle(self):
        if self.enabled:
            self.pause()
        elif self.neutral is not None:
            self.reset_motion()
            self.enabled = True

    def step(self, pose, age, timestamp, position, size, invert_x=True, invert_y=False):
        if (not self.valid_pose(pose) or not math.isfinite(age) or not 0 <= age <= .25
                or not math.isfinite(timestamp) or timestamp < 0):
            self.freeze()
            return None
        if not self.enabled or self.neutral is None:
            return None
        previous = self.previous
        if previous is None:
            self.previous = (pose, timestamp)
            return None
        old_pose, old_time = previous
        dt = timestamp - old_time
        if dt == 0:
            return None  # 同一摄像头帧不重复积分，也不改变基线。
        if not .001 <= dt <= .25:
            self.freeze()
            return None
        velocity = ((pose.yaw - old_pose.yaw) / dt, (pose.pitch - old_pose.pitch) / dt)
        if any(abs(v) > 300 for v in velocity):
            self.freeze()
            return None
        self.previous = (pose, timestamp)
        alpha = 1 - math.exp(-dt / self.smoothing)
        offsets = (pose.yaw - self.neutral.yaw, pose.pitch - self.neutral.pitch)
        speeds, active, residual, target = [], [], [], []
        for v, offset, old_speed, moving, fraction, reverse, p, limit in zip(
                velocity, offsets, self.filtered, self.active, self.remainder,
                (invert_x, invert_y), position, size):
            moving = (abs(v) > self.motion_stop_threshold + 1e-9 if moving
                      else abs(v) >= self.motion_start_threshold - 1e-9)
            if not moving or abs(offset) <= self.offset_deadzone:
                speed, fraction = 0.0, 0.0  # 硬停止：清空滤波速度与亚像素余量。
                point = max(0, min(limit - 1, round(p)))
            else:
                raw = math.copysign(self.sensitivity * (abs(offset) - self.offset_deadzone), offset)
                raw = max(-1000.0, min(1000.0, raw * (-1 if reverse else 1)))
                if old_speed * raw < 0:
                    old_speed, fraction = 0.0, 0.0
                speed = old_speed + alpha * (raw - old_speed)
                exact = max(0, min(limit - 1, p + speed * dt + fraction))
                point = round(exact)
                fraction = exact - point
            speeds.append(speed)
            active.append(moving)
            residual.append(fraction)
            target.append(point)
        self.filtered, self.active, self.remainder = tuple(speeds), tuple(active), tuple(residual)
        if not any(speeds) or tuple(target) == tuple(position):
            return None
        return tuple(target)
