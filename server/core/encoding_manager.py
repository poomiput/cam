"""
Manage face encodings: load, save, rebuild from face_db.
"""

import os
import pickle
import numpy as np
import face_recognition

from config import FACE_DB_DIR, ENCODINGS_FILE


# In-memory cache
_known_encodings: dict = {}


def load_encodings() -> dict:
    """Load encodings from pickle file into memory."""
    global _known_encodings
    if os.path.exists(ENCODINGS_FILE):
        with open(ENCODINGS_FILE, "rb") as f:
            _known_encodings = pickle.load(f)
        print(f"[Encodings] Loaded {len(_known_encodings)} students from cache")
    else:
        _known_encodings = {}
        print("[Encodings] No encoding cache found, starting fresh")
    return _known_encodings


def save_encodings():
    """Save current encodings to pickle file."""
    with open(ENCODINGS_FILE, "wb") as f:
        pickle.dump(_known_encodings, f)
    print(f"[Encodings] Saved {len(_known_encodings)} students to cache")


def get_known_encodings() -> dict:
    """Get the current in-memory encodings."""
    return _known_encodings


def rebuild_encodings() -> dict:
    """
    Rebuild all encodings from face_db directory.
    Directory structure: face_db/{student_id}_{name}/photo1.jpg ...
    """
    global _known_encodings
    _known_encodings = {}

    if not os.path.exists(FACE_DB_DIR):
        save_encodings()
        return _known_encodings

    for folder_name in os.listdir(FACE_DB_DIR):
        folder_path = os.path.join(FACE_DB_DIR, folder_name)
        if not os.path.isdir(folder_path):
            continue

        # Parse student_id and name from folder name: "studentid_name"
        parts = folder_name.split("_", 1)
        if len(parts) < 2:
            student_id = parts[0]
            name = parts[0]
        else:
            student_id = parts[0]
            name = parts[1]

        encodings = []
        for img_file in os.listdir(folder_path):
            img_path = os.path.join(folder_path, img_file)
            if not img_file.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
                continue
            try:
                img = face_recognition.load_image_file(img_path)
                face_encs = face_recognition.face_encodings(img)
                if face_encs:
                    encodings.append(face_encs[0])
                    print(f"  [+] Encoded {img_file} for {name}")
                else:
                    print(f"  [!] No face found in {img_file}")
            except Exception as e:
                print(f"  [!] Error encoding {img_file}: {e}")

        if encodings:
            _known_encodings[student_id] = {
                "name": name,
                "encodings": encodings,
            }
            print(f"[Encodings] {name} ({student_id}): {len(encodings)} encodings")

    save_encodings()
    return _known_encodings


def add_student_encoding(student_id: str, name: str, image: np.ndarray) -> bool:
    """Add encoding for a single image to an existing or new student."""
    global _known_encodings
    face_encs = face_recognition.face_encodings(image)
    if not face_encs:
        return False

    if student_id not in _known_encodings:
        _known_encodings[student_id] = {"name": name, "encodings": []}

    _known_encodings[student_id]["encodings"].append(face_encs[0])
    _known_encodings[student_id]["name"] = name
    save_encodings()
    return True


def remove_student_encoding(student_id: str):
    """Remove all encodings for a student."""
    global _known_encodings
    if student_id in _known_encodings:
        del _known_encodings[student_id]
        save_encodings()
