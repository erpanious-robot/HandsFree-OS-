import ctypes
import time
import unittest
from ctypes import wintypes as W
from queue import SimpleQueue
from handsfree_os.global_hotkeys import GlobalControlHotkeys, HOTKEYS, MODIFIERS
from handsfree_os.app import handle_key
from handsfree_os.control import Controller
from handsfree_os.dwell import DwellClickController
from handsfree_os.vision import Pose

class FakeHotkeyAPI:
    def __init__(self, fail=None):
        self.fail = fail
        self.registered = []
        self.unregistered = []
        self.messages = SimpleQueue()
    def RegisterHotKey(self, hwnd, ident, mods, vk):
        self.registered.append((ident, mods, vk))
        return ident != self.fail
    def UnregisterHotKey(self, hwnd, ident):
        self.unregistered.append(ident)
        return True
    def PeekMessageW(self, msg, hwnd, low, high, flags):
        if self.messages.empty(): return 0
        ctypes.cast(msg, ctypes.POINTER(W.MSG)).contents.wParam = self.messages.get()
        return 1

class HotkeyTests(unittest.TestCase):
    def test_registration_message_mapping_and_cleanup(self):
        api = FakeHotkeyAPI()
        keys = GlobalControlHotkeys(api)
        try:
            self.assertEqual(api.registered, [(i, MODIFIERS, vk) for i,vk,_,_ in HOTKEYS])
            for i, _, key, _ in HOTKEYS:
                api.messages.put(i)
                deadline = time.monotonic() + 1
                result = -1
                while result == -1 and time.monotonic() < deadline:
                    time.sleep(.01)
                    result = keys.poll()
                self.assertEqual(result, key)
        finally:
            keys.close()
        self.assertEqual(api.unregistered, [1,2,3,4])
    def test_partial_registration_failure_reports_key_and_cleans(self):
        api = FakeHotkeyAPI(fail=3)
        with self.assertRaisesRegex(RuntimeError, 'Ctrl\\+Shift\\+F8'):
            GlobalControlHotkeys(api)
        self.assertEqual(api.unregistered, [1,2])
    def test_global_commands_reuse_safety_rules(self):
        c = Controller(); d = DwellClickController(); pose = Pose(0,0)
        handle_key(ord('m'), c, pose, .01, d)
        self.assertFalse(c.enabled)
        handle_key(ord('c'), c, pose, .01, d)
        handle_key(ord('m'), c, pose, .01, d)
        self.assertTrue(c.enabled)
        handle_key(ord('d'), c, pose, .01, d)
        self.assertTrue(d.enabled)
        self.assertTrue(handle_key(27, c, pose, .01, d))
        self.assertFalse(c.enabled)
