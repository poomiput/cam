"""
Reports API routes: XLSX export and encoding rebuild.
"""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from database.db import get_db
from database.crud import get_attendance_logs
from utils.export_utils import generate_xlsx
from core.encoding_manager import rebuild_encodings

router = APIRouter(tags=["Reports"])


@router.get("/api/attendance/export")
async def export_xlsx(date: str = None, status: str = None):
    """Download attendance logs as an XLSX file."""
    db = await get_db()
    try:
        logs = await get_attendance_logs(db, date=date, status=status)
        buffer = generate_xlsx(logs)
        filename = f"attendance_{date or 'all'}.xlsx"
        return StreamingResponse(
            buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        await db.close()


@router.post("/api/encodings/rebuild")
async def rebuild():
    """Recompute all face encodings from face_db."""
    encodings = rebuild_encodings()
    return {
        "success": True,
        "message": f"Rebuilt encodings for {len(encodings)} students",
        "students": list(encodings.keys()),
    }
