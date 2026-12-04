"""追踪结果及姿态范围的唯一来源。"""
from dataclasses import dataclass, field
from enum import Enum
import math

YAW_LIMIT = 55.0
PITCH_LIMIT = 70.0


@dataclass(frozen=True)
class Pose:
    yaw: float
    pitch: float


class TrackingStatus(str, Enum):
    FACE_NOT_FOUND = 'FACE_NOT_FOUND'
    POSE_OUT_OF_RANGE = 'POSE_OUT_OF_RANGE'
    POSE_INVALID = 'POSE_INVALID'
    TRACKING_OK = 'TRACKING_OK'


def pose_status(pose):
    if pose is None:
        return TrackingStatus.FACE_NOT_FOUND
    if not all(math.isfinite(v) for v in (pose.yaw, pose.pitch)):
        return TrackingStatus.POSE_INVALID
    if abs(pose.yaw) > YAW_LIMIT + 1e-9 or abs(pose.pitch) > PITCH_LIMIT + 1e-9:
        return TrackingStatus.POSE_OUT_OF_RANGE
    return TrackingStatus.TRACKING_OK


@dataclass(frozen=True)
class TrackingResult:
    status: TrackingStatus
    pose: Pose | None = None
    landmarks: list = field(default_factory=list)
    detail: str = ''
