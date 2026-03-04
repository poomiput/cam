"""
Face recognition: compare an unknown face encoding against known encodings.
"""

import numpy as np
from config import CONFIRMED_THRESHOLD, UNCERTAIN_THRESHOLD


def recognize_face(
    unknown_encoding: np.ndarray,
    known_encodings: dict,
) -> dict:
    """
    Compare an unknown face encoding against all known encodings.

    known_encodings: {student_id: {"name": str, "encodings": list[np.ndarray]}}

    Returns:
        {
            "student_id": str or None,
            "name": str or None,
            "distance": float,
            "confidence": float (0-100),
            "status": "confirmed" | "uncertain" | "unknown"
        }
    """
    if not known_encodings:
        return {
            "student_id": None,
            "name": None,
            "distance": 1.0,
            "confidence": 0.0,
            "status": "unknown",
        }

    best_match = {
        "student_id": None,
        "name": None,
        "distance": 1.0,
        "confidence": 0.0,
        "status": "unknown",
    }

    for sid, data in known_encodings.items():
        if not data["encodings"]:
            continue

        # Compute distances to all encodings for this student
        distances = np.linalg.norm(
            np.array(data["encodings"]) - unknown_encoding, axis=1
        )
        min_distance = float(np.min(distances))

        if min_distance < best_match["distance"]:
            best_match["student_id"] = sid
            best_match["name"] = data["name"]
            best_match["distance"] = min_distance

    # Determine status based on distance thresholds
    dist = best_match["distance"]
    if dist < CONFIRMED_THRESHOLD:
        best_match["status"] = "confirmed"
        best_match["confidence"] = round((1 - dist) * 100, 1)
    elif dist < UNCERTAIN_THRESHOLD:
        best_match["status"] = "uncertain"
        best_match["confidence"] = round((1 - dist) * 100, 1)
    else:
        best_match["status"] = "unknown"
        best_match["confidence"] = round((1 - dist) * 100, 1)
        best_match["student_id"] = None
        best_match["name"] = None

    return best_match


def recognize_face_top_n(
    unknown_encoding: np.ndarray,
    known_encodings: dict,
    top_n: int = 5,
) -> list[dict]:
    """
    Return the top N closest candidates sorted by distance (best first).

    Each item: {"student_id": str, "name": str, "distance": float, "confidence": float}
    """
    if not known_encodings:
        return []

    candidates = []
    for sid, data in known_encodings.items():
        if not data["encodings"]:
            continue

        distances = np.linalg.norm(
            np.array(data["encodings"]) - unknown_encoding, axis=1
        )
        min_distance = float(np.min(distances))
        confidence = round((1 - min_distance) * 100, 1)

        candidates.append({
            "student_id": sid,
            "name": data["name"],
            "distance": min_distance,
            "confidence": confidence,
        })

    candidates.sort(key=lambda x: x["distance"])
    return candidates[:top_n]
