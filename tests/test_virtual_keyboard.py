import ctypes
import os
import unittest
from unittest.mock import patch
from handsfree_os.virtual_keyboard import hit_test
from handsfree_os.keyboard_windows import WindowsKeyboardInput, VK

class FakeAPI:
    def __init__(self): self.pid = os.getpid()+1; self.events = []; self.sent = 2; self.hwnd = 1
    def GetForegroundWindow(self): return self.hwnd
    def IsWindow(self, hwnd): return bool(hwnd)
    def GetWindowThreadProcessId(self, hwnd, pid):
        ctypes.cast(pid, ctypes.POINTER(ctypes.c_ulong))[0] = self.pid
        return 1
    def GetAsyncKeyState(self, key): return 0
    def GetKeyboardLayout(self, tid): return 1
    def VkKeyScanExW(self, char, layout): return 0xBF
    def SendInput(self, count, events, size):
        self.events.append(count)
        return self.sent if count == 2 else 1

class KeyboardTests(unittest.TestCase):
    def test_layout_and_hidden(self):
        self.assertEqual(hit_test((90, 194), (0, 0)), 'A')
        self.assertEqual(hit_test((500, 26), (0, 0)), 'SPACE')
        self.assertIsNone(hit_test((0, 0), (0, 0), False))
        self.assertIsNone(hit_test((770, 0), (0, 0)))
    def test_all_keys_dry_and_real(self):
        api = FakeAPI(); out = WindowsKeyboardInput(api=api)
        out.observe_target()
        for key in VK: self.assertTrue(out.emit(key, expected_target=1))
        self.assertEqual(api.events, [])
        out = WindowsKeyboardInput(api=api, dry_run=False)
        out.observe_target()
        for key in VK: self.assertTrue(out.emit(key, expected_target=1))
        self.assertEqual(api.events, [2]*len(VK))
    def test_own_or_missing_target_locks(self):
        for pid, hwnd in ((os.getpid(), 1), (0, 0)):
            api = FakeAPI(); api.pid, api.hwnd = pid, hwnd
            out = WindowsKeyboardInput(api=api, dry_run=False)
            with self.assertRaises(RuntimeError): out.emit('A', expected_target=pid if not hwnd else 1)
            self.assertTrue(out.locked); self.assertEqual(api.events, [])
    def test_partial_send_releases_and_locks(self):
        api = FakeAPI(); api.sent = 1
        out = WindowsKeyboardInput(api=api, dry_run=False)
        out.observe_target()
        with self.assertRaises(RuntimeError): out.emit('A', expected_target=1)
        self.assertEqual(api.events, [2, 1]); self.assertTrue(out.locked)
        with self.assertRaises(RuntimeError): out.emit('B', expected_target=1)

if __name__ == '__main__': unittest.main()

class TargetTrackingTests(unittest.TestCase):
    def test_own_window_does_not_replace_external_target(self):
        api = FakeAPI(); output = WindowsKeyboardInput(api=api)
        output.observe_target()
        self.assertEqual(output.external_target, 1)
        api.hwnd = 2; api.pid = os.getpid()
        output.observe_target()
        self.assertEqual(output.external_target, 1)
        with self.assertRaisesRegex(RuntimeError, '属于 HandsFree OS'):
            output.emit('A', expected_target=1)
    def test_reused_hwnd_is_rejected(self):
        api = FakeAPI(); output = WindowsKeyboardInput(api=api, dry_run=False)
        output.observe_target()
        api.pid += 1
        output.observe_target()
        with self.assertRaisesRegex(RuntimeError, '进程已改变'):
            output.emit('A', expected_target=1)
        self.assertEqual(api.events, [])
    def test_external_switch_updates_target(self):
        api = FakeAPI(); output = WindowsKeyboardInput(api=api)
        output.observe_target(); api.hwnd = 2; api.pid += 1
        output.observe_target()
        self.assertEqual(output.external_target, 2)

class ForegroundRaceTests(unittest.TestCase):
    def test_changed_foreground_at_gate_is_reported(self):
        from handsfree_os.app import select_virtual_key
        from unittest.mock import patch
        api = FakeAPI(); output = WindowsKeyboardInput(api=api, dry_run=False)
        output.observe_target()
        with patch.object(api, 'GetForegroundWindow', side_effect=[1, 2]):
            with self.assertRaisesRegex(RuntimeError, '目标=1 实际=2'):
                select_virtual_key(output, 'A', 1)
        self.assertEqual(api.events, [])
    def test_same_foreground_and_saved_target_sends(self):
        api = FakeAPI(); output = WindowsKeyboardInput(api=api, dry_run=False)
        output.observe_target()
        self.assertTrue(output.emit('A', expected_target=1))
        self.assertEqual(api.events, [2])
