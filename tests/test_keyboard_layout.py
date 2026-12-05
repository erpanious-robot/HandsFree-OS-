import unittest
from handsfree_os.virtual_keyboard import layout, hit_test, KEYS, WIDTH, CELL_H, SYMBOLS, HEADER
from handsfree_os.keyboard_windows import KEY_SEQUENCES

class LayoutTests(unittest.TestCase):
    def test_all_keys_and_no_overlaps_at_multiple_widths(self):
        for width in (770, 550, 330):
            rects = layout(width)
            self.assertEqual(set(rects), set(KEYS) - set(SYMBOLS) - {'IME_SWITCH'})
            self.assertEqual(set(rects), (set(KEY_SEQUENCES) | {'CTRL', 'SHIFT'}) - {'IME_SWITCH'})
            for key, (x,y,w,h) in rects.items():
                self.assertGreater(w, 0); self.assertLessEqual(x+w, width)
                self.assertEqual(hit_test((x+w//2,y+h//2),(0,0),width=width), key)
                for other, (ox,oy,ow,oh) in rects.items():
                    if key != other:
                        self.assertFalse(x < ox+ow and ox < x+w and y < oy+oh and oy < y+h)
    def test_rows_and_wide_space(self):
        r = layout()
        self.assertEqual(''.join(k for k,v in sorted(r.items(), key=lambda i:i[1][0]) if v[1]==HEADER+CELL_H), '1234567890')
        self.assertEqual(''.join(k for k,v in sorted(r.items(), key=lambda i:i[1][0]) if v[1]==HEADER+2*CELL_H), 'QWERTYUIOP')
        self.assertEqual(''.join(k for k,v in sorted(r.items(), key=lambda i:i[1][0]) if v[1]==HEADER+3*CELL_H and len(k)==1), 'ASDFGHJKL')
        self.assertEqual(''.join(k for k,v in sorted(r.items(), key=lambda i:i[1][0]) if v[1]==HEADER+4*CELL_H and len(k)==1), 'ZXCVBNM')
        self.assertGreater(r['SPACE'][2], 4 * r['Q'][2])
        self.assertEqual(r['BACKSPACE'][1], HEADER+4*CELL_H)
        self.assertGreater(r['SLASH'][0], r['M'][0])
        self.assertLess(r['SLASH'][0], r['BACKSPACE'][0])
        self.assertEqual(r['ENTER'][1], HEADER+3*CELL_H)
        self.assertEqual(r['SPACE'][0] + r['SPACE'][2], WIDTH)
        self.assertNotIn('IME_SWITCH', r)
        self.assertLess(r['CAPS'][0], r['A'][0])
