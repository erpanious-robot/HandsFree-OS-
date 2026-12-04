"""Explicitly enabled single virtual-key down/up output; defaults to dry-run."""
import ctypes
from ctypes import wintypes as W
import os
import sys
from .virtual_keyboard import KEYS

VK = {key: ord(key) for key in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}
VK.update(SPACE=0x20, BACKSPACE=0x08, ENTER=0x0D)

class KeyboardInput(ctypes.Structure):
    _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', ctypes.c_size_t)]

class MouseInput(ctypes.Structure):
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD), ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', ctypes.c_size_t)]

class InputUnion(ctypes.Union):
    _fields_ = [('ki', KeyboardInput), ('mi', MouseInput)]

class Input(ctypes.Structure):
    _fields_ = [('type', W.DWORD), ('u', InputUnion)]

class WindowsKeyboardInput:
    def __init__(self, *, dry_run=True, api=None):
        if api is None:
            if sys.platform != 'win32':
                raise RuntimeError('键盘输入需要 Windows')
            api = ctypes.WinDLL('user32', use_last_error=True)
            api.GetForegroundWindow.restype = W.HWND
            api.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
            api.GetWindowThreadProcessId.restype = W.DWORD
            api.GetAsyncKeyState.argtypes = [ctypes.c_int]
            api.GetAsyncKeyState.restype = W.SHORT
            api.SendInput.argtypes = [W.UINT, ctypes.POINTER(Input), ctypes.c_int]
            api.SendInput.restype = W.UINT
        self.api, self.dry_run = api, dry_run
        self.locked = False
        self.last_error = ''
        self.count = 0

    def foreground(self):
        return self.api.GetForegroundWindow()

    def emit(self, key, expected_target=None):
        if self.locked:
            raise RuntimeError(self.last_error)
        try:
            if key not in KEYS:
                raise ValueError('不支持的虚拟按键')
            hwnd = self.api.GetForegroundWindow()
            if expected_target is not None and hwnd != expected_target:
                raise RuntimeError('倒计时期间目标窗口已改变')
            pid = W.DWORD()
            if not hwnd or not self.api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value or pid.value == os.getpid():
                raise RuntimeError('目标窗口无效或属于 HandsFree OS')
            if any(self.api.GetAsyncKeyState(v) & 0x8000 for v in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
                raise RuntimeError('修饰键被按住，取消键盘输入')
            if not self.dry_run:
                events = (Input * 2)()
                for i, flag in enumerate((0, 2)):
                    events[i].type = 1
                    events[i].u.ki.wVk = VK[key]
                    events[i].u.ki.dwFlags = flag
                sent = self.api.SendInput(2, events, ctypes.sizeof(Input))
                if sent != 2:
                    if sent == 1:
                        self.api.SendInput(1, ctypes.byref(events[1]), ctypes.sizeof(Input))
                    raise RuntimeError('SendInput 未完整发送按键；输出已锁定')
            self.count += 1
            return True
        except Exception as exc:
            self.locked, self.last_error = True, str(exc)
            raise
