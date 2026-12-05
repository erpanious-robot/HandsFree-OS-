"""No-activate Win32 keyboard with physical and coordinate hit testing."""
import ctypes
from ctypes import wintypes as W
import sys
import os
import time
from collections import deque
from .input_trace import new_trace, trace

BASE_KEYS = tuple('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') + ('SPACE', 'BACKSPACE', 'ENTER', 'CAPS', 'SLASH', 'CTRL', 'SHIFT')
IME_KEYS = ('IME_SWITCH', 'IME_MODE', 'IME_PUNCT', 'CAND_UP', 'CAND_DOWN')
SYMBOL_GROUPS = {
    '常用': '!@#$%&*+', '标点': '，。！？；：、…',
    '括号': '()[]{}〈〉', '数学': '±−×÷=≠≤≥', '特殊': '☆★※℃°→←♥',
}
SYMBOLS = tuple(dict.fromkeys(''.join(SYMBOL_GROUPS.values())))
KEYS = BASE_KEYS + IME_KEYS + SYMBOLS
LABELS = {'IME_SWITCH': '语言设置', 'IME_MODE': '中 / EN', 'IME_PUNCT': '符号',
          'CAND_UP': '↑', 'CAND_DOWN': '↓', 'BACKSPACE': '⌫', 'ENTER': '↵', 'CAPS': '⇪', 'SLASH': '/ ?', 'CTRL': 'Ctrl', 'SHIFT': 'Shift'}
COLS, CELL_W, CELL_H = 10, 77, 56
HEADER = 24
WIDTH, HEIGHT = COLS * CELL_W, HEADER + 5 * CELL_H


def layout(width=WIDTH):
    """矩形使用相同列宽按窗口宽度缩放，供绘制和命中检测共同使用。"""
    specs = [('IME_MODE', 0, 0, 1.45), ('IME_PUNCT', 1.45, 0, 1.45),
             ('CAND_UP', 2.9, 0, 1.45), ('CAND_DOWN', 4.35, 0, 1.45),
             ('SPACE', 5.8, 0, 4.2)]
    specs += [(key, i, 1, 1) for i, key in enumerate('1234567890')]
    specs += [(key, i, 2, 1) for i, key in enumerate('QWERTYUIOP')]
    specs += [('CAPS', 0, 3, 1.1)]
    specs += [(key, 1.1 + i * .86, 3, .86) for i, key in enumerate('ASDFGHJKL')]
    specs += [('ENTER', 8.84, 3, 1.16)]
    specs += [('CTRL', 0, 4, .9), ('SHIFT', .9, 4, .9)]
    specs += [(key, 1.8 + i * .9, 4, .9) for i, key in enumerate('ZXCVBNM')]
    specs += [('SLASH', 8.1, 4, .9), ('BACKSPACE', 9, 4, 1)]
    return {key: (round(round(x, 6) * width / COLS), HEADER + y * CELL_H,
                  round(round(x + span, 6) * width / COLS) - round(round(x, 6) * width / COLS), CELL_H)
            for key, x, y, span in specs}


def hit_test(position, origin, visible=True, width=WIDTH):
    if not visible:
        return None
    x, y = position[0] - origin[0], position[1] - origin[1]
    for key, (left, top, w, h) in layout(width).items():
        if left <= x < left + w and top <= y < top + h:
            return key
    return None


class PaintStruct(ctypes.Structure):
    _fields_ = [('hdc', W.HDC), ('erase', W.BOOL), ('rect', W.RECT),
                ('restore', W.BOOL), ('inc_update', W.BOOL), ('reserved', W.BYTE * 32)]


def rgb(r, g, b):
    return r | (g << 8) | (b << 16)


class VirtualKeyboard:
    def __init__(self):
        if sys.platform != 'win32':
            raise RuntimeError('虚拟键盘需要 Windows')
        self.api = ctypes.WinDLL('user32', use_last_error=True)
        self.gdi = ctypes.WinDLL('gdi32', use_last_error=True)
        self.api.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
        self.api.CreateWindowExW.restype = W.HWND
        self.api.SetLayeredWindowAttributes.argtypes = [W.HWND, W.DWORD, W.BYTE, W.DWORD]
        self.api.SetLayeredWindowAttributes.restype = W.BOOL
        self.api.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
        self.api.SetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_void_p]
        self.api.SetWindowLongPtrW.restype = ctypes.c_void_p
        self.api.CallWindowProcW.argtypes = [ctypes.c_void_p, W.HWND, W.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        self.api.CallWindowProcW.restype = ctypes.c_ssize_t
        self.api.BeginPaint.argtypes = [W.HWND, ctypes.POINTER(PaintStruct)]
        self.api.BeginPaint.restype = W.HDC
        self.api.EndPaint.argtypes = [W.HWND, ctypes.POINTER(PaintStruct)]
        self.api.InvalidateRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT), W.BOOL]
        self.api.FillRect.argtypes = [W.HDC, ctypes.POINTER(W.RECT), W.HBRUSH]
        self.api.DrawTextW.argtypes = [W.HDC, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.RECT), W.UINT]
        self.gdi.CreateSolidBrush.argtypes = [W.DWORD]
        self.gdi.CreateSolidBrush.restype = W.HBRUSH
        self.gdi.SelectObject.argtypes = [W.HDC, W.HANDLE]
        self.gdi.SelectObject.restype = W.HANDLE
        self.gdi.DeleteObject.argtypes = [W.HANDLE]
        self.gdi.RoundRect.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.gdi.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_int, W.DWORD, W.DWORD, W.DWORD, W.DWORD,
                                         W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR]
        self.gdi.CreateFontW.restype = W.HANDLE
        self.gdi.SetBkMode.argtypes = [W.HDC, ctypes.c_int]
        self.gdi.SetTextColor.argtypes = [W.HDC, W.DWORD]
        self.api.GetKeyState.argtypes = [ctypes.c_int]
        self.api.GetKeyState.restype = W.SHORT
        self.api.SetWindowRgn.argtypes = [W.HWND, W.HRGN, W.BOOL]
        self.api.SetWindowRgn.restype = ctypes.c_int
        self.gdi.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.gdi.CreateRoundRectRgn.restype = W.HRGN
        self.api.GetForegroundWindow.restype = W.HWND
        self.api.GetDlgCtrlID.argtypes = [W.HWND]
        self.api.GetDlgCtrlID.restype = ctypes.c_int
        self.api.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
        self.api.ScreenToClient.argtypes = [W.HWND, ctypes.POINTER(W.POINT)]
        self.api.ScreenToClient.restype = W.BOOL
        self.api.GetCursorPos.argtypes = [ctypes.POINTER(W.POINT)]
        self.api.WindowFromPoint.argtypes = [W.POINT]
        self.api.WindowFromPoint.restype = W.HWND
        self.api.GetWindowLongPtrW.argtypes = [W.HWND, ctypes.c_int]
        self.api.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        self.api.SetWindowTextW.argtypes = [W.HWND, W.LPCWSTR]
        self.api.SetCapture.argtypes = [W.HWND]
        self.api.SetCapture.restype = W.HWND
        self.api.ReleaseCapture.argtypes = []
        self.api.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
        self.api.DestroyWindow.argtypes = [W.HWND]
        self.api.GetSystemMetrics.argtypes = [ctypes.c_int]
        self.api.GetSystemMetrics.restype = ctypes.c_int
        self.width = min(WIDTH, self.api.GetSystemMetrics(0))
        if self.width <= 0:
            raise RuntimeError('无法读取屏幕宽度')
        self.rects = layout(self.width)
        self.symbols_visible = False
        self.origin = (max(0, (self.api.GetSystemMetrics(0) - self.width) // 2), max(0, self.api.GetSystemMetrics(1) - HEIGHT - 50))
        self.hwnd = self.api.CreateWindowExW(0x08080088, 'STATIC', '', 0x80000000, *self.origin, self.width, HEIGHT, None, None, None, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error() or 31)
        self.visible = False
        self.pending = deque()
        self.caps_on = bool(self.api.GetKeyState(0x14) & 1)
        self.sticky = set()
        self.ime_requested = None
        self.ime_width = .5
        self.progress_key = None
        self.progress = 0.0
        self.feedback_key = None
        self.feedback_kind = None
        self.feedback_until = 0.0
        self.children = {}
        self.child_procs = {}
        self.pressed = None
        self.drag_start = None
        self.press_target = None
        self.press_trace = None
        self.diagnostics = os.environ.get('HANDS_FREE_KEYBOARD_DIAGNOSTICS') == '1'
        self.old_proc = None
        callback = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, W.HWND, W.UINT, ctypes.c_size_t, ctypes.c_ssize_t)
        self._callback = callback(self._window_proc)
        self._child_callback = callback(self._child_proc)
        try:
            ctypes.set_last_error(0)
            self.old_proc = self.api.SetWindowLongPtrW(self.hwnd, -4, ctypes.cast(self._callback, ctypes.c_void_p))
            if not self.old_proc:
                raise ctypes.WinError(ctypes.get_last_error() or 31)
            if not self.api.SetLayeredWindowAttributes(self.hwnd, 0, 255, 2):
                raise RuntimeError('无法设置键盘窗口透明度')
            region = self.gdi.CreateRoundRectRgn(0, 0, self.width + 1, HEIGHT + 1, 22, 22)
            if not region:
                raise RuntimeError('无法创建键盘圆角区域')
            if not self.api.SetWindowRgn(self.hwnd, region, True):
                self.gdi.DeleteObject(region)
                raise RuntimeError('无法设置键盘圆角区域')
            for i, (key, (x, y, width, height)) in enumerate(self.rects.items()):
                child = self.api.CreateWindowExW(0, 'STATIC', LABELS.get(key, key), 0x50001101, x, y, width, height, self.hwnd, ctypes.c_void_p(i + 1), None, None)
                if not child:
                    raise RuntimeError('无法创建虚拟按键')
                self.children[int(child)] = key
                previous = self.api.SetWindowLongPtrW(child, -4, ctypes.cast(self._child_callback, ctypes.c_void_p))
                if not previous:
                    raise ctypes.WinError(ctypes.get_last_error() or 31)
                self.child_procs[int(child)] = previous
            self.symbol_children = {}
            for row, (category, symbols) in enumerate(SYMBOL_GROUPS.items()):
                for col, symbol in enumerate(symbols):
                    x = round((col + 1.5) * self.width / 10)
                    right = round((col + 2.5) * self.width / 10)
                    key = symbol
                    # 符号有重复时使用第一个位置，避免重复窗口与命中歧义。
                    if key in self.symbol_children:
                        continue
                    child = self.api.CreateWindowExW(0, 'STATIC', key, 0x40001101,
                        x, HEADER + row * CELL_H, right-x, CELL_H, self.hwnd, None, None, None)
                    if not child:
                        raise RuntimeError('无法创建符号按键')
                    self.children[int(child)] = key
                    self.symbol_children[key] = (int(child), x, HEADER + row * CELL_H, right-x, CELL_H)
                    previous = self.api.SetWindowLongPtrW(child, -4, ctypes.cast(self._child_callback, ctypes.c_void_p))
                    if not previous:
                        raise ctypes.WinError(ctypes.get_last_error() or 31)
                    self.child_procs[int(child)] = previous
            self.show()
            rect = W.RECT()
            self.api.GetWindowRect(self.hwnd, ctypes.byref(rect))
            self._log(f'created hwnd={self.hwnd} exstyle=0x{self.api.GetWindowLongPtrW(self.hwnd, -20):x} rect=({rect.left},{rect.top},{rect.right},{rect.bottom}) origin={self.origin}')
        except Exception:
            self.close()
            raise

    def _log(self, message):
        if self.diagnostics:
            print(f'[keyboard diagnostic] {message}', file=sys.stderr, flush=True)

    def _mouse_log(self, hwnd, message):
        if not self.diagnostics:
            return
        point = W.POINT()
        self.api.GetCursorPos(ctypes.byref(point))
        hit = self.api.WindowFromPoint(point)
        self._log(f'message={message} screen=({point.x},{point.y}) hwnd={hwnd} hit_hwnd={hit} control_id={self.api.GetDlgCtrlID(hwnd)} key={self.children.get(int(hwnd), 'parent')}')

    def _cursor_position(self):
        point = W.POINT()
        return (point.x, point.y) if self.api.GetCursorPos(ctypes.byref(point)) else None

    def _window_proc(self, hwnd, message, wparam, lparam):
        if message == 0x14:  # dark background, no focus changes
            brush = self.gdi.CreateSolidBrush(rgb(24, 33, 48))
            rect = W.RECT(0, 0, self.width, HEIGHT)
            self.api.FillRect(wparam, ctypes.byref(rect), brush)
            self.gdi.DeleteObject(brush)
            if self.symbols_visible:
                self.gdi.SetBkMode(wparam, 1)
                self.gdi.SetTextColor(wparam, rgb(210, 220, 230))
                for row, category in enumerate(SYMBOL_GROUPS):
                    if row == 0:
                        continue
                    label_rect = W.RECT(0, HEADER+row*CELL_H, round(1.5*self.width/10), HEADER+(row+1)*CELL_H)
                    self.api.DrawTextW(wparam, category, -1, ctypes.byref(label_rect), 0x01 | 0x04 | 0x20 | 0x800)
            handle_rect = W.RECT(0, 0, self.width, HEADER)
            handle_brush = self.gdi.CreateSolidBrush(rgb(48, 80, 108))
            self.api.FillRect(wparam, ctypes.byref(handle_rect), handle_brush)
            self.gdi.DeleteObject(handle_brush)
            self.gdi.SetBkMode(wparam, 1)
            self.gdi.SetTextColor(wparam, rgb(210, 229, 240))
            self.api.DrawTextW(wparam, '⋯  拖动键盘', -1, ctypes.byref(handle_rect), 0x01 | 0x04 | 0x20 | 0x800)
            return 1
        if message == 0x47:  # WM_WINDOWPOSCHANGED：记录系统拖动后的真实位置。
            rect = W.RECT()
            if self.api.GetWindowRect(hwnd, ctypes.byref(rect)):
                self.origin = (rect.left, rect.top)
        if message == 0x21:  # MA_NOACTIVATE: keep focus and deliver click
            return 3
        if message == 0x84:  # 拖动区也作为客户区，由窗口自行移动。
            return 1
        if message == 0x201:  # WM_LBUTTONDOWN
            y = ctypes.c_short((lparam >> 16) & 0xffff).value
            if 0 <= y < HEADER:
                cursor = self._cursor_position()
                if cursor is not None:
                    self.drag_start = (cursor, self.origin)
                    self.api.SetCapture(hwnd)
                return 0
        if message == 0x200 and self.drag_start is not None:
            cursor = self._cursor_position()
            if cursor is not None:
                start, origin = self.drag_start
                x = origin[0] + cursor[0] - start[0]
                y = origin[1] + cursor[1] - start[1]
                if not self.api.SetWindowPos(hwnd, None, x, y, 0, 0, 0x0015):
                    self.drag_start = None
                    self.api.ReleaseCapture()
                    self._log('无法移动键盘窗口')
            return 0
        if message == 0x202 and self.drag_start is not None:
            self.drag_start = None
            self.api.ReleaseCapture()
            return 0
        if message == 0x215:  # 鼠标捕获丢失时终止拖动。
            self.drag_start = None
        if message in (0x200, 0x201, 0x202):
            self._mouse_log(hwnd, {0x200: 'WM_MOUSEMOVE', 0x201: 'WM_LBUTTONDOWN', 0x202: 'WM_LBUTTONUP'}[message])
        return self.api.CallWindowProcW(self.old_proc, hwnd, message, wparam, lparam)

    def _child_proc(self, hwnd, message, wparam, lparam):
        key = self.children.get(int(hwnd))
        if message == 0x0f:
            self._paint_key(hwnd, key)
            return 0
        if message == 0x21:
            return 3
        if message == 0x84:
            return 1
        if message in (0x200, 0x201, 0x202):
            self._mouse_log(hwnd, {0x200: 'WM_MOUSEMOVE', 0x201: 'WM_LBUTTONDOWN', 0x202: 'WM_LBUTTONUP'}[message])
        if message == 0x201 and key:
            self.pressed = int(hwnd)
            self.press_trace = new_trace()
            trace(self.press_trace, 'physical_mouse', 'down', key=key, hwnd=hwnd)
            self.press_target = self.api.GetForegroundWindow()
            self.api.SetWindowTextW(hwnd, f'[ {LABELS.get(key, key)} ]')
            self.api.InvalidateRect(hwnd, None, True)
            self.api.SetCapture(hwnd)
            return 0
        if message == 0x215 and self.pressed == int(hwnd):  # WM_CAPTURECHANGED
            self.api.SetWindowTextW(hwnd, LABELS.get(key, key))
            self.api.InvalidateRect(hwnd, None, True)
            trace(self.press_trace, 'physical_mouse', 'blocked', reason='capture_changed')
            self.pressed = self.press_target = self.press_trace = None
        if message == 0x202 and self.pressed == int(hwnd):
            self.pressed = None
            self.api.ReleaseCapture()
            self.api.SetWindowTextW(hwnd, LABELS.get(key, key))
            self.api.InvalidateRect(hwnd, None, True)
            x = ctypes.c_short(lparam & 0xffff).value
            y = ctypes.c_short((lparam >> 16) & 0xffff).value
            if 0 <= x < (self.rects[key][2] if key in self.rects else self.symbol_children[key][3]) and 0 <= y < CELL_H:
                trace(self.press_trace, 'physical_mouse', 'up_queued', key=key, target=self.press_target)
                self.pending.append((key, self.press_target, self.press_trace))
                self._log(f'callback key={key} hwnd={hwnd} queued=True')
            else:
                self._log(f'callback key={key} hwnd={hwnd} queued=False (released outside)')
            self.press_target = self.press_trace = None
            return 0
        return self.api.CallWindowProcW(self.child_procs[int(hwnd)], hwnd, message, wparam, lparam)

    def _invalidate_key(self, key):
        for hwnd, name in self.children.items():
            if name == key:
                self.api.InvalidateRect(hwnd, None, True)
                break

    def _paint_key(self, hwnd, key):
        ps = PaintStruct()
        dc = self.api.BeginPaint(hwnd, ctypes.byref(ps))
        if not dc:
            return
        try:
            key_width = self.rects[key][2] if key in self.rects else self.symbol_children[key][3]
            rect = W.RECT(0, 0, key_width, CELL_H)
            bg = self.gdi.CreateSolidBrush(rgb(24, 33, 48))
            self.api.FillRect(dc, ctypes.byref(rect), bg)
            self.gdi.DeleteObject(bg)
            # 单元格边缘使用连续浅色线，避免圆角按键之间出现断线。
            line_brush = self.gdi.CreateSolidBrush(rgb(152, 169, 187))
            bottom = W.RECT(0, CELL_H-1, key_width, CELL_H)
            right_edge = W.RECT(key_width-1, 0, key_width, CELL_H)
            self.api.FillRect(dc, ctypes.byref(bottom), line_brush)
            self.api.FillRect(dc, ctypes.byref(right_edge), line_brush)
            self.gdi.DeleteObject(line_brush)
            color = (50, 65, 87) if key in IME_KEYS or key in ('SPACE', 'BACKSPACE', 'ENTER') else (40, 51, 68)
            if key in self.sticky:
                color = (65, 113, 156)
            if key == 'CAPS' and self.caps_on:
                color = (65, 113, 156)
            if self.progress_key == key:
                color = (48, 78, 112)
            if self.pressed == int(hwnd):
                color = (65, 113, 156)
            if self.feedback_key == key and time.monotonic() < self.feedback_until:
                color = (38, 117, 104) if self.feedback_kind == 'sent' else (155, 70, 65) if self.feedback_kind == 'error' else (98, 91, 133)
            brush = self.gdi.CreateSolidBrush(rgb(*color))
            old = self.gdi.SelectObject(dc, brush)
            inset = 5 if self.pressed == int(hwnd) else 3
            self.gdi.RoundRect(dc, inset, inset, key_width-inset, CELL_H-inset, 12, 12)
            self.gdi.SelectObject(dc, old)
            self.gdi.DeleteObject(brush)
            if self.progress_key == key and self.progress > 0:
                bar = W.RECT(8, CELL_H-8, 8+int((key_width-16)*self.progress), CELL_H-5)
                accent = self.gdi.CreateSolidBrush(rgb(92, 191, 229))
                self.api.FillRect(dc, ctypes.byref(bar), accent)
                self.gdi.DeleteObject(accent)
            self.gdi.SetBkMode(dc, 1)
            self.gdi.SetTextColor(dc, rgb(235, 242, 250))
            label = '字母' if key == 'IME_PUNCT' and self.symbols_visible else LABELS.get(key, key)
            font = self.gdi.CreateFontW(-17, 0, 0, 0, 500, 0, 0, 0, 1, 0, 0, 5, 0, 'Segoe UI')
            old_font = self.gdi.SelectObject(dc, font) if font else None
            if key == 'IME_MODE':
                # 无可靠目标输入法状态时，两部分保持同等样式；均保留同一 Shift 操作。
                divider = self.gdi.CreateSolidBrush(rgb(125, 145, 166))
                mid = int(key_width * self.ime_width)
                split = W.RECT(mid, 9, mid + 1, CELL_H - 9)
                self.api.FillRect(dc, ctypes.byref(split), divider)
                self.gdi.DeleteObject(divider)
                left = W.RECT(3, 2, mid, CELL_H - 2)
                right = W.RECT(mid + 1, 2, key_width - 3, CELL_H - 2)
                if self.ime_requested:
                    active = left if self.ime_requested == '中' else right
                    accent = self.gdi.CreateSolidBrush(rgb(64, 102, 143))
                    self.api.FillRect(dc, ctypes.byref(active), accent)
                    self.gdi.DeleteObject(accent)
                self.api.DrawTextW(dc, '中', -1, ctypes.byref(left), 0x01 | 0x04 | 0x20 | 0x800)
                self.api.DrawTextW(dc, 'EN', -1, ctypes.byref(right), 0x01 | 0x04 | 0x20 | 0x800)
            else:
                self.api.DrawTextW(dc, label, -1, ctypes.byref(rect), 0x01 | 0x04 | 0x20 | 0x800)
            if font:
                self.gdi.SelectObject(dc, old_font)
                self.gdi.DeleteObject(font)
        finally:
            self.api.EndPaint(hwnd, ctypes.byref(ps))

    def refresh_caps(self):
        current = bool(self.api.GetKeyState(0x14) & 1)
        if current != self.caps_on:
            self.caps_on = current
            self._invalidate_key('CAPS')

    def update_progress(self, position, progress):
        self.refresh_caps()
        if self.ime_requested:
            target = .6 if self.ime_requested == '中' else .4
            if abs(self.ime_width-target) > .001:
                self.ime_width += (target-self.ime_width)*.25
                self._invalidate_key('IME_MODE')
        key = self.key_at(position) if position is not None and progress >= 0 else None
        old = self.progress_key
        self.progress_key, self.progress = key, max(0.0, min(1.0, progress)) if key else 0.0
        if old != key:
            self._invalidate_key(old)
        self._invalidate_key(key)
        if self.feedback_key and time.monotonic() >= self.feedback_until:
            old, self.feedback_key = self.feedback_key, None
            self._invalidate_key(old)

    def sync_output_state(self, output, key, sent):
        old = self.sticky
        self.sticky = set(output.sticky)
        for name in old | self.sticky:
            self._invalidate_key(name)
        if key == 'IME_MODE' and sent and not output.dry_run:
            self.ime_requested = 'EN' if self.ime_requested == '中' else '中'
            self._invalidate_key('IME_MODE')

    def show_feedback(self, key, kind):
        old = self.feedback_key
        self.feedback_key, self.feedback_kind = key, kind
        self.feedback_until = time.monotonic() + .5
        self._invalidate_key(old)
        self._invalidate_key(key)

    def take_clicks(self):
        clicks = list(self.pending)
        self.pending.clear()
        return clicks

    def show(self):
        if not self.api.SetWindowPos(self.hwnd, ctypes.c_void_p(-1), *self.origin, self.width, HEIGHT, 0x0050):
            raise RuntimeError('无法显示虚拟键盘')
        self.visible = True

    def toggle(self):
        if self.visible:
            self.api.ShowWindow(self.hwnd, 0)
            self.visible = False
            self.pending.clear()
        else:
            self.show()

    def toggle_symbols(self):
        self.symbols_visible = not self.symbols_visible
        self.progress_key = None
        switch_hwnd = next(hwnd for hwnd, key in self.children.items() if key == 'IME_PUNCT')
        original = layout(self.width)['IME_PUNCT']
        self.rects['IME_PUNCT'] = (0, HEADER, original[2], original[3]) if self.symbols_visible else original
        x, y, w, h = self.rects['IME_PUNCT']
        if not self.api.SetWindowPos(switch_hwnd, None, x, y, w, h, 0x0014):
            raise RuntimeError('无法更新键盘页面切换按钮')
        for hwnd, key in self.children.items():
            if key in self.symbol_children:
                self.api.ShowWindow(hwnd, 4 if self.symbols_visible else 0)
            elif key != 'IME_PUNCT':
                self.api.ShowWindow(hwnd, 0 if self.symbols_visible else 4)
        self.api.InvalidateRect(self.hwnd, None, True)
        self.api.InvalidateRect(switch_hwnd, None, True)

    def client_position(self, position):
        if not self.visible:
            return None
        point = W.POINT(*position)
        if not self.api.ScreenToClient(self.hwnd, ctypes.byref(point)):
            raise RuntimeError('无法转换键盘屏幕坐标')
        return point.x, point.y

    def in_drag_handle(self, position):
        point = self.client_position(position)
        return point is not None and 0 <= point[0] < self.width and 0 <= point[1] < HEADER

    def move_window(self, position):
        # 不激活、不改变 Z 次序；保留拖动把手在主屏幕可见。
        width, height = self.api.GetSystemMetrics(0), self.api.GetSystemMetrics(1)
        x = max(0, min(max(0, width-self.width), position[0]))
        y = max(0, min(max(0, height-HEADER), position[1]))
        if not self.api.SetWindowPos(self.hwnd, None, x, y, 0, 0, 0x0015):
            raise RuntimeError('无法移动虚拟键盘')

    def contains(self, position):
        point = self.client_position(position)
        return point is not None and 0 <= point[0] < self.width and 0 <= point[1] < HEIGHT

    def key_at(self, position):
        point = self.client_position(position)
        if point is None:
            return None
        if self.symbols_visible:
            for key, (_, x, y, w, h) in self.symbol_children.items():
                if x <= point[0] < x+w and y <= point[1] < y+h:
                    return key
            x, y, w, h = self.rects['IME_PUNCT']
            if x <= point[0] < x+w and y <= point[1] < y+h:
                return 'IME_PUNCT'
            return None
        return hit_test(point, (0, 0), width=self.width)

    def close(self):
        if self.hwnd:
            # Restore subclass procedures before destroying controls and callbacks.
            for child, proc in self.child_procs.items():
                self.api.SetWindowLongPtrW(child, -4, proc)
            if self.old_proc:
                self.api.SetWindowLongPtrW(self.hwnd, -4, self.old_proc)
            self.api.DestroyWindow(self.hwnd)
            self.hwnd = None
        self.visible = False
