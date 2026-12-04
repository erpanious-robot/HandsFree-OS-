"""Minimal no-activate, click-through Win32 keyboard and coordinate hit testing."""
import ctypes
from ctypes import wintypes as W
import sys

KEYS = tuple('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') + ('SPACE', 'BACKSPACE', 'ENTER')
COLS, CELL_W, CELL_H = 10, 70, 42
WIDTH, HEIGHT = COLS * CELL_W, 4 * CELL_H


def hit_test(position, origin, visible=True):
    if not visible:
        return None
    x, y = position[0] - origin[0], position[1] - origin[1]
    if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
        return None
    index = int(y // CELL_H) * COLS + int(x // CELL_W)
    return KEYS[index] if index < len(KEYS) else None


class VirtualKeyboard:
    def __init__(self):
        if sys.platform != 'win32':
            raise RuntimeError('虚拟键盘需要 Windows')
        self.api = ctypes.WinDLL('user32', use_last_error=True)
        self.api.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
        self.api.CreateWindowExW.restype = W.HWND
        self.api.SetLayeredWindowAttributes.argtypes = [W.HWND, W.DWORD, W.BYTE, W.DWORD]
        self.api.SetLayeredWindowAttributes.restype = W.BOOL
        self.api.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
        self.api.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
        self.api.DestroyWindow.argtypes = [W.HWND]
        self.api.GetSystemMetrics.argtypes = [ctypes.c_int]
        self.api.GetSystemMetrics.restype = ctypes.c_int
        self.origin = (max(0, (self.api.GetSystemMetrics(0) - WIDTH) // 2), max(0, self.api.GetSystemMetrics(1) - HEIGHT - 50))
        self.hwnd = self.api.CreateWindowExW(0x080800A8, 'STATIC', '', 0x80000000, *self.origin, WIDTH, HEIGHT, None, None, None, None)
        if not self.hwnd:
            raise ctypes.WinError(ctypes.get_last_error() or 31)
        self.visible = False
        try:
            if not self.api.SetLayeredWindowAttributes(self.hwnd, 0, 245, 2):
                raise RuntimeError('无法设置键盘窗口透明度')
            for i, key in enumerate(KEYS):
                child = self.api.CreateWindowExW(0x20, 'STATIC', key, 0x50001001, (i % COLS)*CELL_W, (i // COLS)*CELL_H, CELL_W, CELL_H, self.hwnd, None, None, None)
                if not child:
                    raise RuntimeError('无法创建虚拟按键')
            self.show()
        except Exception:
            self.close()
            raise

    def show(self):
        if not self.api.SetWindowPos(self.hwnd, ctypes.c_void_p(-1), *self.origin, WIDTH, HEIGHT, 0x0050):
            raise RuntimeError('无法显示虚拟键盘')
        self.visible = True

    def toggle(self):
        if self.visible:
            self.api.ShowWindow(self.hwnd, 0)
            self.visible = False
        else:
            self.show()

    def key_at(self, position):
        return hit_test(position, self.origin, self.visible)

    def close(self):
        if self.hwnd:
            self.api.DestroyWindow(self.hwnd)
            self.hwnd = None
        self.visible = False
