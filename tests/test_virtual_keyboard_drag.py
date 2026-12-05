import unittest
from handsfree_os.virtual_keyboard_drag import VirtualKeyboardDragController
from handsfree_os.dwell import DwellClickController, DwellConfig, DwellState

class Keyboard:
    visible = True
    def __init__(self): self.origin=(100,100); self.moves=[]
    def in_drag_handle(self, p): return self.origin[0] <= p[0] < self.origin[0]+200 and self.origin[1] <= p[1] < self.origin[1]+24
    def move_window(self, p): self.origin=p; self.moves.append(p)

class DragTests(unittest.TestCase):
    def test_grab_move_release_and_resume(self):
        k=Keyboard(); d=VirtualKeyboardDragController(.4,10,.25)
        for t in (0,.2,.4): self.assertTrue(d.update(t,(120,110),k,safe=True))
        self.assertTrue(d.dragging)
        self.assertTrue(d.update(.6,(160,130),k,safe=True)); self.assertEqual(k.origin,(140,120))
        self.assertTrue(d.update(.8,(160,130),k,safe=True))
        self.assertTrue(d.update(1.0,(160,130),k,safe=True))
        self.assertTrue(d.update(1.2,(160,130),k,safe=True)); self.assertFalse(d.dragging)
        self.assertFalse(d.update(1.4,(400,400),k,safe=True))
    def test_loss_and_bad_time_cancel(self):
        k=Keyboard(); d=VirtualKeyboardDragController(.4,10,.25)
        for t in (0,.2,.4): d.update(t,(120,110),k,safe=True)
        self.assertTrue(d.dragging); self.assertFalse(d.update(.6,(140,120),k,safe=False)); self.assertFalse(d.dragging)
        self.assertFalse(d.update(float('nan'),(120,110),k,safe=True))
    def test_rearm_ten_clicks(self):
        d=DwellClickController(DwellConfig(.2,10,20)); d.toggle()
        for i in range(10):
            start=i*.5; p=(100+i*30,100)
            self.assertFalse(d.update(start,p,movement_enabled=True,tracking_ok=True,camera_ok=True))
            self.assertEqual(d.state,DwellState.COUNTING)
            self.assertTrue(d.update(start+.2,p,movement_enabled=True,tracking_ok=True,camera_ok=True))
            self.assertTrue(d.take_click_request())
            self.assertFalse(d.update(start+.3,p,movement_enabled=True,tracking_ok=True,camera_ok=True))
            self.assertEqual(d.state,DwellState.WAITING_REARM)
