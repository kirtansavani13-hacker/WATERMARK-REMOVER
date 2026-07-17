import subprocess

def get_video_fps(video_path: str) -> float:
    """
    Extracts the frame rate (FPS) of the video using ffprobe.
    """
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate",
        "-of", "default=noprint_wrappers=1:nokey=1", video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        fps_str = result.stdout.strip()
        if "/" in fps_str:
            num, den = fps_str.split("/")
            return float(num) / float(den)
        return float(fps_str)
    except Exception as e:
        # Fallback to standard 24.0 if extraction fails
        print(f"Error getting video FPS: {e}. Falling back to 24.0")
        return 24.0

def get_video_resolution(video_path: str) -> tuple[int, int]:
    """
    Extracts the resolution (width, height) of the video using ffprobe.
    """
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=s=x:p=0", video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        res_str = result.stdout.strip()
        w_str, h_str = res_str.split("x")
        return int(w_str), int(h_str)
    except Exception as e:
        raise Exception(f"Failed to read video resolution using ffprobe: {e}")

def has_audio(video_path: str) -> bool:
    """
    Checks if the video has an audio stream.
    """
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=index",
        "-of", "default=noprint_wrappers=1:nokey=1", video_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return len(result.stdout.strip()) > 0
    except Exception:
        return False
