FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Install PyTorch CPU wheel first
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Copy and install other python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create models directory and download big-lama.pt checkpoint
RUN mkdir -p app/models && \
    curl -L -o app/models/big-lama.pt https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt

# Copy application source code
COPY . .

# Expose port
EXPOSE 8000

# Start Uvicorn server with dynamic workers based on CPU core count
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers $(python -c 'import os; print(os.cpu_count() or 1)')"]
