"""M1唯一按钮适配层：单次左键down/up；没有移动、右键或键盘接口。"""
import ctypes
from ctypes import wintypes as W
import sys
import time


class ClickConditionBlocked(Exception):
    """正常安全条件暂时不满足，只取消本次点击，不锁定输出也不退出程序。"""
    recoverable = True


class ClickExecutionFailed(RuntimeError):
    """Windows API / SendInput 执行失败，必须锁定点击输出并向用户报错。"""
    recoverable = False


class MouseInput(ctypes.Structure):
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD),
                ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class InputUnion(ctypes.Union):
    _fields_ = [('mi', MouseInput)]  # MOUSEINPUT是INPUT union最大成员，保留正确对齐。


class Input(ctypes.Structure):
    _fields_ = [('type', W.DWORD), ('u', InputUnion)]


class WindowsLeftClick:
    def __init__(self, api=None):
        if api is None:
            if sys.platform != 'win32':
                raise RuntimeError('真实点击仅支持Windows')
            self.api = ctypes.WinDLL('user32', use_last_error=True)
            self.api.SendInput.argtypes = [W.UINT, ctypes.POINTER(Input), ctypes.c_int]
            self.api.SendInput.restype = W.UINT
            self.api.GetAsyncKeyState.argtypes = [ctypes.c_int]
            self.api.GetAsyncKeyState.restype = W.SHORT
            self.api.GetSystemMetrics.argtypes = [ctypes.c_int]
            self.api.GetSystemMetrics.restype = ctypes.c_int
            self.api.GetDoubleClickTime.restype = W.UINT
        else:
            self.api = api
        self.last_click = None
        self.locked = False
        self.last_error = ''
        self.last_send_result = None

    @staticmethod
    def event(flag):
        value = Input()
        value.type = 0  # INPUT_MOUSE，绝不构造INPUT_KEYBOARD。
        value.u.mi.dwFlags = flag
        return value

    def click_left(self):
        self.last_send_result = None
        if self.locked:
            raise ClickExecutionFailed(f'点击输出已锁定：{self.last_error or "存在未解除的发送失败"}')
        if self.api.GetSystemMetrics(23):
            raise ClickConditionBlocked('交换鼠标按钮的配置尚未验证；取消本次点击')
        if any(self.api.GetAsyncKeyState(key) & 0x8000
               for key in (1, 2, 4, 5, 6, 16, 17, 18, 91, 92)):
            raise ClickConditionBlocked('鼠标按钮或修饰键仍被按住；取消本次点击')
        now = time.monotonic()
        if self.last_click is not None and now - self.last_click <= self.api.GetDoubleClickTime() / 1000:
            raise ClickConditionBlocked('仍在系统双击时间内；取消本次点击')
        events = (Input * 2)(self.event(0x0002), self.event(0x0004))
        sent = self.api.SendInput(2, events, ctypes.sizeof(Input))
        self.last_send_result = sent
        if sent != 2:
            self.locked = True
            if sent == 1:
                # 只补发释放，不重试按下；锁定输出，禁止继续真实点击。
                release = self.event(0x0004)
                if self.api.SendInput(1, ctypes.byref(release), ctypes.sizeof(Input)) != 1:
                    self.last_error = '部分点击且释放失败，请用物理鼠标释放左键'
                    raise ClickExecutionFailed(self.last_error)
                self.last_error = 'SendInput未完整发送单击（可能被UIPI阻止）；已补发释放并锁定输出'
                raise ClickExecutionFailed(self.last_error)
            self.last_error = 'SendInput发送失败（可能被UIPI阻止）；已锁定点击输出'
            raise ClickExecutionFailed(self.last_error)
        self.last_error = ''
        self.last_click = now
