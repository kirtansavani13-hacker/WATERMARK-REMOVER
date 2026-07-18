import os
import asyncio

# Global jobs repository
jobs = {}

# Limit concurrent video processing tasks to 2
semaphore = asyncio.Semaphore(2)

# Global LaMa inpainter instance (loaded on startup)
inpainter = None

# Optional Supabase Client initialization
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
supabase_client = None

if SUPABASE_URL and SUPABASE_KEY:
    try:
        from supabase import create_client
        supabase_client = create_client(SUPABASE_URL, SUPABASE_KEY)
        print("Supabase client initialized successfully. Operating in database/storage mode.")
    except Exception as e:
        print(f"Failed to initialize Supabase client: {e}")
else:
    print("Supabase credentials not provided. Operating in local in-memory mode.")
