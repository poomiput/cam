"""
Students API routes.
"""

import os
import shutil
from fastapi import APIRouter, HTTPException, UploadFile, File
from typing import List

from database.db import get_db
from database.models import StudentCreate, StudentResponse
from database.crud import (
    create_student as db_create_student,
    get_all_students,
    get_student_by_sid,
    delete_student as db_delete_student,
)
from core.encoding_manager import add_student_encoding, remove_student_encoding
from utils.image_utils import decode_base64_image
from config import FACE_DB_DIR

import face_recognition
import numpy as np
from PIL import Image

router = APIRouter(prefix="/api/students", tags=["Students"])


def _get_student_dir(student_id: str, name: str) -> str:
    """Get or create the face_db directory for a student."""
    dir_name = f"{student_id}_{name}".replace(" ", "_")
    dir_path = os.path.join(FACE_DB_DIR, dir_name)
    os.makedirs(dir_path, exist_ok=True)
    return dir_path


def _count_photos(student_id: str, name: str) -> int:
    """Count how many photos a student has."""
    dir_name = f"{student_id}_{name}".replace(" ", "_")
    dir_path = os.path.join(FACE_DB_DIR, dir_name)
    if not os.path.exists(dir_path):
        return 0
    return len([f for f in os.listdir(dir_path)
                if f.lower().endswith(('.jpg', '.jpeg', '.png'))])


@router.get("")
async def list_students():
    """List all students with photo counts."""
    db = await get_db()
    try:
        students = await get_all_students(db)
        # Add photo count
        for s in students:
            s["photo_count"] = _count_photos(s["student_id"], s["name"])
        return {"students": students}
    finally:
        await db.close()


@router.post("")
async def create_student(student: StudentCreate):
    """Create a new student."""
    db = await get_db()
    try:
        existing = await get_student_by_sid(db, student.student_id)
        if existing:
            raise HTTPException(status_code=409, detail="Student ID already exists")
        result = await db_create_student(
            db, student.student_id, student.name, student.faculty
        )
        # Create face_db directory
        _get_student_dir(student.student_id, student.name)
        return {"success": True, "student": result}
    finally:
        await db.close()


@router.post("/{student_id}/photos")
async def upload_photos(student_id: str, files: List[UploadFile] = File(...)):
    """Upload face photos for a student. Accepts multiple files."""
    db = await get_db()
    try:
        student = await get_student_by_sid(db, student_id)
        if not student:
            raise HTTPException(status_code=404, detail="Student not found")

        student_dir = _get_student_dir(student_id, student["name"])
        saved = 0
        errors = []

        for file in files:
            try:
                contents = await file.read()
                # Save file
                ext = os.path.splitext(file.filename)[1] or ".jpg"
                existing = len(os.listdir(student_dir))
                filename = f"photo_{existing + 1}{ext}"
                filepath = os.path.join(student_dir, filename)

                with open(filepath, "wb") as f:
                    f.write(contents)

                # Try to compute encoding
                img = face_recognition.load_image_file(filepath)
                success = add_student_encoding(student_id, student["name"], img)
                if success:
                    saved += 1
                else:
                    errors.append(f"{file.filename}: no face detected")
                    os.remove(filepath)  # Remove if no face found
            except Exception as e:
                errors.append(f"{file.filename}: {str(e)}")

        return {
            "success": saved > 0,
            "saved": saved,
            "errors": errors,
            "total_photos": _count_photos(student_id, student["name"]),
        }
    finally:
        await db.close()


@router.delete("/{student_id}")
async def delete_student(student_id: str):
    """Delete a student and their face data."""
    db = await get_db()
    try:
        student = await get_student_by_sid(db, student_id)
        if not student:
            raise HTTPException(status_code=404, detail="Student not found")

        # Delete face database directory
        dir_name = f"{student_id}_{student['name']}".replace(" ", "_")
        dir_path = os.path.join(FACE_DB_DIR, dir_name)
        if os.path.exists(dir_path):
            shutil.rmtree(dir_path)

        # Remove encodings
        remove_student_encoding(student_id)

        # Delete from database
        await db_delete_student(db, student_id)

        return {"success": True, "message": f"Student {student['name']} deleted"}
    finally:
        await db.close()
