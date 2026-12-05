import contextlib
import io
import os
import unittest
from unittest.mock import MagicMock, patch
from handsfree_os.dwell import DwellClickController, DwellClickOutput, DwellConfig, DwellState
from handsfree_os.click_windows import ClickConditionBlocked, ClickExecutionFailed
from handsfree_os.dwell_diagnostics import DwellDiagnostics
from handsfree_os.app import dispatch_dwell
from handsfree_os.control import Controller
from handsfree_os.tracking import TrackingStatus, TrackingResult
from handsfree_os.vision import Pose

class ContinuousDwellTests(unittest.TestCase):
    def test_twenty_clicks_and_same_location_guard(self):
        d=DwellClickController(DwellConfig(.2,10,20));d.toggle()
        for i in range(20):
            p=(i*25,100); t=i*.5
            d.update(t,p,movement_enabled=True,tracking_ok=True,camera_ok=True)
            self.assertEqual(d.state,DwellState.COUNTING)
            self.assertTrue(d.update(t+.2,p,movement_enabled=True,tracking_ok=True,camera_ok=True))
            self.assertTrue(d.take_click_request())
            self.assertFalse(d.update(t+.3,p,movement_enabled=True,tracking_ok=True,camera_ok=True))
            self.assertEqual(d.state,DwellState.WAITING_REARM)
    def test_recoverable_does_not_lock_and_failure_does(self):
        click=MagicMock(side_effect=[ClickConditionBlocked('button held'), None, ClickExecutionFailed('failed')])
        out=DwellClickOutput(dry_run=False,left_click=click)
        self.assertFalse(out.emit(triggered=True,enabled=True,safe=True)); self.assertFalse(out.locked)
        self.assertTrue(out.emit(triggered=True,enabled=True,safe=True))
        with self.assertRaises(ClickExecutionFailed): out.emit(triggered=True,enabled=True,safe=True)
        self.assertTrue(out.locked); self.assertFalse(out.emit(triggered=True,enabled=True,safe=True))
    def test_keyboard_rejection_does_not_disable_desktop_dwell(self):
        d=DwellClickController(DwellConfig(.2,10,20));d.toggle()
        d.update(0,(100,100),movement_enabled=True,tracking_ok=True,camera_ok=True)
        d.update(.2,(100,100),movement_enabled=True,tracking_ok=True,camera_ok=True)
        controller=Controller();controller.calibrate(Pose(0,0));controller.toggle();controller.update_tracking(TrackingStatus.TRACKING_OK)
        cursor=MagicMock();cursor.position.return_value=(100,100);cursor.size.return_value=(1920,1080)
        keyboard=MagicMock();keyboard.visible=True;keyboard.contains.return_value=True;keyboard.key_at.return_value='A'
        keyboard_output=MagicMock();keyboard_output.foreground.return_value=1;keyboard_output.emit.side_effect=RuntimeError('blocked')
        out=DwellClickOutput(); result=TrackingResult(TrackingStatus.TRACKING_OK,Pose(0,0))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(dispatch_dwell(d,out,MagicMock(),cursor,controller,result,.2,.2,keyboard=keyboard,keyboard_output=keyboard_output,keyboard_target=1))
        self.assertTrue(d.enabled); self.assertFalse(out.locked)
        self.assertIsNotNone(d.click_anchor)
        self.assertFalse(d.update(.4,(130,100),movement_enabled=True,tracking_ok=True,camera_ok=True))
        self.assertEqual(d.state,DwellState.COUNTING)
    def test_diagnostics_only_emits_on_change(self):
        with patch.dict(os.environ, {'HANDS_FREE_DWELL_DIAGNOSTICS':'1'}), contextlib.redirect_stderr(io.StringIO()) as stream:
            d=DwellClickController();d.toggle();out=DwellClickOutput();diag=DwellDiagnostics()
            diag.observe(d,(0,0),None,out);diag.observe(d,(1,1),None,out)
            d.update(1,(1,1),movement_enabled=True,tracking_ok=True,camera_ok=True)
            diag.observe(d,(1,1),None,out)
            self.assertEqual(len(stream.getvalue().splitlines()),2)
            self.assertIn('WAITING_STABLE->COUNTING',stream.getvalue())
