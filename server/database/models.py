"""
Pydantic schemas for request/response models.
"""

from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# ---------- Student ----------

class StudentCreate(BaseModel):
    student_id: str
    name: str
    faculty: str = ""


class StudentResponse(BaseModel):
    id: int
    student_id: str
    name: str
    faculty: str
    created_at: str
    photo_count: int = 0


# ---------- Attendance ----------

class AttendanceRequest(BaseModel):
    image: str  # base64 encoded JPEG
    camera_id: str = "CAM-01"


class CandidateItem(BaseModel):
    student_id: str
    name: str
    confidence: float
    distance: float


class AttendanceResult(BaseModel):
    success: bool
    log_id: Optional[int] = None
    student_id: Optional[str] = None
    name: Optional[str] = None
    confidence: float = 0.0
    distance: float = 1.0
    status: str = "unknown"
    message: str = ""
    candidates: List[CandidateItem] = []


class ConfirmRequest(BaseModel):
    student_id: str
    camera_id: str = "CAM-01"


class AttendanceLogResponse(BaseModel):
    id: int
    student_id: Optional[str]
    name: Optional[str] = None
    timestamp: str
    camera_id: str
    confidence: float
    distance: float
    status: str


class AttendanceUpdate(BaseModel):
    status: str  # "confirmed" or "rejected"
