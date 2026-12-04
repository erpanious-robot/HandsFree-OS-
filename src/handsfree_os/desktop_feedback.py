"""标准Win32提示和只读全局紧急暂停键，无第三方UI依赖，不拦截任何键盘输入。"""
import ctypes
from ctypes import wintypes as W
import time

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_F12 = 0x7B


class GlobalEmergencyPause:
    """使用 GetAsyncKeyState 只读监听 Ctrl+Alt+F12，绝不拦截或消费系统键盘输入。"""

    def __init__(self, debounce_seconds=0.25, api=None):
        self.debounce_seconds = debounce_seconds
        if api is None:
            self.api = ctypes.WinDLL('user32', use_last_error=True)
            self.api.GetAsyncKeyState.argtypes = [ctypes.c_int]
            self.api.GetAsyncKeyState.restype = W.SHORT
        else:
            self.api = api
        self._was_pressed = False
        self._last_trigger = -1.0

    def _is_combo_down(self):
        return bool(
            (self.api.GetAsyncKeyState(VK_CONTROL) & 0x8000)
            and (self.api.GetAsyncKeyState(VK_MENU) & 0x8000)
            and (self.api.GetAsyncKeyState(VK_F12) & 0x8000)
        )

    def poll(self, now=None):
        """边沿检测 + 防抖：仅在组合键从未按下变为按下且超过防抖间隔时返回 True。"""
        current = time.monotonic() if now is None else now
        pressed = self._is_combo_down()
        triggered = False
        if pressed and not self._was_pressed:
            if self._last_trigger < 0 or (current - self._last_trigger) >= self.debounce_seconds:
                self._last_trigger = current
                triggered = True
        self._was_pressed = pressed
        return triggered

    def close(self):
        pass


class CursorHint:
    def __init__(self):
        self.api = ctypes.WinDLL('user32', use_last_error=True)
        self.api.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD,
                                            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                            W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
        self.api.CreateWindowExW.restype = W.HWND
        self.api.SetLayeredWindowAttributes.argtypes = [W.HWND, W.DWORD, W.BYTE, W.DWORD]
        self.api.SetLayeredWindowAttributes.restype = W.BOOL
        self.api.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, W.UINT]
        self.api.SetWindowPos.restype = W.BOOL
        self.api.SetWindowTextW.argtypes = [W.HWND, W.LPCWSTR]
        self.api.InvalidateRect.argtypes = [W.HWND, W.LPVOID, W.BOOL]
        self.api.InvalidateRect.restype = W.BOOL
        self.api.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
        self.api.UpdateWindow.argtypes = [W.HWND]
        self.api.DestroyWindow.argtypes = [W.HWND]
        # TOPMOST | TOOLWINDOW | NOACTIVATE | LAYERED | TRANSPARENT。
        self.hwnd = self.api.CreateWindowExW(0x080800A8, 'STATIC', '', 0x80800001,
                                              0, 0, 250, 32, None, None, None, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error() or 31)
        if not self.api.SetLayeredWindowAttributes(self.hwnd, 0, 230, 2):
            self.close()
            raise RuntimeError('无法创建透明光标提示')

    def show(self, text, position, size):
        x, y = position
        width, height = min(250, size[0]), min(32, size[1])
        x, y = max(0, min(size[0] - width, x + 20)), max(0, min(size[1] - height, y + 20))
        self.api.SetWindowTextW(self.hwnd, text)
        if not self.api.SetWindowPos(self.hwnd, ctypes.c_void_p(-1), x, y, width, height, 0x0050):
            raise RuntimeError('无法更新光标提示')
        self.api.InvalidateRect(self.hwnd, None, True)
        self.api.UpdateWindow(self.hwnd)

    def hide(self):
        self.api.ShowWindow(self.hwnd, 0)

    def close(self):
        if self.hwnd:
            self.api.DestroyWindow(self.hwnd)
            self.hwnd = None
