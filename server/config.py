"""
Face Attendance System — Configuration
"""

import os

# --- Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FACE_DB_DIR = os.path.join(BASE_DIR, "face_db")
ENCODINGS_DIR = os.path.join(BASE_DIR, "encodings")
ENCODINGS_FILE = os.path.join(ENCODINGS_DIR, "encodings.pkl")
DATABASE_PATH = os.path.join(BASE_DIR, "attendance.db")

# --- Face Recognition Thresholds ---
# distance < CONFIRMED_THRESHOLD  →  confirmed (auto check-in)
# CONFIRMED_THRESHOLD <= distance < UNCERTAIN_THRESHOLD  →  uncertain
# distance >= UNCERTAIN_THRESHOLD  →  unknown
CONFIRMED_THRESHOLD = 0.45
UNCERTAIN_THRESHOLD = 0.65

# --- Cooldown ---
COOLDOWN_MINUTES = 5

# --- LINE Notify (optional) ---
LINE_NOTIFY_TOKEN = os.getenv("LINE_NOTIFY_TOKEN", "")

SNAPSHOTS_DIR = os.path.join(BASE_DIR, "snapshots")

# Ensure directories exist
os.makedirs(FACE_DB_DIR, exist_ok=True)
os.makedirs(ENCODINGS_DIR, exist_ok=True)
os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
