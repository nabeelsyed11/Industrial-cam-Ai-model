#!/usr/bin/env bash
# ============================================================================
#  Raspberry Pi 5 (64-bit Pi OS) - One-Step Automatic Project Setup
#  Usage:
#    chmod +x setup_rpi5.sh
#    ./setup_rpi5.sh
# ============================================================================

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================================"
echo "  Industrial Camera AI - Raspberry Pi 5 Auto Setup"
echo "============================================================"
echo ""

# -- 1. Verify 64-bit OS (aarch64) -------------------------------------------
ARCH="$(uname -m)"
if [ "$ARCH" != "aarch64" ]; then
    echo "[WARNING] Detected architecture '$ARCH' (expected 'aarch64')."
    echo "          Hikrobot MVS ARM64 SDK and NCNN/ONNX require 64-bit Raspberry Pi OS."
    echo ""
fi

# -- 2. Install system packages (venv, OpenCV runtime, lgpio build deps) -----
echo "[1/6] Installing required Raspberry Pi OS packages..."
sudo apt-get update -qq
sudo apt-get install -y python3-venv python3-pip python3-dev \
    libgl1 libglib2.0-0 libusb-1.0-0 swig liblgpio-dev

# -- 3. Check or install Hikrobot MVS SDK (aarch64) --------------------------
echo ""
echo "[2/6] Checking Hikrobot MVS SDK..."
if [ ! -d "/opt/MVS" ]; then
    MVS_DEB=""
    for search_dir in "$SCRIPT_DIR" "$HOME/Downloads" "$HOME" "/tmp"; do
        found=$(find "$search_dir" -maxdepth 2 -type f \( -iname "MVS*aarch64*.deb" -o -iname "MVS*arm64*.deb" \) 2>/dev/null | head -n 1)
        if [ -n "$found" ]; then
            MVS_DEB="$found"
            break
        fi
    done

    if [ -n "$MVS_DEB" ]; then
        echo "[INFO] Found MVS installer: $MVS_DEB"
        echo "[INFO] Installing Hikrobot MVS..."
        sudo dpkg -i "$MVS_DEB" || true
        sudo apt-get install -f -y
    else
        echo "[WARNING] Hikrobot MVS is not installed (/opt/MVS not found)."
        echo "          No MVS*aarch64*.deb found in ~/Downloads or project folder."
        echo "          Download the Linux aarch64 .deb from:"
        echo "          https://www.hikrobotics.com/en/machinevision/service/download"
        echo "          Save it to ~/Downloads and re-run ./setup_rpi5.sh"
    fi
else
    echo "[OK] /opt/MVS found."
fi

# -- 4. Copy MvImport from /opt/MVS into project -----------------------------
echo ""
echo "[3/6] Setting up MvImport Python bindings..."
if [ -d "$SCRIPT_DIR/MvImport" ]; then
    echo "[OK] MvImport/ already exists."
elif [ -d "/opt/MVS" ]; then
    MV_SRC=$(find /opt/MVS -type d -name "MvImport" 2>/dev/null | head -n 1)
    if [ -n "$MV_SRC" ]; then
        cp -r "$MV_SRC" "$SCRIPT_DIR/MvImport"
        echo "[OK] Copied MvImport from $MV_SRC"
    else
        echo "[WARNING] Could not find MvImport inside /opt/MVS."
    fi
else
    echo "[SKIP] MvImport skipped until MVS SDK is installed."
fi

# -- 5. Create .venv & install Python dependencies ---------------------------
echo ""
echo "[4/6] Setting up Python virtual environment (.venv)..."
if [ ! -d "$SCRIPT_DIR/.venv" ]; then
    python3 -m venv "$SCRIPT_DIR/.venv"
fi
"$SCRIPT_DIR/.venv/bin/python" -m pip install --upgrade pip
"$SCRIPT_DIR/.venv/bin/pip" install -r "$SCRIPT_DIR/requirements-rpi5.txt"

# -- 6. Pre-export NCNN model for faster Pi 5 conveyor FPS -------------------
echo ""
echo "[5/6] Preparing NCNN model for Raspberry Pi 5..."
WEIGHTS_DIR="$SCRIPT_DIR/runs/detect/train/weights"
if [ -d "$WEIGHTS_DIR/best_ncnn_model" ]; then
    echo "[OK] NCNN model already exists."
elif [ -f "$WEIGHTS_DIR/best.pt" ]; then
    "$SCRIPT_DIR/.venv/bin/python" -c "from ultralytics import YOLO; YOLO('$WEIGHTS_DIR/best.pt').export(format='ncnn', imgsz=416)" || \
        echo "[WARN] NCNN export failed; will use ONNX/PT at runtime."
else
    echo "[WARN] $WEIGHTS_DIR/best.pt not found."
fi

# -- 7. Permissions, Desktop shortcut, & verification ------------------------
echo ""
echo "[6/6] Finalizing permissions & verifying installation..."
chmod +x "$SCRIPT_DIR/start_inspection.sh" "$SCRIPT_DIR/setup_rpi5.sh"

if [ -d "$HOME/Desktop" ]; then
    cat > "$HOME/Desktop/PCB_Inspection.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Industrial Cam AI Inspection
Exec=lxterminal -e "$SCRIPT_DIR/start_inspection.sh"
Path=$SCRIPT_DIR
Terminal=true
Categories=Utility;
EOF
    chmod +x "$HOME/Desktop/PCB_Inspection.desktop"
    echo "[OK] Created Desktop shortcut: ~/Desktop/PCB_Inspection.desktop"
fi

"$SCRIPT_DIR/.venv/bin/python" -c "
for pkg in ['cv2', 'numpy', 'ultralytics', 'onnxruntime', 'ncnn', 'gpiozero']:
    try:
        __import__(pkg)
        print(f'  [OK] {pkg}')
    except Exception as e:
        print(f'  [FAIL] {pkg}: {e}')
"

echo ""
echo "============================================================"
echo "  Setup Complete!"
echo "============================================================"
if [ ! -d "$SCRIPT_DIR/MvImport" ]; then
    echo "  NEXT: Install MVS aarch64 .deb into ~/Downloads and re-run ./setup_rpi5.sh"
else
    echo "  Run now with:  ./start_inspection.sh"
fi
echo "  GigE Tip: Set Pi eth0 static IP to 192.168.1.10/24 (camera: 192.168.1.100)"
echo "============================================================"
