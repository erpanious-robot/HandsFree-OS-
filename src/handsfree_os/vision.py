"""官方 Tasks API 与 canonical face 变换矩阵姿态分解。"""
from dataclasses import dataclass
from pathlib import Path
import math
import numpy as np


@dataclass(frozen=True)
class Pose:
    yaw: float
    pitch: float


def estimate_pose(matrix) -> Pose:
    m = np.asarray(matrix, dtype=float)
    if m.shape != (4, 4) or not np.isfinite(m).all():
        raise ValueError("无效的人脸变换矩阵")
    if not np.allclose(m[3], [0, 0, 0, 1], atol=1e-5):
        raise ValueError("不是仿射人脸变换")
    # 去除模型尺度；平移不影响头部旋转。拒绝退化/镜像矩阵。
    u, singular, vt = np.linalg.svd(m[:3, :3])
    if min(singular) < 1e-6 or max(singular) / min(singular) > 1.2:
        raise ValueError("退化的人脸变换")
    r = u @ vt
    if np.linalg.det(r) < 0:
        raise ValueError("反射矩阵不是头部旋转")
    yaw = math.degrees(math.atan2(-r[2, 0], math.hypot(r[0, 0], r[1, 0])))
    pitch = math.degrees(math.atan2(r[2, 1], r[2, 2]))
    if abs(yaw) > 55 or abs(pitch) > 55:
        raise ValueError("姿态超出 PoC 控制范围")
    return Pose(yaw, pitch)


class Tracker:
    def __init__(self, model):
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        self.mp = mp
        self.last_ms = -1
        self.task = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(
                # 以 Python 读取模型，绕过部分 Windows 原生库的中文路径限制。
                base_options=python.BaseOptions(model_asset_buffer=Path(model).read_bytes()),
                running_mode=vision.RunningMode.VIDEO,
                num_faces=1,
                min_face_detection_confidence=0.6,
                min_face_presence_confidence=0.6,
                min_tracking_confidence=0.6,
                output_facial_transformation_matrixes=True,
            )
        )

    def detect(self, rgb, timestamp):
        self.last_ms = max(self.last_ms + 1, int(timestamp * 1000))
        result = self.task.detect_for_video(
            self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), self.last_ms
        )
        if len(result.face_landmarks) != 1 or not result.facial_transformation_matrixes:
            return None, []
        landmarks = result.face_landmarks[0]
        if len(landmarks) != 478:
            return None, []
        if any(not math.isfinite(v) for p in landmarks for v in (p.x, p.y, p.z)):
            return None, []
        if any(not (0 <= p.x <= 1 and 0 <= p.y <= 1) for p in landmarks):
            return None, []
        try:
            return estimate_pose(result.facial_transformation_matrixes[0]), landmarks
        except ValueError:
            return None, landmarks

    def close(self):
        self.task.close()
