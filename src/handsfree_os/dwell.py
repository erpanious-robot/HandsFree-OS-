"""纯停留点击状态机；默认关闭，无操作系统调用。"""
from dataclasses import dataclass
from enum import Enum
import math


@dataclass(frozen=True)
class DwellConfig:
    dwell_time: float = 1.2
    cursor_stability_radius: float = 10.0
    rearm_distance: float = 20.0
    max_sample_gap: float = .25

    def __post_init__(self):
        values = (self.dwell_time, self.cursor_stability_radius, self.rearm_distance, self.max_sample_gap)
        if (not all(math.isfinite(v) for v in values) or not .2 <= self.dwell_time <= 60
                or not 0 < self.cursor_stability_radius < self.rearm_distance
                or not 0 < self.max_sample_gap <= .25):
            raise ValueError('无效停留参数：重启距离须大于稳定半径，时间须有效')


class DwellState(str, Enum):
    OFF = 'OFF'
    WAITING_STABLE = 'WAITING_STABLE'
    COUNTING = 'COUNTING'
    CLICKED = 'CLICKED'
    WAITING_REARM = 'WAITING_REARM'
    CANCELLED = 'CANCELLED'


class DwellClickController:
    def __init__(self, config=None):
        self.config = config or DwellConfig()
        self.enabled = False
        self.state = DwellState.OFF
        self.click_anchor = None
        self.anchor = self.started = self.last_time = None
        self.elapsed = 0.0
        self.reason = ''
        self.pending_click = False

    @property
    def progress(self):
        return min(1.0, self.elapsed / self.config.dwell_time)

    @property
    def remaining(self):
        return max(0.0, self.config.dwell_time - self.elapsed)

    def cancel(self, reason='Safety event'):
        self.anchor = self.started = self.last_time = None
        self.elapsed = 0.0
        self.pending_click = False
        self.reason = reason
        self.state = DwellState.CANCELLED if self.enabled else DwellState.OFF
        # click_anchor不能清除：暂停/关开D/重新校准都不能绕过防重复锁。

    def toggle(self):
        self.enabled = not self.enabled
        self.cancel('Dwell toggled')
        if self.enabled:
            self.state = DwellState.WAITING_STABLE

    def update(self, now, position, *, movement_enabled, tracking_ok, camera_ok):
        self.pending_click = False
        if not self.enabled:
            self.cancel('Dwell OFF')
            return False
        if not (movement_enabled and tracking_ok and camera_ok):
            self.cancel('Movement paused / tracking or camera invalid')
            return False
        if (not math.isfinite(now) or now < 0 or len(position) != 2
                or not all(math.isfinite(v) for v in position)):
            self.cancel('Invalid time or cursor position')
            return False
        if self.last_time is not None:
            dt = now - self.last_time
            if dt == 0:
                return False
            if not 0 < dt <= self.config.max_sample_gap:
                self.cancel('Clock discontinuity / observation gap')
                return False
        self.last_time = now
        if self.click_anchor is not None:
            if math.dist(position, self.click_anchor) < self.config.rearm_distance:
                self.state = DwellState.WAITING_REARM
                return False
            self.click_anchor = None
            self.anchor = self.started = None
            self.elapsed = 0.0
        if self.anchor is None:
            self.anchor, self.started = tuple(position), now
            self.state = DwellState.COUNTING
            self.reason = ''
            return False
        if math.dist(position, self.anchor) > self.config.cursor_stability_radius:
            self.cancel('Cursor moved outside stability radius')
            return False
        self.elapsed = now - self.started
        self.state = DwellState.COUNTING
        if self.elapsed + 1e-9 < self.config.dwell_time:
            return False
        self.elapsed = self.config.dwell_time
        self.click_anchor = tuple(position)
        self.anchor = self.started = None
        self.state = DwellState.CLICKED
        self.pending_click = True
        return True

    def take_click_request(self):
        pending = self.pending_click
        self.pending_click = False
        return pending

    def cancel_if_unstable(self, position):
        if self.anchor is not None and math.dist(position, self.anchor) > self.config.cursor_stability_radius:
            self.cancel('Cursor moved between camera frames')


class DwellClickOutput:
    """dry-run从不调用按键适配器；真实输出还必须通过调用方安全门。"""
    def __init__(self, *, dry_run=True, left_click=None):
        if not dry_run and left_click is None:
            raise ValueError('真实点击需要独立适配器')
        self.dry_run, self.left_click = dry_run, left_click
        self.count = 0
        self.locked = False
        self.last_error = ''

    def lock(self, reason):
        self.locked = True
        self.last_error = str(reason)

    def emit(self, *, triggered, enabled, safe):
        if self.locked or not (triggered and enabled and safe):
            return False
        if not self.dry_run:
            try:
                self.left_click()
            except Exception as exc:
                if getattr(exc, 'recoverable', False):
                    self.last_error = str(exc)
                    return False
                self.locked = True
                self.last_error = str(exc)
                raise
        self.last_error = ''
        self.count += 1
        return True
