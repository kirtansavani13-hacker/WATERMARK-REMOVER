# Gemini Watermark Remover Web Application

A production-ready full-stack web application that allows users to upload a video, automatically detects and removes the **Gemini** watermark in the lower-right corner using the **LaMa (Large Mask Inpainting)** image-inpainting model, and returns the cleaned video for download without altering the original resolution, frame rate, audio sync, or duration.

---

## Folder Structure

```text
watermark/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                # FastAPI entry point & config
│  │  ├─ routers/
│  │  │  └─ video.py            # Upload, status, & download API routes
│  │  ├─ services/
│  │  │  └─ watermark.py        # Core image-inpainting watermark removal pipeline
│  │  ├─ utils/
│  │  │  └─ ffmpeg_helper.py    # FFmpeg metadata extraction utilities
│  │  └─ models/                # Directory storing the LaMa model weights
│  ├─ Dockerfile                # Multi-stage Docker container for FastAPI backend
│  ├─ requirements.txt          # Python package requirements
│  └─ .dockerignore
├─ frontend/
│  ├─ public/                   # Static assets
│  ├─ src/
│  │  ├─ App.jsx                # Core frontend container & polling logic
│  │  ├─ components/
│  │  │  ├─ UploadBox.jsx       # Beautiful Drag & Drop area
│  │  │  └─ ProgressBar.jsx     # Glowing status/upload progress bar
│  │  └─ index.jsx              # Vite entry point mounting App.jsx
│  ├─ index.html                # Vite HTML entry point
│  ├─ package.json              # Frontend package dependencies
│  ├─ vite.config.js            # Vite configuration
│  └─ Dockerfile                # Frontend container for Vite dev server
├─ docker-compose.yml           # Local multi-container Docker development orchestrator
├─ render.yaml                  # Blueprint for Render.com deployment
├─ deploy.sh                    # Deployment helper script (Fly.io / Railway / Render)
├─ .gitignore
└─ README.md
```

---

## Environment Variables

### Backend Configuration
* `MAX_UPLOAD_SIZE`: Maximum video size allowed in bytes (default: `524288000` bytes i.e. 500 MB).
* `ALLOWED_ORIGINS`: CORS allowed origin domains (default: `http://localhost:3000` in development).

### Frontend Configuration
* `VITE_API_URL`: Backend API endpoint URL (default: `http://localhost:8000`).

---

## How to Obtain the LaMa Model Checkpoint

The backend uses the TorchScript serialized checkpoint of the **LaMa** model (`big-lama.pt`).
You can obtain it in one of two ways:

### Option 1: Automatic Download (Recommended)
When building the backend Docker image or running the application for the first time, the model is **automatically downloaded** from GitHub Releases to `backend/app/models/big-lama.pt`.

### Option 2: Manual Download
If you want to pre-download the model locally before running or building, run:
```bash
curl -L -o backend/app/models/big-lama.pt https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt
```

---

## Local Development (Docker Compose)

Prerequisites: Install [Docker](https://www.docker.com/) and [Docker-Compose](https://docs.docker.com/compose/).

1. Navigate to the project root:
   ```bash
   cd watermark
   ```
2. Build and start both containers:
   ```bash
   docker compose up --build
   ```
3. Once running, open your web browser to:
   - **Frontend UI**: [http://localhost:3000](http://localhost:3000)
   - **Backend Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Cloud Deployment

### 1. Render.com
Render parses the `render.yaml` Blueprint file automatically:
1. Push this codebase to a private/public GitHub repository.
2. Log into [Render Dashboard](https://dashboard.render.com).
3. Click **New** -> **Blueprint**.
4. Connect the GitHub repository.
5. Click **Apply**. Render will build and deploy both services automatically.

### 2. Fly.io
Fly.io requires deploying the frontend and backend separately:
1. Install `flyctl` and log in: `flyctl auth login`
2. Navigate to `backend/`, initialize the app configuration, and deploy:
   ```bash
   cd backend
   flyctl launch # follow prompts
   flyctl deploy
   ```
3. Navigate to `frontend/`, configure and deploy:
   ```bash
   cd ../frontend
   flyctl launch # follow prompts
   flyctl deploy
   ```

### 3. Railway
Railway supports deploying multi-container services directly via `docker-compose.yml`:
1. Install Railway CLI: `npm install -g @railway/cli`
2. Run `railway login` followed by `railway link` inside the project root.
3. Deploy both services using: `railway up`

### 4. Generic VPS Deployment (Docker-Compose)
On any server running Docker:
1. Clone your project code.
2. Put the `big-lama.pt` file inside `backend/app/models/` (or let it download automatically on startup).
3. Run:
   ```bash
   docker compose -f docker-compose.yml up -d --build
   ```
