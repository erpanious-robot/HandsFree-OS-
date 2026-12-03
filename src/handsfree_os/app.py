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
    p.add_argument("--sensitivity", type=float, default=35)
    p.add_argument("--deadzone", type=float, default=2)
    p.add_argument("--smoothing", type=float, default=0.12, help="平滑时间常数（秒）")
    p.add_argument("--invert-x", action=argparse.BooleanOptionalAction, default=True,
                   help="默认水平反转；--no-invert-x 恢复原方向")
    p.add_argument("--invert-y", action="store_true")
    p.add_argument("--seconds", type=float, default=0, help="限时运行；0 为不限时")
    p.add_argument("--headless", action="store_true", help="无窗口诊断，始终禁止鼠标移动")
    return p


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
        controller = Controller(args.sensitivity, args.deadzone, args.smoothing)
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
            cv2.createTrackbar("Sensitivity", name, int(args.sensitivity), 100, lambda _: None)
            cv2.createTrackbar("Dead zone deg", name, int(args.deadzone), 15, lambda _: None)
            cv2.createTrackbar("Smooth ms", name, int(args.smoothing * 1000), 1000, lambda _: None)
        print("LOCAL ONLY; M: mouse on/off; C: calibrate; ESC: exit. Mouse starts OFF.", flush=True)
        last_stamp = -1.0
        previous = time.monotonic()
        started = previous
        while not args.seconds or time.monotonic() - started < args.seconds:
            now = time.monotonic()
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
                age = time.monotonic() - stamp
                frames += 1
                faces += pose is not None
                latency_sum += age
            elif sample and now - sample[0] <= 0.25:
                # 不重复推理或重复使用同一帧控制光标。
                if not args.headless and cv2.waitKey(1) & 0xFF == 27:
                    break
                time.sleep(0.002)
                continue
            elif now - started > 5 and sample is None:
                raise RuntimeError("摄像头 5 秒内未返回图像")
            dt = time.monotonic() - previous
            previous = time.monotonic()
            if not args.headless:
                controller.sensitivity = max(1, cv2.getTrackbarPos("Sensitivity", name))
                controller.deadzone = cv2.getTrackbarPos("Dead zone deg", name)
                controller.smoothing = max(0.01, cv2.getTrackbarPos("Smooth ms", name) / 1000)
            point = controller.step(pose, age, dt, cursor.position(), cursor.size(),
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
            ]
            for i, line in enumerate(lines):
                cv2.putText(display, line, (8, 22 + i * 23), cv2.FONT_HERSHEY_SIMPLEX,
                            0.46, (0, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow(name, display)
            key = cv2.waitKey(1) & 0xFF
            if key == 27 or cv2.getWindowProperty(name, cv2.WND_PROP_VISIBLE) < 1:
                break
            if key in (ord('c'), ord('C')) and age <= .25:
                controller.calibrate(pose)
            if key in (ord('m'), ord('M')) and pose and age <= .25:
                controller.toggle()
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
