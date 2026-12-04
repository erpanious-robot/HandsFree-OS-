"""M1 停留点击、全局只读紧急暂停与 Windows 左键适配器测试（全 Mock，无真实点击）。"""
from contextlib import ExitStack
import io
import time
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from handsfree_os.app import dispatch_dwell, handle_key, main
from handsfree_os.click_windows import (
    ClickConditionBlocked,
    ClickExecutionFailed,
    WindowsLeftClick,
)
from handsfree_os.control import Controller
from handsfree_os.desktop_feedback import GlobalEmergencyPause, VK_CONTROL, VK_F12, VK_MENU
from handsfree_os.dwell import (
    DwellClickController,
    DwellClickOutput,
    DwellConfig,
    DwellState,
)
from handsfree_os.tracking import TrackingResult, TrackingStatus
from handsfree_os.vision import Pose


class DwellStateMachineTests(unittest.TestCase):
    def setUp(self):
        self.dwell = DwellClickController(DwellConfig(1.2, 10.0, 20.0))

    def _enable_and_stabilize(self, start=0.0, pos=(500, 500)):
        self.assertFalse(self.dwell.enabled)
        self.dwell.toggle()
        self.assertTrue(self.dwell.enabled)
        self.assertEqual(self.dwell.state, DwellState.WAITING_STABLE)
        self.assertFalse(
            self.dwell.update(start, pos, movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.COUNTING)

    def test_normal_dwell_triggers_at_1_2s_and_not_before(self):
        self._enable_and_stabilize(0.0, (500, 500))
        # 未达到时间不触发
        for t in (0.2, 0.4, 0.6, 0.8, 1.0, 1.19):
            self.assertFalse(
                self.dwell.update(t, (503, 504), movement_enabled=True, tracking_ok=True, camera_ok=True)
            )
            self.assertEqual(self.dwell.state, DwellState.COUNTING)
        # 达到 1.2s 触发
        self.assertTrue(
            self.dwell.update(1.2, (503, 504), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.CLICKED)
        self.assertTrue(self.dwell.take_click_request())
        self.assertFalse(self.dwell.take_click_request())

    def test_cursor_movement_cancels_and_restarts_timing(self):
        self._enable_and_stabilize(0.0, (500, 500))
        self.assertFalse(
            self.dwell.update(0.2, (505, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        # 超过 10px 稳定半径取消计时
        self.assertFalse(
            self.dwell.update(0.4, (511, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.CANCELLED)
        self.assertEqual(self.dwell.elapsed, 0.0)
        # 移动后重新开始计时，需要完整 1.2s
        self.assertFalse(
            self.dwell.update(0.6, (520, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertFalse(
            self.dwell.update(0.8, (520, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.COUNTING)
        for t in (1.0, 1.2, 1.4, 1.6, 1.79):
            self.assertFalse(
                self.dwell.update(t, (520, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
            )
        self.assertTrue(
            self.dwell.update(1.8, (520, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )

    def test_no_repeat_click_until_moved_past_rearm_distance(self):
        self._enable_and_stabilize(0.0, (500, 500))
        for t in (0.2, 0.4, 0.6, 0.8, 1.0):
            self.dwell.update(t, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.assertTrue(
            self.dwell.update(1.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        # 原地停留或移动小于 20px 不能重复触发，即使开关 D 或暂停也不能绕过
        for t in (1.4, 1.6, 1.8, 2.0, 2.2, 2.4, 2.6):
            self.assertFalse(
                self.dwell.update(t, (515, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
            )
            self.assertEqual(self.dwell.state, DwellState.WAITING_REARM)
        self.dwell.toggle()
        self.dwell.toggle()
        self.assertFalse(
            self.dwell.update(2.8, (515, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.WAITING_REARM)
        # 移动 >= 20px 后可重新武装并完成下一次点击
        self.assertFalse(
            self.dwell.update(3.0, (521, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.COUNTING)
        for t in (3.2, 3.4, 3.6, 3.8, 4.0):
            self.assertFalse(
                self.dwell.update(t, (521, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
            )
        self.assertTrue(
            self.dwell.update(4.2, (521, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )

    def test_duplicate_timestamp_and_large_gap_do_not_accumulate(self):
        self._enable_and_stabilize(0.0, (500, 500))
        self.dwell.update(0.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        # 重复时间戳不累计
        self.assertFalse(
            self.dwell.update(0.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertAlmostEqual(self.dwell.elapsed, 0.2)
        # 超过 max_sample_gap (0.25s) 立即取消
        self.assertFalse(
            self.dwell.update(0.6, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        )
        self.assertEqual(self.dwell.state, DwellState.CANCELLED)
        self.assertEqual(self.dwell.elapsed, 0.0)

    def test_safety_cancellations_m_d_face_loss_camera(self):
        # M 暂停立即取消
        self._enable_and_stabilize(0.0, (500, 500))
        self.dwell.update(0.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.dwell.update(0.4, (500, 500), movement_enabled=False, tracking_ok=True, camera_ok=True)
        self.assertEqual(self.dwell.state, DwellState.CANCELLED)

        # 失脸立即取消
        self.dwell.update(0.6, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.dwell.update(0.8, (500, 500), movement_enabled=True, tracking_ok=False, camera_ok=True)
        self.assertEqual(self.dwell.state, DwellState.CANCELLED)

        # 摄像头断开立即取消
        self.dwell.update(1.0, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.dwell.update(1.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=False)
        self.assertEqual(self.dwell.state, DwellState.CANCELLED)

        # D 关闭立即取消
        self.dwell.update(1.4, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.dwell.toggle()
        self.assertFalse(self.dwell.enabled)
        self.assertEqual(self.dwell.state, DwellState.OFF)
        self.assertEqual(self.dwell.elapsed, 0.0)


class DwellOutputAndWindowsAdapterTests(unittest.TestCase):
    def test_dry_run_never_calls_real_click_and_unauthorized_rejected(self):
        real_click = MagicMock()
        output = DwellClickOutput(dry_run=True, left_click=real_click)
        self.assertTrue(output.emit(triggered=True, enabled=True, safe=True))
        self.assertEqual(output.count, 1)
        real_click.assert_not_called()

        with self.assertRaises(ValueError):
            DwellClickOutput(dry_run=False, left_click=None)

        output_real = DwellClickOutput(dry_run=False, left_click=real_click)
        self.assertFalse(output_real.emit(triggered=True, enabled=True, safe=False))
        real_click.assert_not_called()

    def test_windows_adapter_blocks_recoverable_conditions_without_locking(self):
        api = MagicMock()
        api.GetSystemMetrics.return_value = 0
        api.GetAsyncKeyState.return_value = 0
        api.GetDoubleClickTime.return_value = 500
        api.SendInput.return_value = 2
        adapter = WindowsLeftClick(api=api)

        # 按住 Ctrl 修饰键 -> 可恢复阻塞，不锁定
        api.GetAsyncKeyState.side_effect = lambda k: 0x8000 if k == 17 else 0
        with self.assertRaises(ClickConditionBlocked):
            adapter.click_left()
        self.assertFalse(adapter.locked)

        # 正常点击一次
        api.GetAsyncKeyState.side_effect = None
        api.GetAsyncKeyState.return_value = 0
        adapter.click_left()
        self.assertEqual(api.SendInput.call_count, 1)

        # 双击保护时间内 -> 可恢复阻塞，不锁定
        with self.assertRaises(ClickConditionBlocked):
            adapter.click_left()
        self.assertFalse(adapter.locked)

        # 通过 DwellClickOutput 包装后返回 False 且不退出、不计数
        out = DwellClickOutput(dry_run=False, left_click=adapter.click_left)
        self.assertFalse(out.emit(triggered=True, enabled=True, safe=True))
        self.assertFalse(out.locked)
        self.assertEqual(out.count, 0)
        self.assertTrue(out.last_error)

    def test_windows_api_failure_releases_partial_press_and_locks_output(self):
        api = MagicMock()
        api.GetSystemMetrics.return_value = 0
        api.GetAsyncKeyState.return_value = 0
        api.GetDoubleClickTime.return_value = 1
        # 第一次 SendInput 返回 1（仅按下），补发释放返回 1
        api.SendInput.side_effect = [1, 1]
        adapter = WindowsLeftClick(api=api)
        out = DwellClickOutput(dry_run=False, left_click=adapter.click_left)

        with self.assertRaises(ClickExecutionFailed):
            out.emit(triggered=True, enabled=True, safe=True)
        self.assertTrue(adapter.locked)
        self.assertTrue(out.locked)
        self.assertEqual(api.SendInput.call_count, 2)
        # 锁定后禁止继续真实点击
        self.assertFalse(out.emit(triggered=True, enabled=True, safe=True))
        self.assertEqual(api.SendInput.call_count, 2)
        with self.assertRaises(ClickExecutionFailed):
            adapter.click_left()


class GlobalEmergencyPauseTests(unittest.TestCase):
    def test_read_only_edge_detection_and_debounce_without_hotkey_interception(self):
        api = MagicMock()
        pressed = {VK_CONTROL: 0, VK_MENU: 0, VK_F12: 0}
        api.GetAsyncKeyState.side_effect = lambda vk: pressed.get(vk, 0)
        monitor = GlobalEmergencyPause(debounce_seconds=0.25, api=api)

        # 未注册任何全局拦截钩子
        self.assertFalse(hasattr(api, 'RegisterHotKey') and api.RegisterHotKey.called)
        self.assertFalse(hasattr(api, 'SetWindowsHookExW') and api.SetWindowsHookExW.called)

        self.assertFalse(monitor.poll(now=1.0))
        pressed.update({VK_CONTROL: 0x8000, VK_MENU: 0x8000, VK_F12: 0x8000})
        # 首次按下边沿触发
        self.assertTrue(monitor.poll(now=1.1))
        # 持续按住不重复触发
        self.assertFalse(monitor.poll(now=1.2))
        self.assertFalse(monitor.poll(now=1.5))
        # 松开并在防抖窗口内快速再按不触发
        pressed.update({VK_CONTROL: 0, VK_MENU: 0, VK_F12: 0})
        self.assertFalse(monitor.poll(now=1.22))
        pressed.update({VK_CONTROL: 0x8000, VK_MENU: 0x8000, VK_F12: 0x8000})
        self.assertFalse(monitor.poll(now=1.25))
        # 松开并超过防抖时间后可再次触发
        pressed.update({VK_CONTROL: 0, VK_MENU: 0, VK_F12: 0})
        self.assertFalse(monitor.poll(now=1.3))
        pressed.update({VK_CONTROL: 0x8000, VK_MENU: 0x8000, VK_F12: 0x8000})
        self.assertTrue(monitor.poll(now=1.5))


class AppM1IntegrationTests(unittest.TestCase):
    def _run_app_scenario(self, argv, keys, *, emergency_seq=None, click_adapter=None,
                          camera_read_side_effect=None, tracker_detect_side_effect=None,
                          cursor_pos=(500, 500)):
        with ExitStack() as stack:
            stamp = time.monotonic()
            controller = Controller()
            controller.calibrate(Pose(0, 0))
            controller.toggle()
            controller.step(Pose(0, 0), 0.01, stamp - 0.1, cursor_pos, (1920, 1080))
            camera, tracker, cursor = MagicMock(), MagicMock(), MagicMock()
            if camera_read_side_effect is not None:
                camera.read.side_effect = camera_read_side_effect
            else:
                camera.read.return_value = (stamp, np.zeros((480, 640, 3), dtype=np.uint8))
            if tracker_detect_side_effect is not None:
                tracker.detect.side_effect = tracker_detect_side_effect
            else:
                tracker.detect.return_value = TrackingResult(TrackingStatus.TRACKING_OK, Pose(0, 0))
            cursor.position.return_value = cursor_pos
            cursor.size.return_value = (1920, 1080)

            emergency_mock = MagicMock()
            if emergency_seq is not None:
                seq = iter(emergency_seq)
                emergency_mock.poll.side_effect = lambda: next(seq, False)
            else:
                emergency_mock.poll.return_value = False

            hint_mock = MagicMock()
            key_iter = iter(keys)
            ui_texts = []
            stack.enter_context(patch('handsfree_os.desktop_feedback.CursorHint', return_value=hint_mock))
            stack.enter_context(patch('handsfree_os.desktop_feedback.GlobalEmergencyPause', return_value=emergency_mock))
            if click_adapter is not None:
                stack.enter_context(patch('handsfree_os.click_windows.WindowsLeftClick', return_value=click_adapter))
            stack.enter_context(patch('handsfree_os.app.Controller', return_value=controller))
            stack.enter_context(patch('handsfree_os.camera.Camera', return_value=camera))
            stack.enter_context(patch('handsfree_os.vision.Tracker', return_value=tracker))
            stack.enter_context(patch('handsfree_os.windows.Cursor', return_value=cursor))
            stack.enter_context(patch('pathlib.Path.is_file', return_value=True))
            stack.enter_context(patch('sys.platform', 'win32'))
            for method in ('namedWindow', 'createTrackbar', 'imshow', 'destroyAllWindows'):
                stack.enter_context(patch(f'cv2.{method}'))
            stack.enter_context(patch('cv2.putText', side_effect=lambda _img, text, *_a: ui_texts.append(text)))
            stack.enter_context(patch('cv2.waitKey', side_effect=lambda _: next(key_iter, 27)))
            stack.enter_context(patch('cv2.getWindowProperty', return_value=1))
            stack.enter_context(patch('cv2.getTrackbarPos', side_effect=lambda n, _: {
                'Cursor sensitivity': 35, 'Offset DZ x0.1 deg': 20,
                'Motion start x0.1 deg/s': 20, 'Motion stop x0.1 deg/s': 10, 'Smooth ms': 120,
                'Y sensitivity x0.1': 455, 'Y offset DZ x0.1 deg': 15,
                'Y motion start x0.1 deg/s': 15, 'Y motion stop x0.1 deg/s': 8}[n]))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            stderr = stack.enter_context(patch('sys.stderr', new_callable=io.StringIO))
            code = main(argv)
            return code, controller, hint_mock, ui_texts, stderr.getvalue()

    def test_headless_rejects_allow_real_clicks(self):
        with patch('sys.stderr', new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as ctx:
                main(['--headless', '--allow-real-clicks'])
            self.assertNotEqual(ctx.exception.code, 0)

    def test_m_key_pauses_both_movement_and_dwell_and_d_toggles_dwell(self):
        controller = Controller()
        controller.calibrate(Pose(0, 0))
        controller.toggle()
        dwell = DwellClickController(DwellConfig(1.2, 10.0, 20.0))
        handle_key(ord('d'), controller, Pose(0, 0), 0.01, dwell=dwell)
        self.assertTrue(dwell.enabled)
        dwell.update(0.0, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        dwell.update(0.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.assertGreater(dwell.elapsed, 0.0)
        # 按 M 暂停：同时暂停移动并取消停留计时
        handle_key(ord('m'), controller, Pose(0, 0), 0.01, dwell=dwell)
        self.assertFalse(controller.enabled)
        self.assertEqual(dwell.state, DwellState.CANCELLED)
        self.assertEqual(dwell.elapsed, 0.0)
        # 再按 D 关闭停留点击
        handle_key(ord('d'), controller, Pose(0, 0), 0.01, dwell=dwell)
        self.assertFalse(dwell.enabled)
        self.assertEqual(dwell.state, DwellState.OFF)

    def test_emergency_pause_stops_movement_cancels_dwell_and_blocks_click(self):
        click_adapter = MagicMock()
        code, controller, hint_mock, ui_texts, _ = self._run_app_scenario(
            ['--seconds', '1', '--allow-real-clicks', '--dwell-time', '0.2'],
            [ord('d'), -1, -1, 27],
            emergency_seq=[False, True, False],
            click_adapter=click_adapter,
        )
        self.assertEqual(code, 0)
        self.assertFalse(controller.enabled)
        click_adapter.click_left.assert_not_called()
        self.assertTrue(any('EMERGENCY PAUSE' in t for t in ui_texts))
        hint_mock.show.assert_any_call('EMERGENCY PAUSE (M to resume)', (500, 500), (1920, 1080))

    def test_duplicate_frame_updates_cursor_hint_immediately(self):
        stamp = time.monotonic()
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        code, _c, hint_mock, _u, _e = self._run_app_scenario(
            ['--seconds', '1'],
            # 第一帧：按 D 开启停留；第二帧（重复帧）：按 D 关闭停留 -> 必须立刻 hide()
            [-1, ord('d'), ord('d'), 27],
            camera_read_side_effect=[(stamp, frame), (stamp, frame), (stamp, frame)],
        )
        self.assertEqual(code, 0)
        self.assertTrue(hint_mock.hide.called)

    def test_recoverable_click_block_does_not_exit_app_and_api_failure_locks(self):
        # 1) 可恢复阻塞：dispatch_dwell 取消点击但不抛异常
        dwell = DwellClickController(DwellConfig(0.2, 10.0, 20.0))
        dwell.toggle()
        dwell.update(0.0, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.assertTrue(dwell.update(0.2, (500, 500), movement_enabled=True, tracking_ok=True, camera_ok=True))

        controller = Controller()
        controller.calibrate(Pose(0, 0))
        controller.toggle()
        controller.update_tracking(TrackingStatus.TRACKING_OK)
        camera, cursor = MagicMock(), MagicMock()
        cursor.position.return_value = (500, 500)
        cursor.size.return_value = (1920, 1080)
        result = TrackingResult(TrackingStatus.TRACKING_OK, Pose(0, 0))

        blocked_fn = MagicMock(side_effect=ClickConditionBlocked('修饰键按住'))
        out_blocked = DwellClickOutput(dry_run=False, left_click=blocked_fn)
        self.assertFalse(dispatch_dwell(dwell, out_blocked, camera, cursor, controller, result, 0.2, 0.2))
        self.assertFalse(out_blocked.locked)
        self.assertEqual(dwell.state, DwellState.CANCELLED)

        # 2) Windows API 失败：锁定点击输出、关闭 dwell，不静默忽略
        cursor.position.return_value = (530, 500)
        dwell.update(0.5, (530, 500), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.assertTrue(dwell.update(0.7, (530, 500), movement_enabled=True, tracking_ok=True, camera_ok=True))
        failed_fn = MagicMock(side_effect=ClickExecutionFailed('SendInput被UIPI阻止'))
        out_failed = DwellClickOutput(dry_run=False, left_click=failed_fn)
        with patch('sys.stderr', new_callable=io.StringIO) as err:
            self.assertFalse(dispatch_dwell(dwell, out_failed, camera, cursor, controller, result, 0.7, 0.7))
        self.assertTrue(out_failed.locked)
        self.assertFalse(dwell.enabled)
        self.assertIn('已锁定点击输出', err.getvalue())

    def test_camera_disconnect_during_dwell_stops_safely_without_click(self):
        click_adapter = MagicMock()
        camera = MagicMock()
        camera.read.side_effect = RuntimeError('摄像头已断开')
        with ExitStack() as stack:
            stack.enter_context(patch('handsfree_os.desktop_feedback.CursorHint'))
            stack.enter_context(patch('handsfree_os.desktop_feedback.GlobalEmergencyPause'))
            stack.enter_context(patch('handsfree_os.click_windows.WindowsLeftClick', return_value=click_adapter))
            stack.enter_context(patch('handsfree_os.camera.Camera', return_value=camera))
            stack.enter_context(patch('handsfree_os.vision.Tracker'))
            stack.enter_context(patch('handsfree_os.windows.Cursor'))
            stack.enter_context(patch('pathlib.Path.is_file', return_value=True))
            stack.enter_context(patch('sys.platform', 'win32'))
            for method in ('namedWindow', 'createTrackbar', 'imshow', 'destroyAllWindows'):
                stack.enter_context(patch(f'cv2.{method}'))
            stack.enter_context(patch('cv2.waitKey', return_value=-1))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            stderr = stack.enter_context(patch('sys.stderr', new_callable=io.StringIO))
            code = main(['--seconds', '1', '--allow-real-clicks'])
        self.assertEqual(code, 1)
        self.assertIn('摄像头已断开', stderr.getvalue())
        click_adapter.click_left.assert_not_called()


if __name__ == '__main__':
    unittest.main()
