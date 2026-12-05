import ctypes
import unittest
from handsfree_os.keyboard_windows import Input, WindowsKeyboardInput
from handsfree_os.virtual_keyboard import hit_test, CELL_H
from test_virtual_keyboard import FakeAPI

class CaptureAPI(FakeAPI):
    def __init__(self, returns=None):
        super().__init__(); self.calls=[]; self.returns=list(returns or [])
    def SendInput(self, count, events, size):
        data = ctypes.cast(events, ctypes.POINTER(Input))
        self.calls.append([(data[i].u.ki.wVk, data[i].u.ki.dwFlags) for i in range(count)])
        return self.returns.pop(0) if self.returns else count

class IMETests(unittest.TestCase):
    def test_layout(self):
        keys = ['IME_MODE', 'IME_PUNCT', 'CAND_UP', 'CAND_DOWN', 'SPACE']
        self.assertEqual([hit_test((x, 26), (0,0)) for x in (5, 120, 230, 340, 500)], keys)
        self.assertIsNone(hit_test((2, 5*CELL_H+26), (0,0)))
    def test_sequences_and_dry_run(self):
        expected = {'IME_SWITCH': [(0x5b,1),(0x20,0),(0x20,2),(0x5b,3)],
                    'IME_MODE': [(0x10,0),(0x10,2)],
                    'IME_PUNCT': [(0x11,0),(0xbe,0),(0xbe,2),(0x11,2)],
                    'CAND_UP': [(0x26,1),(0x26,3)], 'CAND_DOWN': [(0x28,1),(0x28,3)]}
        api=CaptureAPI(); output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        for key, sequence in expected.items():
            self.assertTrue(output.emit(key, expected_target=1)); self.assertEqual(api.calls[-1], sequence)
        api=CaptureAPI(); output=WindowsKeyboardInput(api=api); output.observe_target()
        for key in expected: self.assertTrue(output.emit(key, expected_target=1))
        self.assertEqual(api.calls, [])
    def test_partial_combo_releases_reverse_order_and_locks(self):
        api=CaptureAPI([2,1,1]); output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        with self.assertRaisesRegex(RuntimeError, '已释放'):
            output.emit('IME_PUNCT', expected_target=1)
        self.assertEqual(api.calls[1:], [[(0xbe,2)], [(0x11,2)]])
        self.assertTrue(output.locked)
    def test_failed_release_reports_and_locks(self):
        api=CaptureAPI([2,0,1]); output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        with self.assertRaisesRegex(RuntimeError, '释放失败'):
            output.emit('IME_SWITCH', expected_target=1)
        self.assertEqual(api.calls[1:], [[(0x20,2)], [(0x5b,3)]])
        self.assertTrue(output.locked)
    def test_target_check_applies_to_ime(self):
        api=CaptureAPI(); output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target(); api.hwnd=2
        with self.assertRaises(RuntimeError): output.emit('IME_SWITCH', expected_target=1)
        self.assertEqual(api.calls, [])

class SlashTests(unittest.TestCase):
    def test_slash_uses_oem_key_down_and_up(self):
        api=CaptureAPI(); output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        self.assertTrue(output.emit('SLASH', expected_target=1))
        self.assertEqual(api.calls, [[(0xbf,0),(0xbf,2)]])
    def test_other_layout_rejected(self):
        api=CaptureAPI(); api.VkKeyScanExW=lambda char, layout: 0x11bf
        output=WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        with self.assertRaisesRegex(RuntimeError, '键盘布局'):
            output.emit('SLASH', expected_target=1)
        self.assertEqual(api.calls, [])
