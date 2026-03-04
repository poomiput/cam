"""
Attendance API routes.
"""

import os
import requests
from datetime import datetime
from fastapi import APIRouter, HTTPException

from database.db import get_db
from database.models import (
    AttendanceRequest,
    AttendanceResult,
    AttendanceUpdate,
    ConfirmRequest,
    CandidateItem,
)
from database.crud import (
    create_attendance_log,
    check_cooldown,
    get_attendance_logs,
    update_attendance_status,
    get_student_by_sid,
)
from core.face_detector import detect_faces, get_face_encodings
from core.face_recognizer import recognize_face, recognize_face_top_n
from core.encoding_manager import get_known_encodings
from utils.image_utils import decode_base64_image, resize_image, save_image_to_file
from config import LINE_NOTIFY_TOKEN, SNAPSHOTS_DIR

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


def send_line_notify(message: str):
    """Send a LINE Notify message (fire-and-forget)."""
    if not LINE_NOTIFY_TOKEN:
        return
    try:
        requests.post(
            "https://notify-api.line.me/api/notify",
            headers={"Authorization": f"Bearer {LINE_NOTIFY_TOKEN}"},
            data={"message": message},
            timeout=5,
        )
    except Exception as e:
        print(f"[LINE] Failed to send notification: {e}")


@router.post("", response_model=AttendanceResult)
async def record_attendance(req: AttendanceRequest):
    """
    Receive a base64 image, detect face, recognize,
    and return top 5 candidates for the ESP32 to display.
    Also does auto-confirm if the best match is very confident.
    """
    # Decode image
    try:
        image = decode_base64_image(req.image)
        print(f"[Attendance] Received image: {len(req.image)} chars base64, decoded shape: {image.shape}")
        image = resize_image(image)
        print(f"[Attendance] Resized image shape: {image.shape}")
    except Exception as e:
        print(f"[Attendance] ERROR decoding image: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid image: {e}")

    # Save snapshot to disk
    snapshot_name = datetime.now().strftime("%Y%m%d_%H%M%S") + ".jpg"
    snapshot_path = os.path.join(SNAPSHOTS_DIR, snapshot_name)
    try:
        save_image_to_file(image, snapshot_path)
        print(f"[Attendance] Saved snapshot: {snapshot_name}")
    except Exception as e:
        print(f"[Attendance] WARNING: could not save snapshot: {e}")
        snapshot_name = ""

    # Detect faces
    face_locations = detect_faces(image)
    print(f"[Attendance] Face locations found: {len(face_locations)} — {face_locations}")
    if not face_locations:
        return AttendanceResult(
            success=False,
            status="no_face",
            message="No face detected in image",
        )

    # Get encoding for the first (largest) face
    encodings = get_face_encodings(image, face_locations)
    if not encodings:
        return AttendanceResult(
            success=False,
            status="no_face",
            message="Could not encode face",
        )

    # Get top 5 candidates
    known = get_known_encodings()
    candidates_raw = recognize_face_top_n(encodings[0], known, top_n=5)
    candidates = [
        CandidateItem(
            student_id=c["student_id"],
            name=c["name"],
            confidence=c["confidence"],
            distance=c["distance"],
        )
        for c in candidates_raw
    ]

    # Also get the single best match for status
    result = recognize_face(encodings[0], known)

    if not candidates:
        return AttendanceResult(
            success=False,
            status="unknown",
            message="No matching students found",
            candidates=[],
        )

    # If best match is confirmed, auto-log it
    if result["status"] == "confirmed" and result["student_id"]:
        db = await get_db()
        try:
            in_cooldown = await check_cooldown(db, result["student_id"])
            if in_cooldown:
                return AttendanceResult(
                    success=False,
                    student_id=result["student_id"],
                    name=result["name"],
                    confidence=result["confidence"],
                    distance=result["distance"],
                    status="cooldown",
                    message=f"{result['name']} already checked in recently",
                    candidates=candidates,
                )

            log = await create_attendance_log(
                db,
                result["student_id"],
                req.camera_id,
                result["confidence"],
                result["distance"],
                "confirmed",
                snapshot_name,
            )

            now_str = datetime.now().strftime("%H:%M:%S")
            send_line_notify(f"\n✅ {result['name']} checked in at {now_str}")

            return AttendanceResult(
                success=True,
                log_id=log.get("id"),
                student_id=result["student_id"],
                name=result["name"],
                confidence=result["confidence"],
                distance=result["distance"],
                status="confirmed",
                message=f"✅ {result['name']} checked in successfully",
                candidates=candidates,
            )
        finally:
            await db.close()

    # Otherwise return candidates for manual selection
    return AttendanceResult(
        success=False,
        student_id=result.get("student_id"),
        name=result.get("name"),
        confidence=result.get("confidence", 0),
        distance=result.get("distance", 1.0),
        status="select",  # tell ESP32 to show candidate list
        message="Please select your ID",
        candidates=candidates,
    )


@router.post("/confirm")
async def confirm_selection(req: ConfirmRequest):
    """
    ESP32 sends the student_id that the user selected from the top-5 list.
    Creates a confirmed attendance log.
    """
    db = await get_db()
    try:
        # Check cooldown
        in_cooldown = await check_cooldown(db, req.student_id)
        if in_cooldown:
            student = await get_student_by_sid(db, req.student_id)
            name = student["name"] if student else req.student_id
            return {
                "success": False,
                "status": "cooldown",
                "message": f"{name} already checked in recently",
            }

        # Look up student name
        student = await get_student_by_sid(db, req.student_id)
        name = student["name"] if student else req.student_id

        # Create confirmed log
        log = await create_attendance_log(
            db,
            req.student_id,
            req.camera_id,
            100.0,  # manual confirm = 100% confidence
            0.0,
            "confirmed",
            "",
        )

        # LINE Notify
        now_str = datetime.now().strftime("%H:%M:%S")
        send_line_notify(f"\n✅ {name} checked in at {now_str} (manual)")

        return {
            "success": True,
            "status": "confirmed",
            "student_id": req.student_id,
            "name": name,
            "message": f"✅ {name} confirmed",
        }
    finally:
        await db.close()


@router.get("/logs")
async def list_logs(date: str = None, status: str = None):
    """List attendance logs with optional date and status filters."""
    db = await get_db()
    try:
        logs = await get_attendance_logs(db, date=date, status=status)
        return {"logs": logs}
    finally:
        await db.close()


@router.patch("/{log_id}")
async def approve_or_reject(log_id: int, update: AttendanceUpdate):
    """Manually approve or reject an uncertain entry."""
    if update.status not in ("confirmed", "rejected"):
        raise HTTPException(
            status_code=400, detail="Status must be 'confirmed' or 'rejected'"
        )
    db = await get_db()
    try:
        updated = await update_attendance_status(db, log_id, update.status)
        if not updated:
            raise HTTPException(status_code=404, detail="Log entry not found")

        # Send LINE notify if approved
        if update.status == "confirmed" and updated.get("name"):
            now = datetime.now().strftime("%H:%M:%S")
            send_line_notify(
                f"\n✅ {updated['name']} manually approved at {now}"
            )

        return {"success": True, "log": updated}
    finally:
        await db.close()
