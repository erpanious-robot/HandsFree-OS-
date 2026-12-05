"""OpenCV 调试界面；默认关闭鼠标，所有原始帧只存在内存。"""
import argparse
import math
from pathlib import Path
import sys
import time

from .control import Controller
from .tracking import TrackingResult, TrackingStatus, pose_status
from .dwell import DwellConfig, DwellClickController, DwellClickOutput
from .input_trace import new_trace, trace
from .dwell_diagnostics import DwellDiagnostics


def parser():
    p = argparse.ArgumentParser(description="HandsFree OS 本地头部追踪 PoC")
    p.add_argument("--model", type=Path, default=Path("models/face_landmarker.task"))
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--sensitivity", type=float, default=35, help="偏角速度增益（像素/秒/度）")
    p.add_argument("--offset-deadzone", type=float, default=2, help="偏转角度死区（度）")
    p.add_argument("--motion-start-threshold", type=float, default=2, help="运动启动阈值（度/秒）")
    p.add_argument("--motion-stop-threshold", type=float, default=1, help="运动停止阈值（度/秒）")
    p.add_argument('--vertical-sensitivity', type=float, default=None, help='垂直速度增益；默认初始水平值的1.3倍')
    p.add_argument('--vertical-offset-deadzone', type=float, default=1.5)
    p.add_argument('--vertical-motion-start-threshold', type=float, default=1.5)
    p.add_argument('--vertical-motion-stop-threshold', type=float, default=.8)
    p.add_argument("--smoothing", type=float, default=0.12, help="平滑时间常数（秒）")
    p.add_argument("--invert-x", action=argparse.BooleanOptionalAction, default=True,
                   help="默认水平反转；--no-invert-x 恢复原方向")
    p.add_argument("--invert-y", action="store_true")
    p.add_argument("--seconds", type=float, default=0, help="限时运行；0 为不限时")
    p.add_argument("--headless", action="store_true", help="无窗口诊断，始终禁止鼠标移动")
    p.add_argument('--dwell-time', type=float, default=1.2)
    p.add_argument('--cursor-stability-radius', type=float, default=10)
    p.add_argument('--rearm-distance', type=float, default=20)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', dest='dry_run', action='store_true', help='默认：停留触发只计数，不发送点击')
    mode.add_argument('--allow-real-clicks', dest='dry_run', action='store_false', help='明确允许D开启后的真实单次左键')
    p.set_defaults(dry_run=True)
    p.add_argument('--allow-real-keyboard', action='store_true', help='明确允许虚拟键盘发送真实按键；默认 dry-run')
    p.add_argument('--global-hotkeys', action='store_true', help='兼容参数；非headless默认启用只读Ctrl+Alt+F12全局紧急暂停')
    p.add_argument('--cursor-hint', action=argparse.BooleanOptionalAction, default=True,
                   help='原生不抢焦点、点击穿透的光标旁停留提示')
    return p


def handle_key(key, controller, pose=None, age=999.0, dwell=None, keyboard=None):
    """窗口按键只读取，不注入；M 关闭不依赖人脸，开启必须校准且新鲜。"""
    if key in (ord('v'), ord('V')) and keyboard is not None:
        if dwell is not None:
            dwell.cancel('Keyboard visibility changed')
        keyboard.toggle()
        return False
    if dwell is not None:
        if key in (ord('d'), ord('D')):
            dwell.toggle()
            return False
        if key in (27, ord('m'), ord('M'), ord('c'), ord('C')):
            dwell.cancel('M / C / ESC')
    if key == 27:
        controller.pause()
        return True
    fresh = controller.valid_pose(pose) and math.isfinite(age) and 0 <= age <= .25
    if key in (ord('m'), ord('M')):
        if controller.enabled:
            controller.pause()
        elif fresh and controller.neutral is not None:
            controller.toggle()
    elif key in (ord('c'), ord('C')):
        if fresh:
            controller.calibrate(pose)
        else:
            controller.pause()
    return False


def read_controls(cv2, name, controller):
    sensitivity = max(1, cv2.getTrackbarPos("Cursor sensitivity", name))
    offset = cv2.getTrackbarPos("Offset DZ x0.1 deg", name) / 10
    start_ticks = cv2.getTrackbarPos("Motion start x0.1 deg/s", name)
    start = max(.1, start_ticks / 10)
    if start_ticks == 0:
        cv2.setTrackbarPos("Motion start x0.1 deg/s", name, 1)
    stop = cv2.getTrackbarPos("Motion stop x0.1 deg/s", name) / 10
    if stop >= start:
        stop = max(0, round(start - .1, 1))
        cv2.setTrackbarPos("Motion stop x0.1 deg/s", name, round(stop * 10))
    smoothing = max(.01, cv2.getTrackbarPos("Smooth ms", name) / 1000)
    controller.configure(sensitivity, offset, smoothing, start, stop)
    y_gain = max(1, cv2.getTrackbarPos('Y sensitivity x0.1', name) / 10)
    y_deadzone = cv2.getTrackbarPos('Y offset DZ x0.1 deg', name) / 10
    y_start_ticks = cv2.getTrackbarPos('Y motion start x0.1 deg/s', name)
    y_start = max(.1, y_start_ticks / 10)
    if y_start_ticks == 0:
        cv2.setTrackbarPos('Y motion start x0.1 deg/s', name, 1)
    y_stop = cv2.getTrackbarPos('Y motion stop x0.1 deg/s', name) / 10
    if y_stop >= y_start:
        y_stop = max(0, round(y_start - .1, 1))
        cv2.setTrackbarPos('Y motion stop x0.1 deg/s', name, round(y_stop * 10))
    controller.configure_vertical(y_gain, y_deadzone, y_start, y_stop)


def apply_tracking(controller, result, age):
    status = result.status
    if not math.isfinite(age) or not 0 <= age <= .25:
        status = TrackingStatus.POSE_INVALID
    elif status == TrackingStatus.TRACKING_OK:
        status = pose_status(result.pose)
    controller.update_tracking(status)
    return status


def poll_key(cv2):
    """仅在 HandsFree OS 窗口激活时读取 M/D/C/ESC，绝不全局拦截键盘输入。"""
    return cv2.waitKey(1) & 0xFF


def update_cursor_hint(hint, dwell, output, dry_run, emergency_paused, position, size):
    if not hint:
        return
    if emergency_paused:
        hint.show('EMERGENCY PAUSE (M to resume)', position, size)
    elif output.locked:
        hint.show('CLICK LOCKED (API ERROR)', position, size)
    elif dwell.enabled:
        hint.show(f"{'DRY' if dry_run else 'REAL'} {dwell.state.value} "
                  f"{dwell.remaining:.1f}s {dwell.progress:.0%}", position, size)
    else:
        hint.hide()


def select_virtual_key(keyboard_output, key, expected_target, trace_id=None, source='head_dwell', dwell_state=None):
    """Shared input path for physical and dwell selections."""
    trace_id = trace_id if trace_id is not None else new_trace()
    foreground = keyboard_output.foreground()
    trace(trace_id, source, 'keyboard_dispatch', key=key, target=expected_target,
          foreground=foreground, dwell=dwell_state, mode='DRY' if keyboard_output.dry_run else 'REAL')
    try:
        if not expected_target:
            raise RuntimeError('没有可确认的目标窗口')
        result = keyboard_output.emit(key, expected_target=expected_target, trace_id=trace_id, source=source)
        trace(trace_id, source, 'keyboard_result', sendinput=keyboard_output.last_send_result,
              result='dry_run' if keyboard_output.dry_run else 'sent')
        return result
    except Exception as exc:
        trace(trace_id, source, 'blocked', sendinput=keyboard_output.last_send_result, reason=str(exc))
        raise


def dispatch_dwell(dwell, output, camera, cursor, controller, result, stamp, now, *, emergency_paused=False, keyboard=None, keyboard_output=None, keyboard_target=None):
    """最终提交屏障；调用前必须再次处理按键，失败不重试点击。"""
    if not dwell.take_click_request():
        return False
    trace_id = new_trace()
    trace(trace_id, 'head_dwell', 'triggered', dwell=dwell.state.value, mouse_mode='DRY' if output.dry_run else 'REAL', target=keyboard_target, foreground=keyboard_output.foreground() if keyboard_output else None)
    camera.raise_if_failed()
    position, size = cursor.position(), cursor.size()
    safe = (not emergency_paused
            and controller.enabled and controller.neutral is not None and dwell.enabled
            and controller.tracking_status == TrackingStatus.TRACKING_OK
            and result.status == TrackingStatus.TRACKING_OK and 0 <= now - stamp <= .25
            and dwell.click_anchor is not None
            and math.dist(position, dwell.click_anchor) <= dwell.config.cursor_stability_radius
            and 0 <= position[0] < size[0] and 0 <= position[1] < size[1])
    if not safe:
        trace(trace_id, 'head_dwell', 'blocked', reason='final_safety_gate', enabled=controller.enabled, tracking=controller.tracking_status, age=now-stamp, dwell=dwell.enabled)
        dwell.cancel('Final safety gate cancelled click')
        return False
    try:
        if keyboard is not None and keyboard.visible and keyboard.contains(position):
            key = keyboard.key_at(position)
            trace(trace_id, 'head_dwell', 'keyboard_hit', position=position, key=key)
            if key is None:
                trace(trace_id, 'head_dwell', 'blocked', reason='empty_keyboard_area')
                dwell.cancel('Empty keyboard area')
                return False
            if key == 'IME_PUNCT':
                keyboard.toggle_symbols()
                return True
            emitted = select_virtual_key(keyboard_output, key, keyboard_target, trace_id, 'head_dwell', dwell.state.value)
            keyboard.sync_output_state(keyboard_output, key, emitted)
            keyboard.show_feedback(key, 'dry' if keyboard_output.dry_run else 'sent')
            return emitted
        if output.locked:
            trace(trace_id, 'head_dwell', 'blocked', reason='mouse_output_locked')
            dwell.cancel('Mouse output locked')
            return False
        trace(trace_id, 'head_dwell', 'desktop_route', position=position,
              mode='DRY' if output.dry_run else 'REAL')
        emitted = output.emit(triggered=safe, enabled=dwell.enabled, safe=safe)
    except Exception as exc:
        adapter = getattr(output.left_click, '__self__', None)
        trace(trace_id, 'head_dwell', 'blocked', reason=str(exc), mouse_sendinput=getattr(adapter, 'last_send_result', None))
        dwell.cancel(f'Output blocked: {exc}')
        if keyboard is not None and keyboard.visible and keyboard.contains(position):
            keyboard.sync_output_state(keyboard_output, keyboard.key_at(position), False)
            keyboard.show_feedback(keyboard.key_at(position), 'error')
            print(f'键盘输出被阻止：{exc}', file=sys.stderr, flush=True)
        else:
            dwell.enabled = False
            print(f'点击执行失败，已锁定点击输出：{exc}', file=sys.stderr, flush=True)
        return False
    adapter = getattr(output.left_click, '__self__', None)
    trace(trace_id, 'head_dwell', 'desktop_result', result=emitted,
          sendinput=getattr(adapter, 'last_send_result', None), reason=output.last_error)
    if not emitted and output.last_error:
        dwell.cancel(output.last_error)
    return emitted


def main(argv=None):
    args = parser().parse_args(argv)
    if not math.isfinite(args.seconds) or args.seconds < 0 or args.camera < 0:
        parser().error("seconds 和 camera 必须为非负值，seconds 必须有限")
    if args.headless and args.allow_real_keyboard:
        parser().error('真实键盘输入必须使用可见界面')
    if args.headless and not args.dry_run:
        parser().error('真实点击必须使用可见界面，headless仅支持dry-run')
    camera = tracker = emergency_pause = global_hotkeys = hint = keyboard = keyboard_output = None
    controller = None
    dwell = None
    drag = None
    emergency_paused = False
    frames = faces = 0
    latency_sum = 0.0
    started = time.monotonic()
    try:
        if sys.platform != "win32":
            raise RuntimeError("需要 Windows x64")
        controller = Controller(args.sensitivity, args.offset_deadzone, args.smoothing,
                                args.motion_start_threshold, args.motion_stop_threshold,
                                vertical_sensitivity=args.vertical_sensitivity,
                                vertical_offset_deadzone=args.vertical_offset_deadzone,
                                vertical_motion_start_threshold=args.vertical_motion_start_threshold,
                                vertical_motion_stop_threshold=args.vertical_motion_stop_threshold)
        dwell = DwellClickController(DwellConfig(args.dwell_time, args.cursor_stability_radius,
                                               args.rearm_distance))
        if not args.model.is_file():
            raise RuntimeError(f"缺少本地模型：{args.model}；参见 models/README.md")
        import cv2
        import numpy as np
        from .camera import Camera
        from .vision import Tracker
        from .windows import Cursor
        from .desktop_feedback import GlobalEmergencyPause, CursorHint
        from .click_windows import WindowsLeftClick
        cursor = Cursor()
        if not args.headless:
            from .virtual_keyboard import VirtualKeyboard
            from .virtual_keyboard_drag import VirtualKeyboardDragController
            from .keyboard_windows import WindowsKeyboardInput
            keyboard_output = WindowsKeyboardInput(dry_run=not args.allow_real_keyboard)
            startup = keyboard_output.observe_target()
            trace('startup', 'system', 'startup_foreground', **startup)
            keyboard = VirtualKeyboard()
            drag = VirtualKeyboardDragController(args.dwell_time, args.cursor_stability_radius)
            trace('startup', 'system', 'keyboard_window', **keyboard_output.window_identity(keyboard.hwnd))
        if not args.headless:
            emergency_pause = GlobalEmergencyPause()
            from .global_hotkeys import GlobalControlHotkeys
            global_hotkeys = GlobalControlHotkeys()
        click_adapter = None if args.dry_run else WindowsLeftClick()
        output = DwellClickOutput(dry_run=args.dry_run,
                                 left_click=click_adapter.click_left if click_adapter else None)
        if args.cursor_hint and not args.headless:
            try:
                hint = CursorHint()
            except Exception as exc:
                if not args.dry_run:
                    raise RuntimeError(f'真实点击模式无法显示光标提示：{exc}') from exc
                print(f'光标提示不可用，dry-run使用预览倒计时：{exc}', file=sys.stderr)
        tracker = Tracker(args.model)
        camera = Camera(args.camera)
        name = "HandsFree OS PoC - LOCAL ONLY"
        if not args.headless:
            cv2.namedWindow(name)
            import ctypes
            from ctypes import wintypes as W
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
            user32.FindWindowW.restype = W.HWND
            user32.IsChild.argtypes = [W.HWND, W.HWND]
            user32.IsChild.restype = W.BOOL
            preview_hwnd = user32.FindWindowW(None, name)
            trace('startup', 'system', 'preview_window', **keyboard_output.window_identity(preview_hwnd))
            cv2.createTrackbar("Cursor sensitivity", name, int(args.sensitivity), 100, lambda _: None)
            cv2.createTrackbar("Offset DZ x0.1 deg", name, round(args.offset_deadzone * 10), 150, lambda _: None)
            cv2.createTrackbar("Motion start x0.1 deg/s", name, round(args.motion_start_threshold * 10), 500, lambda _: None)
            cv2.createTrackbar("Motion stop x0.1 deg/s", name, round(args.motion_stop_threshold * 10), 500, lambda _: None)
            cv2.createTrackbar("Smooth ms", name, int(args.smoothing * 1000), 1000, lambda _: None)
            cv2.createTrackbar('Y sensitivity x0.1', name, round(controller.vertical_sensitivity * 10), 2000, lambda _: None)
            cv2.createTrackbar('Y offset DZ x0.1 deg', name, round(controller.vertical_offset_deadzone * 10), 150, lambda _: None)
            cv2.createTrackbar('Y motion start x0.1 deg/s', name, round(controller.vertical_motion_start_threshold * 10), 500, lambda _: None)
            cv2.createTrackbar('Y motion stop x0.1 deg/s', name, round(controller.vertical_motion_stop_threshold * 10), 500, lambda _: None)
        print("LOCAL ONLY; mouse and dwell start OFF. "
              f"Dwell mode: {'DRY-RUN' if args.dry_run else 'REAL LEFT CLICK'}.", flush=True)
        if not args.headless:
            print("Preview focus required: M mouse | D dwell | C calibrate | V keyboard | ESC exit", flush=True)
            print("Global (any window focus): Ctrl+Shift+F6 mouse | F7 dwell | F8 calibrate | F9 exit; "
                  "Ctrl+Alt+F12 emergency pause", flush=True)

        def check_emergency_pause():
            nonlocal emergency_paused
            if emergency_pause and emergency_pause.poll():
                emergency_paused = True
                controller.pause()
                dwell.cancel('EMERGENCY PAUSE (Ctrl+Alt+F12)')
                if drag:
                    drag.cancel()
                dwell.enabled = False
                return True
            return False

        def poll_controls():
            # 优先处理已注册的全局控制；不读取外部应用的普通键盘输入。
            key = global_hotkeys.poll() if global_hotkeys else -1
            return key if key != -1 else poll_key(cv2)

        diagnostics = DwellDiagnostics()
        dwell_target = None
        last_stamp = -1.0
        last_result = TrackingResult(TrackingStatus.FACE_NOT_FOUND)
        started = time.monotonic()
        while not args.seconds or time.monotonic() - started < args.seconds:
            now = time.monotonic()
            diagnostics.observe(dwell, cursor.position(), drag, output, click_adapter)
            check_emergency_pause()
            key = poll_controls() if not args.headless else -1
            stopped = controller.enabled and key in (ord('m'), ord('M'))
            if key == 27 or stopped:
                if handle_key(key, controller, dwell=dwell, keyboard=keyboard):
                    break
                key = -1
            camera.raise_if_failed()
            if keyboard_output:
                current = keyboard_output.observe_target()
                if current['hwnd'] != getattr(keyboard_output, '_logged_foreground', None):
                    trace('focus', 'system', 'foreground_changed', **current,
                          external_target=keyboard_output.external_target,
                          keyboard_hwnd=keyboard.hwnd, preview_hwnd=preview_hwnd,
                          is_keyboard=current['hwnd'] == keyboard.hwnd or bool(user32.IsChild(keyboard.hwnd, current['hwnd'])),
                          is_preview=current['hwnd'] == preview_hwnd or bool(user32.IsChild(preview_hwnd, current['hwnd'])))
                    keyboard_output._logged_foreground = current['hwnd']
            if keyboard:
                for selected, target, trace_id in keyboard.take_clicks():
                    trace(trace_id, 'physical_mouse', 'dequeued', key=selected, target=target, dwell=dwell.state.value)
                    if emergency_paused or check_emergency_pause():
                        trace(trace_id, 'physical_mouse', 'blocked', reason='emergency_pause')
                        continue
                    try:
                        if selected == 'IME_PUNCT':
                            keyboard.toggle_symbols()
                            continue
                        if target != keyboard_output.external_target:
                            raise RuntimeError('按下时前台窗口不是已确认外部目标')
                        select_virtual_key(keyboard_output, selected, target, trace_id, 'physical_mouse', dwell.state.value)
                        keyboard.sync_output_state(keyboard_output, selected, True)
                        keyboard.show_feedback(selected, 'dry' if keyboard_output.dry_run else 'sent')
                    except Exception as exc:
                        keyboard.sync_output_state(keyboard_output, selected, False)
                        keyboard.show_feedback(selected, 'error')
                        dwell.cancel(f'Keyboard locked: {exc}')
                        print(f'键盘输出失败，已锁定：{exc}', file=sys.stderr, flush=True)
                        break
            sample = camera.read()
            pose, landmarks = None, []
            result = TrackingResult(TrackingStatus.POSE_INVALID, detail='Waiting for fresh frame')
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            age = 999.0
            if sample and sample[0] != last_stamp and now - sample[0] <= 0.25:
                stamp, frame = sample
                last_stamp = stamp
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = tracker.detect(rgb, stamp)
                pose, landmarks = result.pose, result.landmarks
                last_result = result
                age = time.monotonic() - stamp
                frames += 1
                faces += result.status != TrackingStatus.FACE_NOT_FOUND
                latency_sum += age
            elif sample and now - sample[0] <= 0.25:
                # 可用新鲜的最近检测结果处理 C/M，但绝不重复积分。
                cached_age = time.monotonic() - last_stamp
                state = apply_tracking(controller, last_result, cached_age)
                dwell.cancel_if_unstable(cursor.position())
                if not controller.enabled or state != TrackingStatus.TRACKING_OK:
                    if drag:
                        drag.cancel()
                    dwell.cancel('Paused / cached tracking invalid')
                if handle_key(key, controller, last_result.pose if state == TrackingStatus.TRACKING_OK else None,
                              cached_age, dwell, keyboard):
                    break
                if emergency_paused and controller.enabled:
                    emergency_paused = False
                check_emergency_pause()
                if drag and (not controller.enabled or not dwell.enabled or emergency_paused):
                    drag.cancel()
                if not args.headless:
                    keyboard.update_progress(cursor.position(), dwell.progress if dwell.enabled and dwell.anchor is not None else -1)
                    update_cursor_hint(hint, dwell, output, args.dry_run, emergency_paused,
                                       cursor.position(), cursor.size())
                time.sleep(0.002)
                continue
            elif now - started > 5 and sample is None:
                raise RuntimeError("摄像头 5 秒内未返回图像")
            camera.raise_if_failed()
            if not args.headless:
                read_controls(cv2, name, controller)
            state = apply_tracking(controller, result, age)
            if not controller.enabled or state != TrackingStatus.TRACKING_OK:
                if drag:
                    drag.cancel()
                dwell.cancel('Paused / tracking invalid')
            key_pose = pose if state == TrackingStatus.TRACKING_OK else None
            if handle_key(key, controller, key_pose, age, dwell, keyboard):
                break
            if not args.headless:
                if handle_key(poll_controls(), controller, key_pose,
                              time.monotonic() - last_stamp, dwell, keyboard):
                    break
                if cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                    break
            if emergency_paused and controller.enabled:
                emergency_paused = False
            check_emergency_pause()
            point = controller.step(pose, time.monotonic() - last_stamp, last_stamp, cursor.position(), cursor.size(),
                                    args.invert_x, args.invert_y, status=state)
            if point is not None and not args.headless and not emergency_paused:
                # 帧龄和采集错误在发送前再次检查。
                camera.raise_if_failed()
                if time.monotonic() - last_stamp > 0.25 or check_emergency_pause():
                    controller.freeze()
                else:
                    cursor.move(point)
            if args.headless:
                continue
            camera.raise_if_failed()
            now = time.monotonic()
            position = cursor.position()
            drag_safe = (not emergency_paused and controller.enabled and dwell.enabled
                         and controller.neutral is not None and state == TrackingStatus.TRACKING_OK
                         and result.status == TrackingStatus.TRACKING_OK and 0 <= now - last_stamp <= .25)
            was_drag = drag.dragging
            consumed = drag.update(now, position, keyboard, safe=drag_safe)
            if consumed:
                if drag.dragging and not was_drag:
                    dwell.cancel('Keyboard drag started')
                if hint:
                    hint.show(f"KEYBOARD {'DRAGGING' if drag.dragging else 'DRAG HANDLE'} {drag.progress:.0%}", position, cursor.size())
                keyboard.update_progress(None, -1)
                diagnostics.observe(dwell, position, drag, output, click_adapter)
                if not args.headless:
                    cv2.imshow(name, cv2.flip(frame, 1))
                continue
            previous_anchor = dwell.anchor
            triggered = dwell.update(now, position,
                                     movement_enabled=(not emergency_paused and controller.enabled
                                                       and controller.neutral is not None),
                                     tracking_ok=controller.tracking_status == TrackingStatus.TRACKING_OK
                                     and result.status == TrackingStatus.TRACKING_OK and 0 <= now - last_stamp <= .25,
                                     camera_ok=True)
            if dwell.anchor is not None and previous_anchor is None:
                dwell_target = keyboard_output.external_target if keyboard_output else None
            if triggered:
                # 推理、移动及计时之后再检查一次暂停键、紧急暂停与当前指针，才允许提交。
                if handle_key(poll_controls(), controller, key_pose,
                              time.monotonic() - last_stamp, dwell, keyboard):
                    break
                check_emergency_pause()
                dispatch_dwell(dwell, output, camera, cursor, controller, result,
                               last_stamp, time.monotonic(), emergency_paused=emergency_paused,
                               keyboard=keyboard, keyboard_output=keyboard_output, keyboard_target=dwell_target)
            diagnostics.observe(dwell, position, drag, output, click_adapter)
            keyboard.update_progress(cursor.position(), dwell.progress if dwell.enabled and dwell.anchor is not None else -1)
            update_cursor_hint(hint, dwell, output, args.dry_run, emergency_paused, position, cursor.size())
            display = cv2.flip(frame, 1)
            h, w = display.shape[:2]
            for lm in landmarks:
                cv2.circle(display, (int((1 - lm.x) * w), int(lm.y * h)), 1, (0, 180, 0), -1)
            neutral = controller.neutral
            status_line = (
                "EMERGENCY PAUSE - Press M in window to resume" if emergency_paused
                else (f"CLICK LOCKED: {output.last_error}" if output.locked else result.detail)
            )
            lines = [
                f"Preview focus: M mouse {'ON' if controller.enabled else 'OFF'} | D dwell | C calibrate",
                "Preview focus: V keyboard | ESC exit",
                f"Tracking: {controller.tracking_status.value}",
                f"Yaw/Pitch: {pose.yaw:+.1f} / {pose.pitch:+.1f}" if pose else "Yaw/Pitch: --",
                f"Neutral: {neutral.yaw:+.1f} / {neutral.pitch:+.1f}" if neutral else "Calibration required: look neutral, press C",
                f"FPS: {frames / max(.001, time.monotonic() - started):.1f} | frame age: {age*1000:.0f} ms",
                f"Dwell {'ON' if dwell.enabled else 'OFF'} | {'DRY-RUN' if args.dry_run else 'REAL LEFT CLICK'} | "
                f"{dwell.state.value} {dwell.elapsed:.1f}/{dwell.config.dwell_time:.1f}s {dwell.progress:.0%}",
                "Global (any focus): Ctrl+Shift+F6 mouse | F7 dwell",
                "Global: Ctrl+Shift+F8 calibrate | F9 exit | Ctrl+Alt+F12 pause",
                f"Offset DZ {controller.offset_deadzone:.1f} deg | motion start/stop "
                f"{controller.motion_start_threshold:.1f}/{controller.motion_stop_threshold:.1f} deg/s",
                f"Y gain {controller.vertical_sensitivity:.1f} | DZ {controller.vertical_offset_deadzone:.1f} deg | "
                f"start/stop {controller.vertical_motion_start_threshold:.1f}/{controller.vertical_motion_stop_threshold:.1f}",
                f"Keyboard: {'ON' if keyboard and keyboard.visible else 'OFF'} | {'REAL' if args.allow_real_keyboard else 'DRY'} | "
                f"{keyboard_output.last_error if keyboard_output and keyboard_output.locked else 'ready'}",
                status_line,
                f"Dwell events: {output.count} | {dwell.reason} | Global emergency: Ctrl+Alt+F12",
            ]
            for i, line in enumerate(lines):
                cv2.putText(display, line, (8, 22 + i * 23), cv2.FONT_HERSHEY_SIMPLEX,
                            0.46, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow(name, display)
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"安全停止：{exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        if controller:
            controller.freeze()
        if dwell:
            dwell.cancel('Program exit')
        if drag:
            drag.cancel()
        for resource in (camera, tracker, hint, keyboard, global_hotkeys, emergency_pause):
            if resource:
                try:
                    resource.close()
                except Exception as exc:
                    print(f"资源释放失败：{exc}", file=sys.stderr)
        if 'cv2' in locals():
            try:
                cv2.destroyAllWindows()
            except Exception as exc:
                print(f"窗口关闭失败：{exc}", file=sys.stderr)
        elapsed = max(.001, time.monotonic() - started)
        print(f"frames={frames} face_frames={faces} fps={frames/elapsed:.2f} "
              f"mean_frame_age_ms={latency_sum/max(1,frames)*1000:.1f}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
