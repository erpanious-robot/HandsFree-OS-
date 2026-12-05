import ctypes
import sys
import unittest
from handsfree_os.virtual_keyboard import VirtualKeyboard

@unittest.skipUnless(sys.platform == 'win32', 'Windows only')
class NativeKeyboardTests(unittest.TestCase):
    def test_hit_window_and_click_message_without_activation(self):
        k = VirtualKeyboard()
        try:
            api = k.api
            api.WindowFromPoint.argtypes = [ctypes.wintypes.POINT]
            api.WindowFromPoint.restype = ctypes.wintypes.HWND
            api.SendMessageW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
            api.SendMessageW.restype = ctypes.c_ssize_t
            x, y = k.origin
            child = api.WindowFromPoint(ctypes.wintypes.POINT(x+10, y+10))
            self.assertIn(child, k.children)
            self.assertEqual(api.SendMessageW(k.hwnd, 0x21, 0, 0), 3)
            foreground = api.GetForegroundWindow()
            api.SendMessageW(k.hwnd, 0x111, 0, child)
            self.assertEqual(k.take_clicks(), [('A', foreground)])
        finally:
            k.close()
