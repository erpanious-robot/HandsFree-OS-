"""带修饰键的全局控制快捷键；独立消息线程不改变前台焦点。"""
import ctypes
from ctypes import wintypes as W
from queue import SimpleQueue
from threading import Event, Thread

HOTKEYS = ((1, 0x75, ord('m'), 'Ctrl+Shift+F6'),
           (2, 0x76, ord('d'), 'Ctrl+Shift+F7'),
           (3, 0x77, ord('c'), 'Ctrl+Shift+F8'),
           (4, 0x78, 27, 'Ctrl+Shift+F9'))
MODIFIERS = 0x0002 | 0x0004 | 0x4000  # CTRL | SHIFT | NOREPEAT
WM_HOTKEY = 0x0312


class GlobalControlHotkeys:
    def __init__(self, api=None):
        self.api = api or ctypes.WinDLL('user32', use_last_error=True)
        if api is None:
            self.api.RegisterHotKey.argtypes = [W.HWND, ctypes.c_int, W.UINT, W.UINT]
            self.api.RegisterHotKey.restype = W.BOOL
            self.api.UnregisterHotKey.argtypes = [W.HWND, ctypes.c_int]
            self.api.UnregisterHotKey.restype = W.BOOL
            self.api.PeekMessageW.argtypes = [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
            self.api.PeekMessageW.restype = W.BOOL
        self._queue = SimpleQueue()
        self._stop = Event()
        self._ready = Event()
        self._error = None
        self._thread = Thread(target=self._run, name='handsfree-global-hotkeys', daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            self._stop.set()
            self._thread.join()
            raise RuntimeError('全局快捷键注册线程未响应')
        if self._error:
            self._thread.join()
            raise RuntimeError(self._error)

    def _run(self):
        registered = []
        try:
            mapping = {}
            for ident, vk, key, label in HOTKEYS:
                if not self.api.RegisterHotKey(None, ident, MODIFIERS, vk):
                    error = ctypes.get_last_error()
                    raise RuntimeError(f'无法注册全局快捷键 {label}（可能冲突，Windows 错误 {error}）')
                registered.append(ident)
                mapping[ident] = key
            self._ready.set()
            msg = W.MSG()
            while not self._stop.is_set():
                while self.api.PeekMessageW(ctypes.byref(msg), None, WM_HOTKEY, WM_HOTKEY, 1):
                    if msg.wParam in mapping:
                        self._queue.put(mapping[msg.wParam])
                self._stop.wait(.01)
        except Exception as exc:
            self._error = str(exc)
            self._ready.set()
        finally:
            for ident in registered:
                self.api.UnregisterHotKey(None, ident)

    def poll(self):
        if self._error:
            raise RuntimeError(f'全局快捷键线程失败：{self._error}')
        return self._queue.get_nowait() if not self._queue.empty() else -1

    def close(self):
        self._stop.set()
        self._thread.join()
