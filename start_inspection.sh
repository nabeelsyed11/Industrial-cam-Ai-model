#!/usr/bin/env bash
# ============================================================================
#  Industrial Camera Inspection - Safe Raspberry Pi 5 (Linux ARM64) Launcher
#  Optimized for moving conveyors: auto-exports NCNN, uses 416px & fast exp.
#  Usage:
#    ./start_inspection.sh
#    ./start_inspection.sh test_image.jpg
# ============================================================================

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# -- Conveyor & Model Settings (tune for your conveyor speed) ----------------
CONF="0.20"
IMGSZ="640"
# GPIO 27 (Physical Pin 13) pulses 100ms when Bolt (GOOD) is detected
# GPIO 17 (Physical Pin 11) pulses 100ms when Nut  (NOT GOOD) is detected
# Add --gpio-active-low if your relay board triggers on LOW
# Add --exposure 400 (with bright LED lighting) to freeze fast conveyor blur
# Add --roi X Y W H (e.g. --roi 768 512 1536 1024) to boost camera FPS 3x
EXTRA_ARGS="--no-track --mode defect --classes Bolt Nut --ok-classes Bolt --ng-classes Nut --gpio-ok-pin 27 --gpio-ng-pin 17"

echo "============================================================"
echo "  Industrial Camera Inspection - Raspberry Pi 5 Pre-flight"
echo "============================================================"
echo ""

# -- 1. Configure Hikrobot MVS runtime environment (aarch64) ---------------
if [ -d "/opt/MVS/lib/aarch64" ]; then
    export MVCAM_COMMON_RUNENV="/opt/MVS/lib"
    export LD_LIBRARY_PATH="/opt/MVS/lib/aarch64:${LD_LIBRARY_PATH:-}"
    echo "[OK] MVS SDK     : /opt/MVS/lib/aarch64"
else
    echo "[WARNING] /opt/MVS/lib/aarch64 not found."
    echo "          Install the Hikrobot MVS Linux ARM64 (aarch64) .deb package"
    echo "          before connecting the GigE camera."
fi

# -- 2. Locate Python (prefer local venv if present) -------------------------
PYTHON_EXE=""
if [ -x ".venv/bin/python" ]; then
    PYTHON_EXE=".venv/bin/python"
elif [ -x "venv/bin/python" ]; then
    PYTHON_EXE="venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_EXE="python3"
fi

if [ -z "$PYTHON_EXE" ]; then
    echo "[ERROR] python3 not found. Create a venv: python3 -m venv .venv"
    exit 1
fi
echo "[OK] Python      : $PYTHON_EXE"

# -- 3. Verify main script, MvImport, and trained model weights --------------
if [ ! -f "inspect_live.py" ]; then
    echo "[ERROR] inspect_live.py not found in $SCRIPT_DIR"
    exit 1
fi

if [ ! -d "MvImport" ]; then
    echo "[ERROR] MvImport/ folder not found!"
    echo "        Copy it from MVS: cp -r /opt/MVS/Samples/aarch64/Python/MvImport ./MvImport"
    exit 1
fi

WEIGHTS_DIR="runs/detect/train/weights"
NCNN_DIR="$WEIGHTS_DIR/best_ncnn_model"
PT_FILE="$WEIGHTS_DIR/best.pt"
ONNX_FILE="$WEIGHTS_DIR/best.onnx"

if [ ! -d "$NCNN_DIR" ] && [ ! -f "$ONNX_FILE" ] && [ ! -f "$PT_FILE" ]; then
    echo "[ERROR] No trained model weights found in $WEIGHTS_DIR"
    exit 1
fi

# -- 4. Verify required Python packages --------------------------------------
if ! "$PYTHON_EXE" -c "import cv2, ultralytics, numpy, onnxruntime" >/dev/null 2>&1; then
    echo "[ERROR] Missing Python packages. Install with:"
    echo "        $PYTHON_EXE -m pip install -r requirements-rpi5.txt"
    exit 1
fi
echo "[OK] Packages    : cv2, ultralytics, numpy, onnxruntime ready"

# -- 5. Auto-export NCNN on first run for 2-3x faster Pi 5 FPS ---------------
if [ ! -d "$NCNN_DIR" ] && [ -f "$PT_FILE" ]; then
    echo "[INFO] Exporting $PT_FILE to NCNN (imgsz=$IMGSZ) for faster Pi 5 FPS..."
    if "$PYTHON_EXE" -c "from ultralytics import YOLO; YOLO('$PT_FILE').export(format='ncnn', imgsz=$IMGSZ)"; then
        echo "[OK] NCNN model  : $NCNN_DIR"
    else
        echo "[WARN] NCNN export failed; falling back to ONNX/PT."
    fi
elif [ -d "$NCNN_DIR" ]; then
    echo "[OK] NCNN model  : $NCNN_DIR"
fi

# -- 6. Check for conflicting processes --------------------------------------
if pgrep -f "inspect_live.py" >/dev/null 2>&1; then
    echo "[WARNING] Another inspect_live.py process is already running."
    read -r -p "Continue anyway? [y/N]: " ans
    [[ "$ans" =~ ^[Yy]$ ]] || exit 0
fi

if pgrep -x "MVS" >/dev/null 2>&1; then
    echo "[WARNING] Hikrobot MVS desktop app is running and may lock the camera."
    read -r -p "Close MVS and press Enter to continue (or Ctrl+C to cancel)..."
fi

# -- 7. Launch Inspection ----------------------------------------------------
echo ""
echo "============================================================"
echo "  Starting Live Inspection on Raspberry Pi 5..."
echo "  Controls: [q] Quit  [s] Save  [c] Reset counter  [r] NG-save"
echo "============================================================"
echo ""

if [ $# -ge 1 ]; then
    echo "[INFO] Testing static file: $1"
    "$PYTHON_EXE" inspect_live.py --source "$1" --conf "$CONF" --imgsz "$IMGSZ" $EXTRA_ARGS
else
    "$PYTHON_EXE" inspect_live.py --conf "$CONF" --imgsz "$IMGSZ" $EXTRA_ARGS
fi
