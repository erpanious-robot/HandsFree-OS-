"""Explicitly enabled single virtual-key down/up output; defaults to dry-run."""
import ctypes
from ctypes import wintypes as W
import os
import sys
from .virtual_keyboard import KEYS, SYMBOLS
from .input_trace import trace

VK = {key: ord(key) for key in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}
VK.update(SPACE=0x20, BACKSPACE=0x08, ENTER=0x0D, CAPS=0x14, SLASH=0xBF)
KEY_SEQUENCES = {key: (vk,) for key, vk in VK.items()}
KEY_SEQUENCES.update(IME_SWITCH=(0x5B, 0x20), IME_MODE=(0x10,),
                     IME_PUNCT=(0x11, 0xBE), CAND_UP=(0x26,), CAND_DOWN=(0x28,))
EXTENDED_KEYS = {0x5B, 0x26, 0x28}


def key_event(vk, *, release=False):
    event = Input()
    event.type = 1
    event.u.ki.wVk = vk
    event.u.ki.dwFlags = (1 if vk in EXTENDED_KEYS else 0) | (2 if release else 0)
    return event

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
            api.GetKeyboardLayout.argtypes = [W.DWORD]
            api.GetKeyboardLayout.restype = W.HANDLE
            api.VkKeyScanExW.argtypes = [W.WCHAR, W.HANDLE]
            api.VkKeyScanExW.restype = W.SHORT
            api.IsWindow.argtypes = [W.HWND]
            api.IsWindow.restype = W.BOOL
            api.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
            api.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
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
        self.last_send_result = None
        self.sticky = set()
        self.external_target = None
        self.external_pid = None
        self.external_snapshot = None

    def foreground(self):
        return self.api.GetForegroundWindow()

    def window_identity(self, hwnd):
        valid = bool(hwnd and self.api.IsWindow(hwnd))
        pid = W.DWORD()
        tid = self.api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) if valid else 0
        title = ctypes.create_unicode_buffer(512)
        cls = ctypes.create_unicode_buffer(256)
        diagnostic = os.environ.get('HANDS_FREE_KEYBOARD_DIAGNOSTICS') == '1'
        if diagnostic and valid and hasattr(self.api, 'GetWindowTextW'):
            self.api.GetWindowTextW(hwnd, title, len(title))
            self.api.GetClassNameW(hwnd, cls, len(cls))
        process = ''
        if diagnostic and valid and pid.value and sys.platform == 'win32':
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
            kernel.OpenProcess.restype = W.HANDLE
            kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
            kernel.CloseHandle.argtypes = [W.HANDLE]
            handle = kernel.OpenProcess(0x1000, False, pid.value)
            if handle:
                try:
                    path = ctypes.create_unicode_buffer(32768)
                    length = W.DWORD(len(path))
                    if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length)):
                        process = os.path.basename(path.value)
                finally:
                    kernel.CloseHandle(handle)
        return dict(hwnd=hwnd, valid=valid, pid=pid.value, tid=tid, own=pid.value == os.getpid(),
                    title=title.value, window_class=cls.value, process=process)

    def observe_target(self, hwnd=None):
        """只记住当前前台的外部窗口；自身窗口不能覆盖它。"""
        hwnd = self.foreground() if hwnd is None else hwnd
        info = self.window_identity(hwnd)
        if info['valid'] and info['tid'] and info['pid'] and not info['own']:
            if self.external_target != hwnd:
                self.external_target, self.external_pid = hwnd, info['pid']
                self.external_snapshot = dict(info)
                trace('focus', 'system', 'target_saved', **info)
        return info

    def emit(self, key, expected_target=None, trace_id=None, source='keyboard'):
        self.last_send_result = None
        if self.locked:
            raise RuntimeError(self.last_error)
        try:
            if key not in KEYS:
                raise ValueError('不支持的虚拟按键')
            hwnd = self.api.GetForegroundWindow()
            info = self.window_identity(hwnd)
            target_info = self.window_identity(expected_target) if expected_target else None
            snapshot = self.external_snapshot
            trace(trace_id, source, 'gate_comparison', expected_hwnd=expected_target,
                  actual_foreground=hwnd, saved=snapshot, current_foreground=info,
                  current_target=target_info, hwnd_equal=hwnd == expected_target,
                  pid_equal=bool(snapshot and target_info and snapshot['pid'] == target_info['pid']))
            if expected_target is None:
                raise RuntimeError('未指定已确认的外部目标窗口')
            if self.external_target is None or snapshot is None:
                raise RuntimeError('尚未保存有效的外部目标窗口')
            if expected_target != self.external_target:
                raise RuntimeError('请求目标与已保存目标的 HWND 不一致')
            if not target_info['valid']:
                raise RuntimeError('保存的目标窗口句柄已失效')
            if not target_info['tid'] or not target_info['pid']:
                raise RuntimeError('无法获取目标窗口进程')
            if target_info['own']:
                raise RuntimeError('目标窗口属于 HandsFree OS 进程')
            if self.external_pid != target_info['pid']:
                raise RuntimeError('目标窗口进程已改变')
            if snapshot['tid'] != target_info['tid']:
                raise RuntimeError('目标窗口所属线程已改变')
            if not hwnd:
                raise RuntimeError('发送时没有前台窗口')
            if hwnd != expected_target:
                raise RuntimeError(f'发送时前台 HWND 不匹配：目标={expected_target} 实际={hwnd}')
            if key == 'SLASH':
                layout_handle = self.api.GetKeyboardLayout(target_info['tid'])
                mapping = self.api.VkKeyScanExW('/', layout_handle)
                if mapping != 0xBF:
                    raise RuntimeError('当前目标键盘布局的斜杠不是无修饰的 VK_OEM_2，已安全阻止')
            if any(self.api.GetAsyncKeyState(v) & 0x8000 for v in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
                raise RuntimeError('修饰键被按住，取消键盘输入')
            if key in ('CTRL', 'SHIFT'):
                if key in self.sticky:
                    self.sticky.remove(key)
                else:
                    self.sticky.add(key)
                return True
            if not self.dry_run:
                final_hwnd = self.api.GetForegroundWindow()
                trace(trace_id, source, 'pre_send_foreground', target=expected_target, foreground=final_hwnd)
                if final_hwnd != expected_target:
                    raise RuntimeError(f'发送前前台 HWND 发生变化：目标={expected_target} 实际={final_hwnd}')
                if key in SYMBOLS:
                    if self.sticky:
                        raise RuntimeError('符号输入不支持待组合修饰键')
                    events = (Input * 2)()
                    for index, flag in enumerate((4, 6)):
                        events[index].type = 1
                        events[index].u.ki.wScan = ord(key)
                        events[index].u.ki.dwFlags = flag
                    sent = self.api.SendInput(2, events, ctypes.sizeof(Input))
                    self.last_send_result = sent
                    if sent != 2:
                        if sent == 1 and self.api.SendInput(1, ctypes.byref(events[1]), ctypes.sizeof(Input)) != 1:
                            raise RuntimeError('符号释放失败；输出已锁定')
                        raise RuntimeError('符号发送不完整；输出已锁定')
                    self.sticky.clear()
                    self.count += 1
                    return True
                modifiers = tuple(v for name, v in (('CTRL', 0x11), ('SHIFT', 0x10)) if name in self.sticky)
                keys = modifiers + KEY_SEQUENCES[key]
                if len(keys) != len(set(keys)):
                    raise RuntimeError('修饰键与功能键冲突')
                sequence = [key_event(vk) for vk in keys] + [key_event(vk, release=True) for vk in reversed(keys)]
                events = (Input * len(sequence))(*sequence)
                sent = self.api.SendInput(len(sequence), events, ctypes.sizeof(Input))
                self.last_send_result = sent
                if sent != len(sequence):
                    # 已接受的前缀可能包含按下事件；仅补发仍未释放的键，逆序释放。
                    held = []
                    for event in sequence[:sent]:
                        vk = event.u.ki.wVk
                        if event.u.ki.dwFlags & 2:
                            if vk in held:
                                held.remove(vk)
                        else:
                            held.append(vk)
                    failed = []
                    for vk in reversed(held):
                        release = key_event(vk, release=True)
                        if self.api.SendInput(1, ctypes.byref(release), ctypes.sizeof(Input)) != 1:
                            failed.append(vk)
                    if failed:
                        raise RuntimeError(f'SendInput 部分发送且释放失败：{failed}；输出已锁定，请检查物理按键状态')
                    raise RuntimeError('SendInput 未完整发送按键；已释放已按下的键并锁定输出')
            self.sticky.clear()
            self.count += 1
            return True
        except Exception as exc:
            self.sticky.clear()
            self.locked, self.last_error = True, str(exc)
            raise
