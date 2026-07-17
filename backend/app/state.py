import asyncio

# Global jobs repository
# Schema:
# {
#     job_id: {
#         "status": "queued" | "processing" | "ready" | "failed",
#         "progress": int (0-100),
#         "input_path": str,
#         "output_path": str,
#         "created_at": float (timestamp),
#         "error": str | None
#     }
# }
jobs = {}

# Limit concurrent video processing tasks to 2
semaphore = asyncio.Semaphore(2)

# Global LaMa inpainter instance (loaded on startup)
inpainter = None
