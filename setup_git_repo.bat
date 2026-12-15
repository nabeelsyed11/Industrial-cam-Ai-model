@echo off
REM Git repository setup script for Industrial-cam-Ai-model
REM Usage: setup_git_repo.bat

setlocal enabledelayedexpansion

echo =================================================
echo Industrial Camera AI Model - Git Repository Setup
echo =================================================
echo.

REM Step 1: Check if running in right directory
if not exist "README.md" (
    echo Error: Please run this script from the project root directory
    exit /b 1
)

REM Step 2: Configure git
echo Step 1: Configuring git...
git config user.name "Nabeel Syed"
git config user.email "nabeelsyed11@users.noreply.github.com"
echo OK Git user configured
echo.

REM Step 3: Initialize repository
echo Step 2: Initializing git repository...
git init
echo OK Repository initialized
echo.

REM Step 4: Add files (ignore problematic files/directories)
echo Step 3: Adding files to repository...
git add .
echo OK Files staged
echo.

REM Step 5: Create initial commit
echo Step 4: Creating initial commit...
git commit -m "Initial commit: Industrial Camera AI Defect Inspection System

Real-time defect inspection using YOLOv8 platform
Hikrobot MV-CS060-10GM industrial camera support
Data collection and model training pipeline
Digital twin implementation guide
Inspection logging with CSV export"

echo OK Initial commit created
echo.

REM Step 6: Add remote
echo Step 5: Configuring remote repository...
git remote add origin https://github.com/nabeelsyed11/Industrial-cam-Ai-model.git
echo OK Remote added
echo.

REM Step 7: Create .gitignore if needed
if not exist ".gitignore" (
    echo Step 6: Creating .gitignore...

    (
        echo # Python
        echo __pycache__/
        echo *.py[cod]
        echo $py.class
        echo *.so
        echo .Python
        echo env/
        echo venv/
        echo ENV/
        echo build/
        echo develop-eggs/
        echo dist/
        echo downloads/
        echo eggs/
        echo .eggs/
        echo lib/
        echo lib64/
        echo parts/
        echo sdist/
        echo var/
        echo wheels/
        echo *.egg-info/
        echo .installed.cfg
        echo *.egg
        echo.
        echo # Model and training outputs
        echo runs/
        echo dataset/
        echo ng_captures/
        echo *.pt
        echo *.pth
        echo *.onnx
        echo.
        echo # IDE
        echo .vscode/
        echo .idea/
        echo *.swp
        echo *.swo
        echo *~
        echo.
        echo # OS
        echo .DS_Store
        echo Thumbs.db
        echo.
        echo # Logs
        echo *.log
        echo.
        echo # MVS SDK
        echo MvImport/
        echo.
        echo # Inspection logs (keep as example, uncomment if needed)
        REM inspection_log.csv
        echo.
        echo # Digital twin PDF
        REM DIGITAL_TWIN_IMPLEMENTATION_GUIDE.pdf
        echo.
        echo # Images captured during inspection
        REM *.jpg
        REM *.jpeg
        REM *.png
        echo !requirements.txt
    ) > .gitignore

    git add .gitignore
    git commit -m "Add .gitignore to exclude models, datasets, and built files" --amend
    echo OK .gitignore created and committed
)

echo.
echo =================================================
echo Setup Complete!
echo =================================================
echo.
echo Next steps:
echo 1. Push to main branch: git push -u origin main
echo 2. Push to master branch: git push -u origin master
echo.
echo To verify remote connection:
echo git remote -v
echo.

pause
