import unittest
from handsfree_os.keyboard_windows import WindowsKeyboardInput
from handsfree_os.virtual_keyboard import SYMBOL_GROUPS, SYMBOLS
from test_ime_keys import CaptureAPI

class V5Tests(unittest.TestCase):
    def setup_output(self, returns=None, dry=False):
        api=CaptureAPI(returns); output=WindowsKeyboardInput(api=api, dry_run=dry); output.observe_target(); return api, output
    def test_sticky_ctrl_combinations_and_cancel(self):
        for key, vk in [('C',67),('V',86),('A',65)]:
            api, out=self.setup_output(); out.emit('CTRL',expected_target=1); out.emit(key,expected_target=1)
            self.assertEqual(api.calls[-1], [(17,0),(vk,0),(vk,2),(17,2)]); self.assertFalse(out.sticky)
        api,out=self.setup_output();out.emit('CTRL',expected_target=1);out.emit('CTRL',expected_target=1);self.assertFalse(out.sticky)
    def test_shift_slash_and_both_modifiers(self):
        api,out=self.setup_output();out.emit('SHIFT',expected_target=1);out.emit('SLASH',expected_target=1)
        self.assertEqual(api.calls[-1], [(16,0),(191,0),(191,2),(16,2)])
        api,out=self.setup_output();out.emit('CTRL',expected_target=1);out.emit('SHIFT',expected_target=1);out.emit('A',expected_target=1)
        self.assertEqual(api.calls[-1],[(17,0),(16,0),(65,0),(65,2),(16,2),(17,2)])
    def test_partial_failure_clears_and_releases(self):
        api,out=self.setup_output([2,1,1]);out.emit('CTRL',expected_target=1)
        with self.assertRaises(RuntimeError):out.emit('C',expected_target=1)
        self.assertEqual(api.calls[1:], [[(67,2)],[(17,2)]]);self.assertTrue(out.locked);self.assertFalse(out.sticky)
    def test_symbol_unicode_and_dry(self):
        self.assertEqual(len(SYMBOL_GROUPS),5);self.assertIn('。',SYMBOLS)
        api,out=self.setup_output();out.emit('。',expected_target=1)
        self.assertEqual(api.calls[-1],[(0,4),(0,6)])
        api,out=self.setup_output(dry=True);out.emit('。',expected_target=1);self.assertFalse(api.calls)
