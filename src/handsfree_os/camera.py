"""采集线程只保留最新帧，主循环不因摄像头 read 阻塞而继续移动。"""
import threading
import time


class Camera:
    def __init__(self, index):
        self.index = index
        self.lock = threading.Lock()
        self.latest = None
        self.error = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        import cv2
        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        try:
            if not cap.isOpened():
                raise RuntimeError(f"无法打开摄像头 {self.index}")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            while not self.stop.is_set():
                ok, frame = cap.read()
                if not ok or frame is None or frame.size == 0:
                    raise RuntimeError("摄像头断开或读取失败")
                with self.lock:
                    self.latest = (time.monotonic(), frame)
        except Exception as exc:
            self.error = str(exc)
        finally:
            cap.release()

    def read(self):
        with self.lock:
            return self.latest

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1)
