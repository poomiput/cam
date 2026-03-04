"""
Database connection and table initialization using aiosqlite.
"""

import aiosqlite
from config import DATABASE_PATH

DATABASE_URL = DATABASE_PATH

# SQL for creating tables
CREATE_STUDENTS_TABLE = """
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    faculty TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

CREATE_ATTENDANCE_LOGS_TABLE = """
CREATE TABLE IF NOT EXISTS attendance_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    camera_id TEXT DEFAULT 'CAM-01',
    confidence REAL DEFAULT 0.0,
    distance REAL DEFAULT 1.0,
    status TEXT DEFAULT 'unknown',
    photo_path TEXT DEFAULT '',
    FOREIGN KEY (student_id) REFERENCES students(student_id)
);
"""


async def get_db() -> aiosqlite.Connection:
    """Get a database connection."""
    db = await aiosqlite.connect(DATABASE_URL)
    db.row_factory = aiosqlite.Row
    return db


async def init_db():
    """Initialize the database and create tables."""
    db = await aiosqlite.connect(DATABASE_URL)
    try:
        await db.execute(CREATE_STUDENTS_TABLE)
        await db.execute(CREATE_ATTENDANCE_LOGS_TABLE)
        await db.commit()
        print(f"[DB] Database initialized at {DATABASE_URL}")
    finally:
        await db.close()
