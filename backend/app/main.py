import os
import sys
import time
import asyncio          
# pyrefly: ignore [missing-import]
import torch

# Ensure parent directory is in sys.path to allow running directly from app/ or backend/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from contextlib import asynccontextmanager  
# pyrefly: ignore [missing-import]
from fastapi import FastAPI 
# pyrefly: ignore [missing-import]  
from fastapi.middleware.cors import CORSMiddleware  
from app.routers.video import router as video_router
from app.services.watermark import LaMaInpainter  
# pyrefly: ignore [missing-import]
import app.state as state

# --- Expired File Cleaner Loop ---
async def cleanup_expired_files_loop():
    """
    Background loop that runs every 10 minutes to delete uploaded/processed files
    and clear job histories older than 24 hours (86400 seconds).
    """
    while True:
        try:
            await asyncio.sleep(600)  # Check every 10 minutes
            now = time.time()
            expired_job_ids = []
            
            for job_id, job in list(state.jobs.items()):
                # Expire after 24 hours
                if now - job["created_at"] > 86400:
                    expired_job_ids.append(job_id)
                    
            for job_id in expired_job_ids:
                job_info = state.jobs.pop(job_id, None)
                if job_info:
                    print(f"Expiring job ID {job_id} (reached 24h limit)")
                    # Delete file paths from disk
                    for path in [job_info.get("input_path"), job_info.get("output_path")]:
                        if path and os.path.exists(path):
                            try:
                                os.remove(path)
                                print(f"Successfully deleted expired temp file: {path}")
                            except Exception as e:
                                print(f"Error deleting expired file {path}: {e}")
        except Exception as err:
            print(f"Exception inside cleanup loop: {err}")


# --- FastAPI Lifespan Manager ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup Events
    print("Application lifespan startup initiated.")
    
    # Initialize and cache model weights
    try:
        state.inpainter = LaMaInpainter()
    except Exception as e:
        print(f"CRITICAL ERROR: Failed to load LaMa model on startup: {e}")
        print("Model inference will fail on frame-processing requests.")
        
    # Start the async temporary file cleaner loop
    cleanup_task = asyncio.create_task(cleanup_expired_files_loop())
    
    yield
    
    # Shutdown Events
    print("Application lifespan shutdown initiated.")
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass


# --- App Configuration ---
app = FastAPI(
    title="Gemini Watermark Remover API",
    description="FastAPI service for removing video watermarks using deep learning image inpainting.",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS Middleware
allowed_origins_str = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:3001")
origins = [org.strip() for org in allowed_origins_str.split(",") if org.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routes
app.include_router(video_router, tags=["Video Processing"])

# Health Check Route
@app.get("/")
async def health_check():
    return {
        "status": "healthy",
        "service": "watermark-backend",
        "device": "cuda" if torch.cuda.is_available() else "cpu",
        "queue_size": len(state.jobs)
    }
