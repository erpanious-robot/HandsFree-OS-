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
        self.finished = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        cap = None
        try:
            import cv2
            cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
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
            self._fail(exc)
        finally:
            try:
                if cap is not None:
                    cap.release()
            except Exception as exc:
                self._fail(f"摄像头资源释放失败：{exc}")
            finally:
                self.finished.set()

    def _fail(self, error):
        with self.lock:
            message = str(error) or type(error).__name__
            self.error = f"{self.error}; {message}" if self.error else message
            self.latest = None
        self.stop.set()

    def _raise_if_failed_locked(self):
        if self.error:
            raise RuntimeError(self.error)
        if self.finished.is_set() or self.stop.is_set():
            raise RuntimeError("摄像头采集已停止")

    def raise_if_failed(self):
        with self.lock:
            self._raise_if_failed_locked()

    def read(self):
        with self.lock:
            self._raise_if_failed_locked()
            return self.latest

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1)
        if self.thread.is_alive():
            self._fail("摄像头驱动未响应；已停止控制，等待进程退出回收设备")
