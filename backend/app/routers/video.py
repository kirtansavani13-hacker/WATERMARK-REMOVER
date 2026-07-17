import os
import uuid
import time
import asyncio
from fastapi import APIRouter, File, UploadFile, HTTPException, Depends, Request, status
from fastapi.responses import FileResponse, JSONResponse
import app.state as state
from app.services.watermark import process_video

router = APIRouter()

# --- In-Memory Rate Limiter ---
class InMemoryRateLimiter:
    def __init__(self, requests_limit: int, window_seconds: int):
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds
        self.history = {}

    def __call__(self, request: Request):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        
        # Filter out timestamps older than the rate limit window
        timestamps = self.history.get(client_ip, [])
        timestamps = [t for t in timestamps if now - t < self.window_seconds]
        
        if len(timestamps) >= self.requests_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many upload requests. Limit is 100 uploads per hour."
            )
            
        timestamps.append(now)
        self.history[client_ip] = timestamps

upload_limiter = InMemoryRateLimiter(requests_limit=100, window_seconds=3600)


# --- Background Processing Task ---
async def process_video_job(job_id: str):
    job = state.jobs.get(job_id)
    if not job:
        return
        
    try:
        # Wait in queue until semaphore slot is acquired (limits concurrency to 2)
        async with state.semaphore:
            job["status"] = "processing"
            job["progress"] = 5
            
            if state.inpainter is None:
                raise Exception("LaMa model is not initialized on the server.")
                
            loop = asyncio.get_running_loop()
            
            def progress_callback(pct):
                # Scale frame processing progress (0-100) to overall progress (10-90)
                job["progress"] = 10 + int(pct * 0.8)
                
            # Run CPU-bound image inpainting and video encoding in thread executor
            await loop.run_in_executor(
                None,
                process_video,
                job["input_path"],
                job["output_path"],
                state.inpainter,
                progress_callback
            )
            
            job["status"] = "ready"
            job["progress"] = 100
            
            # Delete original input video to free up storage space
            if os.path.exists(job["input_path"]):
                os.remove(job["input_path"])
                
    except Exception as e:
        print(f"Error processing video for job {job_id}: {e}")
        job["status"] = "failed"
        job["error"] = str(e)
        
        # Cleanup file resources on failure
        if os.path.exists(job["input_path"]):
            try:
                os.remove(job["input_path"])
            except Exception:
                pass
        if os.path.exists(job["output_path"]):
            try:
                os.remove(job["output_path"])
            except Exception:
                pass


# --- API Routes ---

@router.post("/upload")
async def upload_video(
    request: Request,
    file: UploadFile = File(...),
    _limiter = Depends(upload_limiter)
):
    # Enforce allowed video formats (MIME types)
    allowed_content_types = ["video/mp4", "video/quicktime", "video/webm"]
    if file.content_type not in allowed_content_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported video format. Allowed formats: MP4, MOV, WebM."
        )
        
    job_id = str(uuid.uuid4())
    input_path = f"/tmp/input_{job_id}.mp4"
    output_path = f"/tmp/output_{job_id}.mp4"
    
    # Read and stream the file upload on-the-fly to enforce max size and prevent RAM usage spikes
    file_size = 0
    max_size = int(os.environ.get("MAX_UPLOAD_SIZE", 524288000)) # 500 MB default
    
    try:
        with open(input_path, "wb") as buffer:
            while chunk := await file.read(1024 * 1024): # Read in 1MB chunks
                file_size += len(chunk)
                if file_size > max_size:
                    raise HTTPException(
                        status_code=400,
                        detail="Video file exceeds the 500 MB limit."
                    )
                buffer.write(chunk)
    except HTTPException:
        if os.path.exists(input_path):
            os.remove(input_path)
        raise
    except Exception as e:
        if os.path.exists(input_path):
            os.remove(input_path)
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")
        
    # Register job state
    state.jobs[job_id] = {
        "status": "queued",
        "progress": 0,
        "input_path": input_path,
        "output_path": output_path,
        "created_at": time.time(),
        "error": None
    }
    
    # Spawn background task
    asyncio.create_task(process_video_job(job_id))
    
    return {"job_id": job_id, "status": "queued"}


@router.get("/status/{job_id}")
async def get_status(job_id: str):
    job = state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
        
    response_data = {
        "job_id": job_id,
        "status": job["status"],
        "progress": job["progress"],
        "error": job["error"]
    }
    
    if job["status"] == "ready":
        response_data["download_url"] = f"/download/{job_id}"
        
    return response_data


@router.get("/download/{job_id}")
async def download_video(job_id: str):
    job = state.jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
        
    if job["status"] != "ready":
        raise HTTPException(status_code=400, detail="Processed video is not ready yet.")
        
    # Check link expiration (24 hours)
    if time.time() - job["created_at"] > 86400:
        raise HTTPException(status_code=410, detail="Download URL has expired (valid for 24h).")
        
    if not os.path.exists(job["output_path"]):
        raise HTTPException(status_code=404, detail="Video file not found on the server.")
        
    return FileResponse(
        path=job["output_path"],
        media_type="video/mp4",
        filename=f"clean_video_{job_id}.mp4"
    )
