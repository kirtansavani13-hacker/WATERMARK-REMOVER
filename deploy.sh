#!/bin/bash
# Exit immediately if a command exits with a non-zero status
set -e

echo "=========================================================="
echo "          Watermark Remover App Deploy Script             "
echo "=========================================================="

# Choose Provider
PROVIDER=${1:-"railway"}

if [ "$PROVIDER" = "railway" ]; then
    echo "Deploying to Railway..."
    # Check if railway CLI is installed
    if ! command -v railway &> /dev/null; then
        echo "Error: Railway CLI is not installed. Install it with: npm install -g @railway/cli"
        exit 1
    fi
    railway login
    railway link
    railway up
    echo "Deployment triggered successfully on Railway!"

elif [ "$PROVIDER" = "fly" ]; then
    echo "Deploying to Fly.io..."
    # Check if flyctl is installed
    if ! command -v flyctl &> /dev/null; then
        echo "Error: Flyctl is not installed. Install it from https://fly.io/docs/hands-on/install-flyctl/"
        exit 1
    fi
    echo "Please ensure you have run 'fly launch' in both backend/ and frontend/ folders to set up fly.toml files."
    
    echo "Building & Pushing Backend..."
    cd backend
    flyctl deploy
    
    echo "Building & Pushing Frontend..."
    cd ../frontend
    flyctl deploy
    
    echo "Deployment triggered successfully on Fly.io!"

elif [ "$PROVIDER" = "render" ]; then
    echo "Deploying to Render..."
    echo "Render deploys automatically using the render.yaml blueprint file."
    echo "To deploy:"
    echo "1. Push this workspace to your GitHub repository."
    echo "2. Go to the Render Dashboard (https://dashboard.render.com)."
    echo "3. Click 'New' -> 'Blueprint'."
    echo "4. Connect your GitHub repository containing this render.yaml file."
    echo "5. Render will automatically parse render.yaml, build the Dockerfiles, and provision both services."

else
    echo "Unknown provider: $PROVIDER"
    echo "Usage: ./deploy.sh [railway|fly|render]"
    exit 1
fi
