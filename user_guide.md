# Step-by-Step Guide — AI Defect Inspection

## Before You Start

> [!IMPORTANT]
> **Close the MVS desktop application** completely (check system tray too). The camera can only connect to one program at a time.

Make sure the camera is powered on and the Ethernet cable is connected.

---

## Step 1: Create Dataset Folders

```bash
cd "C:\Users\shana\Downloads\Ai Camera"
python setup_dataset.py
```

Creates the folder structure for training images. **Run once only.**

---

## Step 2: Collect Training Data (Camera)

```bash
python camera_stream.py
```

This opens a **live camera preview window** on your screen.

| Key | Action |
|-----|--------|
| `t` | Toggle label between **OK** and **NG** |
| `s` | Save current frame to `dataset/train/{label}/` |
| `q` | Quit |

**What to do:**
1. Place a **good part** in front of the camera
2. Make sure label shows **OK** (press `t` to toggle)
3. Press `s` to save — repeat 30-50 times with slight variations
4. Place a **defective part** in front of the camera
5. Press `t` to switch to **NG**
6. Press `s` to save — repeat 30-50 times
7. Press `q` to quit

> [!TIP]
> Already done! You downloaded the **NEU Steel Defect dataset** (1,800 images, 6 classes) which is already in your `dataset/` folder. You can skip this step and go straight to Step 3.

---

## Step 3: Train the AI Model

```bash
python train_model.py
```

**What it does:**
- Loads a pretrained YOLOv8-nano backbone
- Trains on your `dataset/` images for 25 epochs
- Saves the best model to `runs/classify/train/weights/best.pt`

**Takes:** ~5-15 minutes depending on your GPU/CPU.

**Wait until you see:**
```
  Training Complete!
  Best weights: ...\runs\classify\train\weights\best.pt
```

---

## Step 4: Run Live Defect Inspection

```bash
python inspect_live.py
```

**What it does:**
- Opens the camera
- Runs AI inference on every frame
- Shows a **green OK** or **red NG** banner with confidence %
- Logs every result to `inspection_log.csv`
- Auto-saves NG frames to `ng_captures/`

| Key | Action |
|-----|--------|
| `s` | Save current frame with overlay |
| `r` | Toggle auto-save of NG frames ON/OFF |
| `q` | Quit |

---

## File Reference

| # | Script | Purpose | When to Run |
|---|--------|---------|-------------|
| 1 | [setup_dataset.py](file:///c:/Users/shana/Downloads/Ai%20Camera/setup_dataset.py) | Create folder structure | Once, at setup |
| 2 | [camera_stream.py](file:///c:/Users/shana/Downloads/Ai%20Camera/camera_stream.py) | Live preview + save training images | When collecting your own data |
| 3 | [download_neu_dataset.py](file:///c:/Users/shana/Downloads/Ai%20Camera/download_neu_dataset.py) | Download NEU defect dataset | Alternative to Step 2 |
| 4 | [train_model.py](file:///c:/Users/shana/Downloads/Ai%20Camera/train_model.py) | Train YOLOv8 classifier | After collecting data |
| 5 | [inspect_live.py](file:///c:/Users/shana/Downloads/Ai%20Camera/inspect_live.py) | Real-time inspection | After training |

---

## Active Model & Weights Reference (`runs/classify/train/weights/`)

The system currently has a fully trained, active AI model stored directly in the repository.

### 1. Model Files Summary

| File | Size | Description | Status |
| :--- | :---: | :--- | :---: |
| [`runs/classify/train/weights/best.pt`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/weights/best.pt) | **2.9 MB** | **Active Production Weights** — checkpoint that achieved highest validation accuracy | **ACTIVE** |
| [`runs/classify/train/weights/last.pt`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/weights/last.pt) | 2.9 MB | Checkpoint saved at the final training epoch | Backup |
| `yolov8n-cls.pt` | 5.5 MB | Base Ultralytics pretrained backbone (used as starting point before training) | Source |

---

### 2. Active Model Specifications

| Parameter | Value |
| :--- | :--- |
| **Architecture** | Ultralytics YOLOv8 Nano Classifier (`yolov8n-cls`) |
| **Input Resolution** | 640 × 640 pixels (automatically resized and normalized) |
| **Model Size** | 2.9 MB (extremely lightweight, optimized for edge/CPU/GPU real-time inference) |
| **Trained Dataset** | NEU Surface Defect Database (1,800 images: 1,440 train, 360 validation) |
| **Epochs Trained** | 16 epochs (converged with patience / early stopping) |
| **Batch Size** | 16 |
| **Optimizer** | Auto (AdamW / SGD with weight decay) |

---

### 3. Active Classification Classes (6 Categories)

The model currently recognizes 6 distinct surface defect categories:

| Class Name | Description | Typical Real-World Cause |
| :--- | :--- | :--- |
| **Crazing** | Network of fine surface cracks or hair-line fractures | Thermal stress, cooling rate imbalance |
| **Inclusion** | Non-metallic foreign material or slag embedded in surface | Impurities during casting/rolling |
| **Patches** | Localized surface irregularities or localized plate defects | Uneven surface contact or roller damage |
| **PittedSurface** | Small pits, pinholes, or cavities across the surface | Acid pickling residue, corrosion pitting |
| **RolledInScale** | Mill scale or oxide flakes rolled into the metal surface | Incomplete descaling before rolling |
| **Scratches** | Linear abrasions or gouges in the rolling direction | Mechanical friction, guide-rail contact |

> [!NOTE]
> When using binary OK/NG detection on your custom product, `train_model.py` will train on `dataset/train/OK` and `dataset/train/NG` folders, producing a binary model with classes `OK` and `NG`.

---

### 4. Active Model Performance Metrics

Validated on 360 unseen test images from the validation set:

| Metric | Score | Note |
| :--- | :---: | :--- |
| **Top-1 Accuracy** | **99.72%** | Only 1 misclassification across all 360 validation samples |
| **Top-5 Accuracy** | **100.0%** | The true defect category is always in the top candidates |
| **Final Validation Loss** | **0.0071** | Near-zero cross-entropy loss, indicating high confidence |
| **Inference Latency** | **~8–15 ms** | Capable of 60+ FPS on GPU, ~20–30 FPS on modern CPU |

---

### 5. Training Artifacts & Evaluation Files

All evaluation artifacts are preserved in [`runs/classify/train/`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train):

> [!TIP]
> See [**`TRAINING_REPORT.md`**](file:///c:/Users/shana/Downloads/Ai%20Camera/TRAINING_REPORT.md) for an embedded visual report showing all 15 images with descriptions and defect analysis!

- [`confusion_matrix.png`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/confusion_matrix.png) — Visual matrix of predicted vs. true labels
- [`confusion_matrix_normalized.png`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/confusion_matrix_normalized.png) — Normalized confusion percentage matrix
- [`results.png`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/results.png) — Loss curves and accuracy progression across epochs
- [`results.csv`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/results.csv) — Raw numerical logs per epoch
- [`args.yaml`](file:///c:/Users/shana/Downloads/Ai%20Camera/runs/classify/train/args.yaml) — Complete hyperparameter settings used for training

---

### 6. How the Weights are Loaded & Used in Code

In [inspect_live.py](file:///c:/Users/shana/Downloads/Ai%20Camera/inspect_live.py):

```python
from ultralytics import YOLO

# 1. Load active model weights
model_path = "runs/classify/train/weights/best.pt"
model = YOLO(model_path)

# 2. Run inference on BGR camera frame
results = model(bgr_frame, verbose=False)

# 3. Extract prediction & confidence
predicted_class = results[0].names[results[0].probs.top1]
confidence = float(results[0].probs.top1conf)
```

---

### 7. How to Update or Retrain Weights

Whenever you collect new images of your actual parts:
1. Place new images in `dataset/train/{class_name}` and `dataset/val/{class_name}`.
2. Run `python train_model.py`.
3. The script automatically updates `runs/classify/train/weights/best.pt` with your new model.
4. Restart `python inspect_live.py` — it will immediately start using your newly trained weights.

---

## Output Files

| File | What it contains |
| :--- | :--- |
| `runs/classify/train/weights/best.pt` | Trained AI model (active production weights) |
| `runs/classify/train/weights/last.pt` | Model checkpoint from the final training epoch |
| `inspection_log.csv` | Timestamped log of every inspection result |
| `ng_captures/` | Auto-saved images of detected defects |

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "No cameras found" | Close MVS desktop app, unplug & replug Ethernet cable, wait 5 seconds |
| Grey/blank camera image | Remove lens cap, check camera is aimed at the part |
| Training accuracy is low | Collect more images (50+ per class), ensure good lighting |
| `inspect_live.py` says model not found | Run `train_model.py` first to generate `best.pt` |

---

## Quick Start (Shortest Path)

If you already have the NEU dataset downloaded and model trained:

```bash
python inspect_live.py
```

That's it — point the camera at a surface and watch the AI classify defects in real-time.
