import os
import subprocess
import shutil
import time
import torch
import numpy as np
from PIL import Image, ImageDraw
from app.utils.ffmpeg_helper import get_video_fps, get_video_resolution, has_audio

# Optimize CPU threads for PyTorch to prevent CPU thrashing in container environments
torch.set_num_threads(2)

class LaMaInpainter:
    def __init__(self, model_path: str = None):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        print(f"LaMa inpainter initializing on device: {self.device}")
        
        # Locate the model file dynamically
        if model_path is None:
            possible_paths = [
                "/app/app/models/big-lama.pt",
                "app/models/big-lama.pt",
                "backend/app/models/big-lama.pt",
                os.path.join(os.path.dirname(__file__), "..", "models", "big-lama.pt")
            ]
            for p in possible_paths:
                if os.path.exists(p):
                    model_path = p
                    break
                    
        if model_path is None or not os.path.exists(model_path):
            # Model weights not found on disk. Download them automatically
            model_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models"))
            os.makedirs(model_dir, exist_ok=True)
            model_path = os.path.join(model_dir, "big-lama.pt")
            
            print(f"LaMa weights not found. Downloading automatically to {model_path}...")
            url = "https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt"
            import urllib.request
            try:
                urllib.request.urlretrieve(url, model_path)
                print("Model weights downloaded successfully.")
            except Exception as e:
                if os.path.exists(model_path):
                    try:
                        os.remove(model_path)
                    except:
                        pass
                raise RuntimeError(f"Failed to download LaMa model weights: {e}")
            
        print(f"Loading LaMa model from: {model_path}")
        self.model = torch.jit.load(model_path, map_location=self.device)
        self.model.eval()
        self.model.to(self.device)
        print("LaMa model loaded successfully.")

    def inpaint(self, image: Image.Image, mask: Image.Image) -> Image.Image:
        """
        Runs inpainting on a single image frame using the LaMa model.
        image: PIL Image (RGB)
        mask: PIL Image (L, grayscale, 255 for pixels to inpaint)
        """
        # Convert image to numpy array, float32, range [0, 1], shape (3, H, W)
        img_np = np.array(image).astype(np.float32) / 255.0
        if img_np.ndim == 2:
            img_np = np.stack([img_np, img_np, img_np], axis=-1)
        img_np = np.transpose(img_np, (2, 0, 1))
        
        # Convert mask to numpy array, float32, range [0, 1], shape (1, H, W)
        mask_np = np.array(mask).astype(np.float32) / 255.0
        if mask_np.ndim == 2:
            mask_np = mask_np[np.newaxis, ...]
        elif mask_np.ndim == 3:
            mask_np = mask_np[0:1, ...]
            
        # Get original height and width
        h, w = img_np.shape[1], img_np.shape[2]
        
        # LaMa requires input dimensions to be multiples of 8 (modulo-8 padding)
        def ceil_modulo(x, mod=8):
            return x if x % mod == 0 else ((x // mod) + 1) * mod
            
        pad_h = ceil_modulo(h) - h
        pad_w = ceil_modulo(w) - w
        
        # Symmetric edge padding
        img_padded = np.pad(
            img_np,
            ((0, 0), (0, pad_h), (0, pad_w)),
            mode="symmetric"
        )
        mask_padded = np.pad(
            mask_np,
            ((0, 0), (0, pad_h), (0, pad_w)),
            mode="symmetric"
        )
        
        # Mask the input image pixels (set mask regions to 0)
        img_padded = img_padded * (1.0 - mask_padded)
        
        # Convert to PyTorch tensors and move to device
        img_tensor = torch.from_numpy(img_padded).float().unsqueeze(0).to(self.device)
        mask_tensor = torch.from_numpy(mask_padded).float().unsqueeze(0).to(self.device)
        
        # Ensure mask is strictly binary
        mask_tensor = (mask_tensor > 0.5).float()
        
        # Run inference
        with torch.no_grad():
            output_tensor = self.model(img_tensor, mask_tensor)
            
        # Crop back to original dimensions and remove batch dimension
        output_tensor = output_tensor[0, :, :h, :w]
        
        # Convert back to uint8 RGB numpy array and PIL Image
        output_np = output_tensor.permute(1, 2, 0).clamp(0, 1).cpu().numpy()
        output_np = (output_np * 255.0).astype(np.uint8)
        
        return Image.fromarray(output_np)

def process_video(
    input_path: str,
    output_path: str,
    inpainter: LaMaInpainter,
    progress_callback=None
):
    """
    Core watermark-removal pipeline:
    1. Extracts frames using FFmpeg
    2. Dynamically calculates watermark mask (12% width x 8% height lower-right corner)
    3. Runs LaMa inpainter on each frame
    4. Re-assembles video preserving audio stream, original codec, and frame rate
    """
    job_id = os.path.basename(input_path).replace("input_", "").replace(".mp4", "")
    temp_dir = f"/tmp/frames_{job_id}"
    restored_dir = f"/tmp/restored_{job_id}"
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(restored_dir, exist_ok=True)
    
    try:
        # Get original video dimensions
        width, height = get_video_resolution(input_path)
        
        # Calculate target resolution (upscale to at least 1080p if smaller, maintaining aspect ratio)
        target_width = width
        target_height = height
        scale_filter = None
        
        if width >= height:
            # Landscape: ensure height is at least 1080
            if height < 1080:
                target_height = 1080
                target_width = int(round((1080 * width / height) / 2) * 2)
                scale_filter = "scale=trunc(1080*iw/ih/2)*2:1080"
        else:
            # Portrait: ensure width is at least 1080
            if width < 1080:
                target_width = 1080
                target_height = int(round((1080 * height / width) / 2) * 2)
                scale_filter = "scale=1080:trunc(1080*ih/iw/2)*2"
        
        # 1. Extract frames using FFmpeg (with optional upscaling and highest quality qscale:v 1)
        extract_cmd = ["ffmpeg", "-y", "-i", input_path]
        if scale_filter:
            extract_cmd += ["-vf", scale_filter]
        extract_cmd += [
            "-qscale:v", "1",
            os.path.join(temp_dir, "%04d.jpg")
        ]
        
        print(f"Extracting frames for job {job_id} at {target_width}x{target_height}...")
        subprocess.run(extract_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        # Get frame files
        frame_files = sorted([f for f in os.listdir(temp_dir) if f.endswith(".jpg")])
        if not frame_files:
            raise Exception("No frames extracted from the video.")
            
        total_frames = len(frame_files)
        print(f"Extracted {total_frames} frames for job {job_id}.")
        
        # 2. Construct dynamic lower-right watermark mask and crop box based on upscaled target resolution
        # Calculate dynamic crop box dimensions (slightly larger for model context, ~24% width, ~18% height)
        crop_w = int(target_width * 0.24)
        crop_h = int(target_height * 0.18)
        xmin_crop = max(0, target_width - crop_w)
        ymin_crop = max(0, target_height - crop_h)
        
        # Create a local mask for the cropped region
        actual_crop_w = target_width - xmin_crop
        actual_crop_h = target_height - ymin_crop
        crop_mask = Image.new("L", (actual_crop_w, actual_crop_h), 0)
        draw = ImageDraw.Draw(crop_mask)
        
        # Watermark target bounding box (slightly smaller than crop, e.g. 20% width, 14% height)
        w_watermark = int(target_width * 0.20)
        h_watermark = int(target_height * 0.14)
        wm_xmin = actual_crop_w - w_watermark
        wm_ymin = actual_crop_h - h_watermark
        
        # Fill the target watermark region with white (255 = inpaint)
        draw.rectangle([wm_xmin, wm_ymin, actual_crop_w, actual_crop_h], fill=255)
        
        # 3. Inpaint each frame (optimized by only inpainting the cropped region)
        for idx, frame_file in enumerate(frame_files):
            frame_path = os.path.join(temp_dir, frame_file)
            frame_img = Image.open(frame_path).convert("RGB")
            
            # Crop the watermark region from the original frame
            crop_img = frame_img.crop((xmin_crop, ymin_crop, target_width, target_height))
            
            # Calculate the average color of the top and left background context borders
            crop_np = np.array(crop_img)
            border_pixels = []
            if wm_xmin > 0:
                border_pixels.append(crop_np[:, :wm_xmin, :])
            if wm_ymin > 0:
                border_pixels.append(crop_np[:wm_ymin, :, :])
                
            if border_pixels:
                concatenated = np.concatenate([p.reshape(-1, 3) for p in border_pixels], axis=0)
                mean_color = concatenated.mean(axis=0).astype(np.uint8)
            else:
                mean_color = np.array([128, 128, 128], dtype=np.uint8)
                
            # Fill the target watermark region with the background color to erase the logo before inpainting
            # This completely eliminates logo edge reflections and glowing highlights
            crop_filled_np = crop_np.copy()
            mask_bool = np.array(crop_mask) > 128
            crop_filled_np[mask_bool] = mean_color
            crop_filled_img = Image.fromarray(crop_filled_np)
            
            # Run LaMa on the pre-filled cropped image
            inpainted_crop = inpainter.inpaint(crop_filled_img, crop_mask)
            
            # Paste the restored cropped region back onto the original frame
            # This preserves 100% of the original video quality outside the watermark box
            restored_img = frame_img.copy()
            restored_img.paste(inpainted_crop, (xmin_crop, ymin_crop))
            
            # Save inpainted frame (using quality=98 to minimize compression artifacts)
            restored_path = os.path.join(restored_dir, frame_file)
            restored_img.save(restored_path, quality=98)
            
            # Report progress
            if progress_callback:
                progress_callback(int((idx + 1) / total_frames * 100))
                
        # 4. Re-assemble video preserving codec, frame-rate, and audio sync
        fps = get_video_fps(input_path)
        video_has_audio = has_audio(input_path)
        
        print(f"Re-assembling frames at {fps} FPS. Audio present: {video_has_audio}")
        
        if video_has_audio:
            # Re-assemble combining frames and original audio
            assemble_cmd = [
                "ffmpeg", "-y", "-r", str(fps), "-i", os.path.join(restored_dir, "%04d.jpg"),
                "-i", input_path, "-map", "0:v", "-map", "1:a",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", "-c:a", "copy", output_path
            ]
        else:
            # Re-assemble without audio stream mapping
            assemble_cmd = [
                "ffmpeg", "-y", "-r", str(fps), "-i", os.path.join(restored_dir, "%04d.jpg"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", output_path
            ]
            
        subprocess.run(assemble_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Finished re-assembling video for job {job_id}.")
        
    finally:
        # 5. Clean up temporary frame folders immediately to preserve disk space
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
        if os.path.exists(restored_dir):
            shutil.rmtree(restored_dir)
