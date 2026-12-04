"""Motion-Gated Head Offset Control：运动开门，偏角定速度。"""
import math
from .tracking import TrackingStatus, pose_status


class Controller:
    def __init__(self, sensitivity=35.0, offset_deadzone=2.0, smoothing=0.12,
                 motion_start_threshold=2.0, motion_stop_threshold=1.0, *,
                 vertical_sensitivity=None, vertical_offset_deadzone=1.5,
                 vertical_motion_start_threshold=1.5, vertical_motion_stop_threshold=.8):
        self.configure(sensitivity, offset_deadzone, smoothing,
                       motion_start_threshold, motion_stop_threshold)
        self.configure_vertical(sensitivity * 1.3 if vertical_sensitivity is None else vertical_sensitivity,
                                vertical_offset_deadzone, vertical_motion_start_threshold,
                                vertical_motion_stop_threshold)
        self.tracking_status = TrackingStatus.FACE_NOT_FOUND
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

    def configure_vertical(self, sensitivity, offset_deadzone, start, stop):
        if (not all(math.isfinite(v) for v in (sensitivity, offset_deadzone, start, stop))
                or not (1 <= sensitivity <= 200 and 0 <= offset_deadzone <= 15
                        and 0 <= stop < start <= 50)):
            raise ValueError('垂直控制参数超出范围')
        self.vertical_sensitivity = sensitivity
        self.vertical_offset_deadzone = offset_deadzone
        self.vertical_motion_start_threshold = start
        self.vertical_motion_stop_threshold = stop

    def update_tracking(self, status):
        self.tracking_status = status
        if status == TrackingStatus.POSE_OUT_OF_RANGE:
            self.pause()
        elif status != TrackingStatus.TRACKING_OK:
            self.freeze()

    def pause(self):
        self.enabled = False
        self.reset_motion()

    def freeze(self):
        self.pause()
        self.neutral = None

    @staticmethod
    def valid_pose(pose):
        return pose_status(pose) == TrackingStatus.TRACKING_OK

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

    def step(self, pose, age, timestamp, position, size, invert_x=True, invert_y=False,
             status=None):
        if (not math.isfinite(age) or not 0 <= age <= .25
                or not math.isfinite(timestamp) or timestamp < 0):
            self.update_tracking(TrackingStatus.POSE_INVALID)
            return None
        state = pose_status(pose) if status in (None, TrackingStatus.TRACKING_OK) else status
        self.update_tracking(state)
        if state != TrackingStatus.TRACKING_OK:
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
            self.update_tracking(TrackingStatus.POSE_INVALID)
            return None
        velocity = ((pose.yaw - old_pose.yaw) / dt, (pose.pitch - old_pose.pitch) / dt)
        if any(abs(v) > 300 for v in velocity):
            self.update_tracking(TrackingStatus.POSE_INVALID)
            return None
        self.previous = (pose, timestamp)
        alpha = 1 - math.exp(-dt / self.smoothing)
        offsets = (pose.yaw - self.neutral.yaw, pose.pitch - self.neutral.pitch)
        speeds, active, residual, target = [], [], [], []
        parameters = ((self.sensitivity, self.offset_deadzone, self.motion_start_threshold, self.motion_stop_threshold),
                      (self.vertical_sensitivity, self.vertical_offset_deadzone,
                       self.vertical_motion_start_threshold, self.vertical_motion_stop_threshold))
        for v, offset, old_speed, moving, fraction, reverse, p, limit, params in zip(
                velocity, offsets, self.filtered, self.active, self.remainder,
                (invert_x, invert_y), position, size, parameters):
            gain, deadzone, start, stop = params
            moving = (abs(v) > stop + 1e-9 if moving else abs(v) >= start - 1e-9)
            if not moving or abs(offset) <= deadzone:
                speed, fraction = 0.0, 0.0  # 硬停止：清空滤波速度与亚像素余量。
                point = max(0, min(limit - 1, round(p)))
            else:
                raw = math.copysign(gain * (abs(offset) - deadzone), offset)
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
