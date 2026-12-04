"""仅提供鼠标位置读写；不提供按钮、拖动或键盘输入接口。"""
import ctypes
from ctypes import wintypes
import sys


class Cursor:
    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("此 PoC 仅支持 Windows")
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self.api.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        self.api.SetCursorPos.restype = wintypes.BOOL
        self.api.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.api.GetCursorPos.restype = wintypes.BOOL
        self.api.GetSystemMetrics.argtypes = [ctypes.c_int]
        self.api.GetSystemMetrics.restype = ctypes.c_int
        # 尽早启用物理像素坐标；若宿主已指定 DPI 模式，保留宿主设置。
        self.api.SetProcessDPIAware()

    def size(self):
        size = self.api.GetSystemMetrics(0), self.api.GetSystemMetrics(1)
        if min(size) <= 0:
            raise RuntimeError("无法读取主屏幕尺寸")
        return size

    def position(self):
        p = wintypes.POINT()
        if not self.api.GetCursorPos(ctypes.byref(p)):
            raise ctypes.WinError(ctypes.get_last_error() or 31)
        return p.x, p.y

    def move(self, point):
        w, h = self.size()
        x, y = point
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError("光标超出主屏幕范围")
        if not self.api.SetCursorPos(x, y):
            raise ctypes.WinError(ctypes.get_last_error() or 31)
