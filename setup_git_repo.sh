#!/bin/bash
# Git repository setup script for Industrial-cam-Ai-model
# Usage: bash setup_git_repo.sh

set -e  # Exit on error

echo "================================================="
echo "Industrial Camera AI Model - Git Repository Setup"
echo "================================================="
echo ""

# Step 1: Check if running in right directory
if [ ! -f "README.md" ]; then
    echo "Error: Please run this script from the project root directory"
    exit 1
fi

# Step 2: Configure git
echo "Step 1: Configuring git..."
git config user.name "Nabeel Syed"
git config user.email "nabeelsyed11@users.noreply.github.com"
echo "✓ Git user configured"
echo ""

# Step 3: Initialize repository
echo "Step 2: Initializing git repository..."
git init
echo "✓ Repository initialized"
echo ""

# Step 4: Add files (ignore problematic files/directories)
echo "Step 3: Adding files to repository..."
git add .
echo "✓ Files staged"
echo ""

# Step 5: Create initial commit
echo "Step 4: Creating initial commit..."
git commit -m "Initial commit: Industrial Camera AI Defect Inspection System

- Real-time defect inspection using YOLOv8
- Hikrobot MV-CS060-10GM industrial camera support
- Data collection and model training pipeline
- Digital twin implementation guide
- LIVE inspection with pass/fail overlay"
echo "✓ Initial commit created"
echo ""

# Step 6: Add remote
echo "Step 5: Configuring remote repository..."
git remote add origin https://github.com/nabeelsyed11/Industrial-cam-Ai-model.git
echo "✓ Remote added"
echo ""

# Step 7: Create .gitignore if needed
if [ ! -f ".gitignore" ]; then
    echo "Step 6: Creating .gitignore..."
    cat > .gitignore << 'EOF'
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
env/
venv/
ENV/
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Model and training outputs
runs/
dataset/
ng_captures/
*.pt
*.pth
*.onnx

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# OS
.DS_Store
Thumbs.db

# Logs
*.log

# MVS SDK
MvImport/

# Inspection logs
inspection_log.csv

# Digital twin PDF
DIGITAL_TWIN_IMPLEMENTATION_GUIDE.pdf

# Images captured during inspection
*.jpg
*.jpeg
*.png
!requirements.txt
EOF
    git add .gitignore
    git commit -m "Add .gitignore to exclude models, datasets, and built files" --amend
    echo "✓ .gitignore created and committed"
fi

echo ""
echo "================================================="
echo "Setup Complete!"
echo "================================================="
echo ""
echo "Next steps:"
echo "1. Push to GitHub: git push -u origin main"
echo "2. Or push to main branch: git push -u origin master"
echo ""
echo "To verify remote connection:"
echo "git remote -v"
echo ""
