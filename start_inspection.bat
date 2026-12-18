@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================================
::  PCB Defect Inspection - Safe Windows Launcher
::  Double-click to start live inspection (inspect_live.py).
::  Tip: You can also drag-and-drop an image or video file onto this script
::       to test the model without a camera connected.
:: ============================================================================

title PCB Defect Inspection - Launcher

:: Always run from the folder containing this script
cd /d "%~dp0"

:: -- Optional Settings (edit as needed) --------------------------------------
set "CONF=0.20"
set "IMGSZ=640"
:: Use --mode defect with --classes/--ok-classes/--ng-classes, or --mode detect for general objects
:: Add extra flags below if needed, e.g.: --exposure 300 --plc-ip 192.168.1.50 --plc-coil 0
set "EXTRA_ARGS=--mode defect --classes Bolt Nut --ok-classes Bolt --ng-classes Nut"

echo ============================================================
echo   PCB Defect Inspection - Pre-flight Checks
echo ============================================================
echo.

:: -- 1. Locate Python (prefer local venv if present) -------------------------
set "PYTHON_EXE="
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
) else (
    where python >nul 2>&1
    if !errorlevel! equ 0 (
        set "PYTHON_EXE=python"
    ) else (
        where py >nul 2>&1
        if !errorlevel! equ 0 (
            set "PYTHON_EXE=py -3"
        )
    )
)

if not defined PYTHON_EXE (
    echo [ERROR] Python was not found on this system.
    echo         Install Python 3.11+ or create a .venv in this folder.
    goto :error_exit
)
echo [OK] Python      : %PYTHON_EXE%

:: -- 2. Verify main script and trained model weights -------------------------
if not exist "inspect_live.py" (
    echo [ERROR] inspect_live.py not found in:
    echo         %cd%
    goto :error_exit
)

set "MODEL_FOUND=0"
if exist "runs\detect\train\weights\best.onnx" set "MODEL_FOUND=1"
if exist "runs\detect\train\weights\best.pt"   set "MODEL_FOUND=1"
if exist "best.onnx"                           set "MODEL_FOUND=1"
if exist "best.pt"                             set "MODEL_FOUND=1"

if "%MODEL_FOUND%"=="0" (
    echo [ERROR] No trained model weights found!
    echo         Expected runs\detect\train\weights\best.onnx or best.pt
    goto :error_exit
)
echo [OK] Model       : Weights found

:: -- 3. Verify required Python dependencies ----------------------------------
%PYTHON_EXE% -c "import cv2, ultralytics, numpy" >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Missing required Python packages: cv2, ultralytics, numpy.
    echo         Run: %PYTHON_EXE% -m pip install -r requirements.txt
    goto :error_exit
)
echo [OK] Packages    : cv2, ultralytics, numpy ready

:: -- 4. Check if another inspect_live.py instance is already running ---------
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*inspect_live.py*' }) { exit 0 } else { exit 1 }" >nul 2>&1
if %errorlevel% equ 0 (
    echo.
    echo [WARNING] Another instance of inspect_live.py appears to be running.
    echo           Running two instances can lock the camera or corrupt logs.
    choice /c YN /m "Do you want to continue anyway"
    if errorlevel 2 goto :clean_exit
)

:: -- 5. Check if Hikrobot MVS desktop app is running (locks the camera) ------
:check_mvs
if "%~1"=="" (
    tasklist /fi "imagename eq MVS.exe" 2>nul | find /i "MVS.exe" >nul
    if !errorlevel! equ 0 (
        echo.
        echo [WARNING] Hikrobot MVS desktop app - MVS.exe - is currently running!
        echo           The camera can only connect to ONE application at a time.
        echo           Please close MVS, including the system tray icon, before continuing.
        echo.
        choice /c RCI /m "[R]etry check, [C]ancel, or [I]gnore and launch anyway"
        if errorlevel 3 goto :launch
        if errorlevel 2 goto :clean_exit
        goto :check_mvs
    )
)

:: -- 6. Launch Inspection ----------------------------------------------------
:launch
echo.
echo ============================================================
echo   Starting Live PCB Defect Inspection...
echo   Controls: [q] Quit  [s] Save frame  [r] Toggle NG auto-save
echo ============================================================
echo.

if not "%~1"=="" (
    echo [INFO] Testing static file: "%~1"
    %PYTHON_EXE% inspect_live.py --source "%~1" --conf %CONF% --imgsz %IMGSZ% %EXTRA_ARGS%
) else (
    %PYTHON_EXE% inspect_live.py --conf %CONF% --imgsz %IMGSZ% %EXTRA_ARGS%
)

set "EXIT_CODE=%errorlevel%"
echo.
if %EXIT_CODE% neq 0 (
    echo [ERROR] Program exited with error code %EXIT_CODE%.
    goto :error_exit
)

:clean_exit
echo.
echo [INFO] Inspection finished safely.
pause
exit /b 0

:error_exit
echo.
echo Press any key to close this window...
pause >nul
exit /b 1
