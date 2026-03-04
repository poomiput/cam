"""
Face detection using the face_recognition library (dlib).
"""

import face_recognition
import numpy as np


def detect_faces(image: np.ndarray) -> list:
    """
    Detect faces in an image.
    Returns list of face locations as (top, right, bottom, left) tuples.
    """
    face_locations = face_recognition.face_locations(image, model="hog")
    return face_locations


def get_face_encodings(image: np.ndarray, face_locations: list = None) -> list:
    """
    Get 128-d face encodings for each face found in the image.
    """
    if face_locations is None:
        face_locations = detect_faces(image)
    encodings = face_recognition.face_encodings(image, face_locations)
    return encodings
