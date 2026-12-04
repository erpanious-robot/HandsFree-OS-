"""OpenCV 调试界面；默认关闭鼠标，所有原始帧只存在内存。"""
import argparse
import math
from pathlib import Path
import sys
import time

from .control import Controller


def parser():
    p = argparse.ArgumentParser(description="HandsFree OS 本地头部追踪 PoC")
    p.add_argument("--model", type=Path, default=Path("models/face_landmarker.task"))
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--sensitivity", type=float, default=35, help="偏角速度增益（像素/秒/度）")
    p.add_argument("--offset-deadzone", type=float, default=2, help="偏转角度死区（度）")
    p.add_argument("--motion-start-threshold", type=float, default=2, help="运动启动阈值（度/秒）")
    p.add_argument("--motion-stop-threshold", type=float, default=1, help="运动停止阈值（度/秒）")
    p.add_argument("--smoothing", type=float, default=0.12, help="平滑时间常数（秒）")
    p.add_argument("--invert-x", action=argparse.BooleanOptionalAction, default=True,
                   help="默认水平反转；--no-invert-x 恢复原方向")
    p.add_argument("--invert-y", action="store_true")
    p.add_argument("--seconds", type=float, default=0, help="限时运行；0 为不限时")
    p.add_argument("--headless", action="store_true", help="无窗口诊断，始终禁止鼠标移动")
    return p


def handle_key(key, controller, pose=None, age=999.0):
    """窗口按键只读取，不注入；M 关闭不依赖人脸，开启必须校准且新鲜。"""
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
        controller.calibrate(pose if fresh else None)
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


def main(argv=None):
    args = parser().parse_args(argv)
    if not math.isfinite(args.seconds) or args.seconds < 0 or args.camera < 0:
        parser().error("seconds 和 camera 必须为非负值，seconds 必须有限")
    camera = tracker = None
    controller = None
    frames = faces = 0
    latency_sum = 0.0
    started = time.monotonic()
    try:
        if sys.platform != "win32":
            raise RuntimeError("需要 Windows x64")
        controller = Controller(args.sensitivity, args.offset_deadzone, args.smoothing,
                                args.motion_start_threshold, args.motion_stop_threshold)
        if not args.model.is_file():
            raise RuntimeError(f"缺少本地模型：{args.model}；参见 models/README.md")
        import cv2
        import numpy as np
        from .camera import Camera
        from .vision import Tracker
        from .windows import Cursor
        cursor = Cursor()
        tracker = Tracker(args.model)
        camera = Camera(args.camera)
        name = "HandsFree OS PoC - LOCAL ONLY"
        if not args.headless:
            cv2.namedWindow(name)
            cv2.createTrackbar("Cursor sensitivity", name, int(args.sensitivity), 100, lambda _: None)
            cv2.createTrackbar("Offset DZ x0.1 deg", name, round(args.offset_deadzone * 10), 150, lambda _: None)
            cv2.createTrackbar("Motion start x0.1 deg/s", name, round(args.motion_start_threshold * 10), 500, lambda _: None)
            cv2.createTrackbar("Motion stop x0.1 deg/s", name, round(args.motion_stop_threshold * 10), 500, lambda _: None)
            cv2.createTrackbar("Smooth ms", name, int(args.smoothing * 1000), 1000, lambda _: None)
        print("LOCAL ONLY; M: mouse on/off; C: calibrate; ESC: exit. Mouse starts OFF.", flush=True)
        last_stamp = -1.0
        last_pose = None
        started = time.monotonic()
        while not args.seconds or time.monotonic() - started < args.seconds:
            now = time.monotonic()
            key = cv2.waitKey(1) & 0xFF if not args.headless else -1
            stopped = controller.enabled and key in (ord('m'), ord('M'))
            if key == 27 or stopped:
                if handle_key(key, controller):
                    break
                key = -1
            camera.raise_if_failed()
            sample = camera.read()
            pose, landmarks = None, []
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            age = 999.0
            if sample and sample[0] != last_stamp and now - sample[0] <= 0.25:
                stamp, frame = sample
                last_stamp = stamp
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                pose, landmarks = tracker.detect(rgb, stamp)
                last_pose = pose
                age = time.monotonic() - stamp
                frames += 1
                faces += pose is not None
                latency_sum += age
            elif sample and now - sample[0] <= 0.25:
                # 可用新鲜的最近检测结果处理 C/M，但绝不重复积分。
                if handle_key(key, controller, last_pose, time.monotonic() - last_stamp):
                    break
                time.sleep(0.002)
                continue
            elif now - started > 5 and sample is None:
                raise RuntimeError("摄像头 5 秒内未返回图像")
            camera.raise_if_failed()
            if not args.headless:
                read_controls(cv2, name, controller)
            if pose is None or age > .25:
                controller.freeze()
            if handle_key(key, controller, pose, age):
                break
            if not args.headless:
                if handle_key(cv2.waitKey(1) & 0xFF, controller, pose,
                              time.monotonic() - last_stamp):
                    break
                if cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                    break
            point = controller.step(pose, time.monotonic() - last_stamp, last_stamp, cursor.position(), cursor.size(),
                                    args.invert_x, args.invert_y)
            if point is not None and not args.headless:
                # 帧龄和采集错误在发送前再次检查。
                camera.raise_if_failed()
                if time.monotonic() - last_stamp > 0.25:
                    controller.freeze()
                else:
                    cursor.move(point)
            if args.headless:
                continue
            display = cv2.flip(frame, 1)
            h, w = display.shape[:2]
            for lm in landmarks:
                cv2.circle(display, (int((1 - lm.x) * w), int(lm.y * h)), 1, (0, 180, 0), -1)
            neutral = controller.neutral
            lines = [
                f"M: mouse {'ON' if controller.enabled else 'OFF'} | C: calibrate | ESC: exit",
                f"Face: {'OK' if pose and age <= .25 else 'LOST / STALE - FROZEN'}",
                f"Yaw/Pitch: {pose.yaw:+.1f} / {pose.pitch:+.1f}" if pose else "Yaw/Pitch: --",
                f"Neutral: {neutral.yaw:+.1f} / {neutral.pitch:+.1f}" if neutral else "Calibration required: look neutral, press C",
                f"FPS: {frames / max(.001, time.monotonic() - started):.1f} | frame age: {age*1000:.0f} ms",
                "LOCAL MEMORY ONLY - NO CLICK / DRAG / KEY INJECTION",
                "Motion-Gated Head Offset Control",
                f"Offset DZ {controller.offset_deadzone:.1f} deg | motion start/stop "
                f"{controller.motion_start_threshold:.1f}/{controller.motion_stop_threshold:.1f} deg/s",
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
        for resource in (camera, tracker):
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
