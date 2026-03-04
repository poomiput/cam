"""
CRUD operations using aiosqlite with raw SQL.
"""

import aiosqlite
from datetime import datetime, timedelta
from typing import Optional
from config import COOLDOWN_MINUTES


# ==================== Students ====================

async def create_student(db: aiosqlite.Connection, student_id: str, name: str, faculty: str = "") -> dict:
    """Insert a new student."""
    await db.execute(
        "INSERT INTO students (student_id, name, faculty) VALUES (?, ?, ?)",
        (student_id, name, faculty),
    )
    await db.commit()
    cursor = await db.execute(
        "SELECT * FROM students WHERE student_id = ?", (student_id,)
    )
    row = await cursor.fetchone()
    return dict(row) if row else {}


async def get_all_students(db: aiosqlite.Connection) -> list[dict]:
    """Return all students."""
    cursor = await db.execute("SELECT * FROM students ORDER BY created_at DESC")
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_student_by_sid(db: aiosqlite.Connection, student_id: str) -> Optional[dict]:
    """Get a single student by student_id."""
    cursor = await db.execute("SELECT * FROM students WHERE student_id = ?", (student_id,))
    row = await cursor.fetchone()
    return dict(row) if row else None


async def delete_student(db: aiosqlite.Connection, student_id: str):
    """Delete a student by student_id."""
    await db.execute("DELETE FROM attendance_logs WHERE student_id = ?", (student_id,))
    await db.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
    await db.commit()


# ==================== Attendance ====================

async def create_attendance_log(
    db: aiosqlite.Connection,
    student_id: Optional[str],
    camera_id: str,
    confidence: float,
    distance: float,
    status: str,
    photo_path: str = "",
) -> dict:
    """Insert an attendance log entry."""
    await db.execute(
        """INSERT INTO attendance_logs
           (student_id, camera_id, confidence, distance, status, photo_path)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (student_id, camera_id, confidence, distance, status, photo_path),
    )
    await db.commit()
    cursor = await db.execute(
        "SELECT * FROM attendance_logs ORDER BY id DESC LIMIT 1"
    )
    row = await cursor.fetchone()
    return dict(row) if row else {}


async def check_cooldown(db: aiosqlite.Connection, student_id: str) -> bool:
    """Return True if student checked in within the cooldown period."""
    cutoff = (datetime.now() - timedelta(minutes=COOLDOWN_MINUTES)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    cursor = await db.execute(
        """SELECT COUNT(*) as cnt FROM attendance_logs
           WHERE student_id = ? AND status = 'confirmed'
           AND timestamp >= ?""",
        (student_id, cutoff),
    )
    row = await cursor.fetchone()
    return row["cnt"] > 0 if row else False


async def get_attendance_logs(
    db: aiosqlite.Connection,
    date: Optional[str] = None,
    status: Optional[str] = None,
) -> list[dict]:
    """Get attendance logs with optional date and status filters."""
    query = """
        SELECT a.*, s.name
        FROM attendance_logs a
        LEFT JOIN students s ON a.student_id = s.student_id
        WHERE 1=1
    """
    params: list = []

    if date:
        query += " AND DATE(a.timestamp) = ?"
        params.append(date)
    if status:
        query += " AND a.status = ?"
        params.append(status)

    query += " ORDER BY a.timestamp DESC"

    cursor = await db.execute(query, params)
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def update_attendance_status(db: aiosqlite.Connection, log_id: int, new_status: str) -> Optional[dict]:
    """Update the status of an attendance log (approve/reject)."""
    await db.execute(
        "UPDATE attendance_logs SET status = ? WHERE id = ?",
        (new_status, log_id),
    )
    await db.commit()
    cursor = await db.execute(
        """SELECT a.*, s.name
           FROM attendance_logs a
           LEFT JOIN students s ON a.student_id = s.student_id
           WHERE a.id = ?""",
        (log_id,),
    )
    row = await cursor.fetchone()
    return dict(row) if row else None
