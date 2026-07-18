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
            
            if state.supabase_client:
                try:
                    state.supabase_client.table("jobs").update({
                        "status": "processing",
                        "progress": 5
                    }).eq("job_id", job_id).execute()
                except Exception as e:
                    print(f"Supabase update error: {e}")
            
            if state.inpainter is None:
                raise Exception("LaMa model is not initialized on the server.")
                
            loop = asyncio.get_running_loop()
            
            def progress_callback(pct):
                # Scale frame processing progress (0-100) to overall progress (10-90)
                progress_val = 10 + int(pct * 0.8)
                job["progress"] = progress_val
                if state.supabase_client:
                    try:
                        state.supabase_client.table("jobs").update({
                            "status": "processing",
                            "progress": progress_val
                        }).eq("job_id", job_id).execute()
                    except Exception as e:
                        print(f"Supabase progress update error: {e}")
                
            # Run CPU-bound image inpainting and video encoding in thread executor
            await loop.run_in_executor(
                None,
                process_video,
                job["input_path"],
                job["output_path"],
                state.inpainter,
                progress_callback
            )
            
            output_url = None
            if state.supabase_client:
                # Upload clean output file to Supabase storage
                bucket_name = "videos"
                storage_path = f"{job_id}_clean.mp4"
                print(f"Uploading clean video to Supabase Storage for job {job_id}...")
                with open(job["output_path"], "rb") as f:
                    state.supabase_client.storage.from_(bucket_name).upload(
                        file=f,
                        path=storage_path,
                        file_options={"content-type": "video/mp4"}
                    )
                output_url = state.supabase_client.storage.from_(bucket_name).get_public_url(storage_path)
                print(f"Clean video uploaded. Public URL: {output_url}")
            
            job["status"] = "ready"
            job["progress"] = 100
            
            if state.supabase_client:
                try:
                    state.supabase_client.table("jobs").update({
                        "status": "ready",
                        "progress": 100,
                        "output_url": output_url
                    }).eq("job_id", job_id).execute()
                except Exception as e:
                    print(f"Supabase status ready update error: {e}")
            
            # Delete original input video to free up storage space
            if os.path.exists(job["input_path"]):
                os.remove(job["input_path"])
                
            # Clean up local output file as well if saved to cloud to preserve disk space
            if state.supabase_client and os.path.exists(job["output_path"]):
                os.remove(job["output_path"])
                
    except Exception as e:
        print(f"Error processing video for job {job_id}: {e}")
        job["status"] = "failed"
        job["error"] = str(e)
        
        if state.supabase_client:
            try:
                state.supabase_client.table("jobs").update({
                    "status": "failed",
                    "error": str(e)
                }).eq("job_id", job_id).execute()
            except Exception as se:
                print(f"Supabase failed update error: {se}")
        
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
    
    if state.supabase_client:
        try:
            state.supabase_client.table("jobs").insert({
                "job_id": job_id,
                "status": "queued",
                "progress": 0
            }).execute()
        except Exception as e:
            print(f"Failed to insert job into Supabase database: {e}")
            
    # Spawn background task
    asyncio.create_task(process_video_job(job_id))
    
    return {"job_id": job_id, "status": "queued"}


@router.get("/status/{job_id}")
async def get_status(job_id: str):
    # Try querying Supabase first if active
    if state.supabase_client:
        try:
            res = state.supabase_client.table("jobs").select("*").eq("job_id", job_id).execute()
            if res.data:
                db_job = res.data[0]
                download_url = None
                if db_job["status"] == "ready":
                    download_url = db_job["output_url"]
                return {
                    "job_id": job_id,
                    "status": db_job["status"],
                    "progress": db_job["progress"],
                    "download_url": download_url,
                    "error": db_job["error"]
                }
        except Exception as e:
            print(f"Failed to query job status from Supabase: {e}")
            
    # Fallback to local memory state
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
