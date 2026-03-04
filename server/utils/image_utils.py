"""
Image utility functions: base64 decode, resize.
"""

import base64
import io
import numpy as np
from PIL import Image


def decode_base64_image(b64_string: str) -> np.ndarray:
    """
    Decode a base64-encoded JPEG/PNG string to a numpy RGB array.
    Handles optional data URI prefix (data:image/jpeg;base64,...).
    """
    # Strip data URI prefix if present
    if "," in b64_string:
        b64_string = b64_string.split(",", 1)[1]

    image_data = base64.b64decode(b64_string)
    image = Image.open(io.BytesIO(image_data))
    image = image.convert("RGB")
    return np.array(image)


def resize_image(image: np.ndarray, max_width: int = 640) -> np.ndarray:
    """Resize image if wider than max_width to speed up face detection."""
    h, w = image.shape[:2]
    if w <= max_width:
        return image
    ratio = max_width / w
    new_h = int(h * ratio)
    pil_img = Image.fromarray(image)
    pil_img = pil_img.resize((max_width, new_h), Image.LANCZOS)
    return np.array(pil_img)


def save_image_to_file(image: np.ndarray, path: str):
    """Save a numpy RGB array as JPEG."""
    pil_img = Image.fromarray(image)
    pil_img.save(path, "JPEG", quality=85)
