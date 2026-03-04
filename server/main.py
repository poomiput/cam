"""
Face Attendance System — FastAPI Server Entry Point
"""

import os
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Add server directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database.db import init_db
from core.encoding_manager import load_encodings
from api.attendance import router as attendance_router
from api.students import router as students_router
from api.reports import router as reports_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup
    print("=" * 50)
    print("  Face Attendance System — Starting...")
    print("=" * 50)
    await init_db()
    load_encodings()
    print("[Server] Ready to accept connections")
    yield
    # Shutdown
    print("[Server] Shutting down...")


app = FastAPI(
    title="Face Attendance System",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(attendance_router)
app.include_router(students_router)
app.include_router(reports_router)

# Serve snapshots as static files
from config import SNAPSHOTS_DIR
app.mount("/snapshots", StaticFiles(directory=SNAPSHOTS_DIR), name="snapshots")

# Serve web frontend
web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
if os.path.exists(web_dir):
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
