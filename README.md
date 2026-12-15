# Industrial Camera AI Defect Inspection

Real-time defect inspection system using **Hikrobot MV-CS060-10GM** industrial GigE camera with **YOLOv8** classification and the **Hikrobot MVS Python SDK**.

![Python](https://img.shields.io/badge/Python-3.11-blue)
![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics-purple)
![OpenCV](https://img.shields.io/badge/OpenCV-5.0-green)
![Camera](https://img.shields.io/badge/Camera-MV--CS060--10GM-orange)

## Features

- **Live Camera Streaming** — Direct frame acquisition from Hikrobot industrial cameras via MVS SDK
- **Data Collection** — Save labeled OK/NG frames with one keypress
- **Model Training** — One-command YOLOv8 nano classifier training
- **Real-Time Inspection** — Live pass/fail overlay with confidence scores
- **Inspection Logging** — CSV log with timestamps for traceability
- **Auto NG Capture** — Defective frames auto-saved for review

## Hardware

- **Camera:** Hikrobot MV-CS060-10GM (6MP, Mono8, GigE Vision)
- **Connection:** GigE Ethernet (direct or via switch)
- **PC:** Windows 10/11 with [MVS Software](https://www.hikrobotics.com/en/machinevision/service/download) installed

## Installation

### 1. Install MVS Software
Download and install from [Hikrobot MVS Downloads](https://www.hikrobotics.com/en/machinevision/service/download).

### 2. Copy the MVS Python SDK
```bash
# Copy MvImport from your MVS installation into this project folder:
xcopy "C:\Program Files (x86)\MVS\Development\Samples\Python\MvImport" ".\MvImport\" /E /I
```

### 3. Install Python Dependencies
```bash
pip install ultralytics opencv-python numpy
```

### 4. Create Dataset Folders
```bash
python setup_dataset.py
```

## Usage

### Step 1: Collect Training Data
```bash
python camera_stream.py
```
| Key | Action |
|-----|--------|
| `t` | Toggle label (OK / NG) |
| `s` | Save frame to dataset |
| `q` | Quit |

> **Tip:** Alternatively, download the NEU Steel Surface Defect dataset:
> ```bash
> python download_neu_dataset.py
> ```

### Step 2: Train the Model
```bash
python train_model.py
```
Trains for 25 epochs. Best weights saved to `runs/classify/train/weights/best.pt`.

### Step 3: Run Live Inspection
```bash
python inspect_live.py
```
| Key | Action |
|-----|--------|
| `s` | Save current frame |
| `r` | Toggle NG auto-save |
| `q` | Quit |

## Project Structure

```
Industrial-cam-Ai-model/
├── camera_stream.py          # Live camera preview + data collection
├── train_model.py            # YOLOv8 classifier training
├── inspect_live.py           # Real-time defect inspection
├── setup_dataset.py          # Create dataset folder structure
├── download_neu_dataset.py   # Download NEU Steel Defect dataset
├── DIGITAL_TWIN_IMPLEMENTATION_GUIDE.pdf   # Digital Twin engineering guide (PDF & DOCX)
├── TRAINING_REPORT.md        # Comprehensive visual report of all 15 training/validation images
├── user_guide.md             # Step-by-step usage guide
├── MvImport/                 # Hikrobot MVS SDK Python wrappers
├── dataset/                  # Training images (train/val splits)
├── runs/                     # Trained model weights & evaluation metrics
├── ng_captures/              # Auto-saved defective frame captures
└── inspection_log.csv        # Inspection results log
```

## Dataset

The system supports any folder-based classification dataset:

```
dataset/
├── train/
│   ├── ClassA/    (e.g., OK, Crazing, Scratches...)
│   └── ClassB/
└── val/
    ├── ClassA/
    └── ClassB/
```

Tested with:
- **NEU Steel Surface Defect Database** — 1,800 images, 6 defect classes
- **Custom OK/NG** binary classification from camera captures

## Important Notes

> **⚠️ Close MVS desktop application** before running any Python script. The camera can only bind to one application at a time.

## License

MIT License

## Acknowledgments

- [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics)
- [Hikrobot MVS SDK](https://www.hikrobotics.com/)
- [NEU Surface Defect Database](http://faculty.neu.edu.cn/songkechen/)
