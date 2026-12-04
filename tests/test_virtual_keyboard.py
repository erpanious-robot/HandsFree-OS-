import ctypes
import os
import unittest
from unittest.mock import patch
from handsfree_os.virtual_keyboard import hit_test
from handsfree_os.keyboard_windows import WindowsKeyboardInput, VK

class FakeAPI:
    def __init__(self): self.pid = os.getpid()+1; self.events = []; self.sent = 2; self.hwnd = 1
    def GetForegroundWindow(self): return self.hwnd
    def GetWindowThreadProcessId(self, hwnd, pid):
        ctypes.cast(pid, ctypes.POINTER(ctypes.c_ulong))[0] = self.pid
        return 1
    def GetAsyncKeyState(self, key): return 0
    def SendInput(self, count, events, size):
        self.events.append(count)
        return self.sent if count == 2 else 1

class KeyboardTests(unittest.TestCase):
    def test_layout_and_hidden(self):
        self.assertEqual(hit_test((0, 0), (0, 0)), 'A')
        self.assertEqual(hit_test((420, 126), (0, 0)), 'SPACE')
        self.assertIsNone(hit_test((0, 0), (0, 0), False))
        self.assertIsNone(hit_test((700, 0), (0, 0)))
    def test_all_keys_dry_and_real(self):
        api = FakeAPI(); out = WindowsKeyboardInput(api=api)
        for key in VK: self.assertTrue(out.emit(key))
        self.assertEqual(api.events, [])
        out = WindowsKeyboardInput(api=api, dry_run=False)
        for key in VK: self.assertTrue(out.emit(key))
        self.assertEqual(api.events, [2]*len(VK))
    def test_own_or_missing_target_locks(self):
        for pid, hwnd in ((os.getpid(), 1), (0, 0)):
            api = FakeAPI(); api.pid, api.hwnd = pid, hwnd
            out = WindowsKeyboardInput(api=api, dry_run=False)
            with self.assertRaises(RuntimeError): out.emit('A')
            self.assertTrue(out.locked); self.assertEqual(api.events, [])
    def test_partial_send_releases_and_locks(self):
        api = FakeAPI(); api.sent = 1
        out = WindowsKeyboardInput(api=api, dry_run=False)
        with self.assertRaises(RuntimeError): out.emit('A')
        self.assertEqual(api.events, [2, 1]); self.assertTrue(out.locked)
        with self.assertRaises(RuntimeError): out.emit('B')

if __name__ == '__main__': unittest.main()
