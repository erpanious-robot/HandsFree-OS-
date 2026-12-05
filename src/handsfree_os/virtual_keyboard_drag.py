"""仅移动虚拟键盘窗口的头部停留拖动，不发送鼠标按键。"""
import math

class VirtualKeyboardDragController:
    def __init__(self, dwell_time=1.2, radius=10.0, max_gap=.25):
        self.dwell_time, self.radius, self.max_gap = dwell_time, radius, max_gap
        self.dragging = False
        self.wait_release = False
        self.anchor = self.started = self.last_time = None
        self.offset = None
        self.moved = False
        self.progress = 0.0

    def cancel(self):
        self.dragging = self.wait_release = self.moved = False
        self.anchor = self.started = self.last_time = self.offset = None
        self.progress = 0.0

    def update(self, now, position, keyboard, *, safe):
        if not safe or not keyboard.visible or not math.isfinite(now) or now < 0 or not all(math.isfinite(v) for v in position):
            self.cancel()
            return False
        if self.last_time is not None and (now <= self.last_time or now - self.last_time > self.max_gap):
            self.cancel()
            return False
        self.last_time = now
        if self.wait_release:
            if not keyboard.in_drag_handle(position):
                self.wait_release = False
                return False
            return True
        if not self.dragging and not keyboard.in_drag_handle(position):
            self.anchor = self.started = None
            self.progress = 0.0
            return False
        if self.dragging:
            keyboard.move_window((round(position[0] - self.offset[0]), round(position[1] - self.offset[1])))
            if not self.moved:
                if math.dist(position, self.anchor) <= self.radius:
                    return True
                self.moved = True
                self.anchor = self.started = None
        if self.anchor is None or math.dist(position, self.anchor) > self.radius:
            self.anchor, self.started, self.progress = tuple(position), now, 0.0
            return True
        self.progress = min(1.0, (now - self.started) / self.dwell_time)
        if self.progress >= 1:
            if not self.dragging:
                self.dragging = True
                self.offset = (position[0] - keyboard.origin[0], position[1] - keyboard.origin[1])
                self.moved = False
            else:
                self.dragging = False
                self.wait_release = True
            self.anchor, self.started, self.progress = tuple(position), now, 0.0
        return True
