import ctypes
import sys
import unittest
from unittest.mock import patch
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
            child = api.WindowFromPoint(ctypes.wintypes.POINT(x+90, y+202))
            self.assertIn(child, k.children)
            self.assertEqual(api.SendMessageW(k.hwnd, 0x21, 0, 0), 3)
            foreground = api.GetForegroundWindow()
            self.assertEqual(api.SendMessageW(child, 0x84, 0, 0), 1)
            self.assertFalse(k.api.GetWindowLongPtrW(k.hwnd, -20) & 0x20)
            self.assertTrue(k.api.GetWindowLongPtrW(k.hwnd, -20) & 0x8)
            api.SendMessageW(child, 0x201, 0, 10 | (10 << 16))
            text = ctypes.create_unicode_buffer(80)
            api.GetWindowTextW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.LPWSTR, ctypes.c_int]
            api.GetWindowTextW(child, text, 80)
            self.assertEqual(text.value, '[ A ]')
            api.SendMessageW(child, 0x202, 0, 10 | (10 << 16))
            self.assertEqual(k.take_clicks()[0][:2], ('A', foreground))
            self.assertEqual(api.GetForegroundWindow(), foreground)
            b = next(hwnd for hwnd, key in k.children.items() if key == 'B')
            api.SendMessageW(b, 0x201, 0, 10 | (10 << 16))
            api.GetWindowTextW(b, text, 80)
            self.assertEqual(text.value, '[ B ]')
            api.SendMessageW(b, 0x202, 0, 10 | (10 << 16))
            self.assertEqual(k.take_clicks()[0][:2], ('B', foreground))
            caps = next(hwnd for hwnd, key in k.children.items() if key == 'CAPS')
            api.SendMessageW(caps, 0x201, 0, 10 | (10 << 16))
            api.SendMessageW(caps, 0x202, 0, 10 | (10 << 16))
            self.assertEqual(k.take_clicks()[0][:2], ('CAPS', foreground))
            screen_x, screen_y = x + 100, y + 10
            encoded = (screen_x & 0xffff) | ((screen_y & 0xffff) << 16)
            self.assertEqual(api.SendMessageW(k.hwnd, 0x84, 0, encoded), 1)
            with patch.object(k, '_cursor_position', side_effect=[(screen_x, screen_y), (screen_x+15, screen_y-15)]):
                api.SendMessageW(k.hwnd, 0x201, 0, 100 | (10 << 16))
                self.assertIsNotNone(k.drag_start)
                api.SendMessageW(k.hwnd, 0x200, 1, 115 | (0 << 16))
                api.SendMessageW(k.hwnd, 0x202, 0, 115 | (0 << 16))
            self.assertIsNone(k.drag_start)
            self.assertEqual(k.origin, (x+15, y-15))
            x, y = k.origin
            self.assertEqual(api.GetForegroundWindow(), foreground)
            k.toggle_symbols()
            self.assertEqual(len(k.symbol_children), 40)
            self.assertTrue(k.symbols_visible)
            switch = next(hwnd for hwnd, key in k.children.items() if key == 'IME_PUNCT')
            self.assertEqual(k.key_at((x+10, y+34)), 'IME_PUNCT')
            self.assertFalse(api.IsWindowVisible(child))
            symbol, (_, sx, sy, sw, sh) = next(iter(k.symbol_children.items()))
            self.assertEqual(k.key_at((x+sx+sw//2, y+sy+sh//2)), symbol)
            k.toggle_symbols()
            self.assertFalse(k.symbols_visible)
            self.assertTrue(api.IsWindowVisible(child))
        finally:
            k.close()
