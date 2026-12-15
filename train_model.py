"""
train_model.py
==============
Train a YOLOv8-nano classification model on your defect dataset.

Usage:
    python train_model.py

Prerequisites:
    - Images organized in  dataset/train/<class_name>/
    - Validation images in  dataset/val/<class_name>/
    - Installed ultralytics:  pip install ultralytics

Supports:
    - Binary:      dataset/train/OK/ + dataset/train/NG/
    - Multi-class: dataset/train/Crazing/ + dataset/train/Scratches/ + ...

Output:
    - Best weights saved to  runs/classify/train/weights/best.pt
"""

import os
import sys

def count_images(folder):
    """Count image files in a directory."""
    if not os.path.isdir(folder):
        return 0
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"}
    return sum(1 for f in os.listdir(folder) if os.path.splitext(f)[1].lower() in exts)


def main():
    project_dir = os.path.dirname(os.path.abspath(__file__))
    dataset_dir = os.path.join(project_dir, "dataset")
    train_dir = os.path.join(dataset_dir, "train")
    val_dir = os.path.join(dataset_dir, "val")

    # ── Validate dataset ──
    print("=" * 55)
    print("  YOLOv8 Classification Training")
    print("=" * 55)
    print()

    if not os.path.isdir(train_dir):
        print(f"[ERROR] Training directory not found: {train_dir}")
        print("        Run setup_dataset.py or download_neu_dataset.py first.")
        sys.exit(1)

    # Auto-detect classes from train/ subfolders
    classes = sorted([
        d for d in os.listdir(train_dir)
        if os.path.isdir(os.path.join(train_dir, d))
    ])

    if len(classes) < 2:
        print(f"[ERROR] Need at least 2 class folders in {train_dir}")
        print(f"        Found: {classes if classes else '(none)'}")
        sys.exit(1)

    print(f"  Classes detected: {len(classes)}")
    print()
    print("  Dataset summary:")

    total_train = 0
    total_val = 0
    for cls in classes:
        t_count = count_images(os.path.join(train_dir, cls))
        v_count = count_images(os.path.join(val_dir, cls))
        total_train += t_count
        total_val += v_count
        print(f"    {cls:20s}  train: {t_count:4d}   val: {v_count:4d}")

    print(f"    {'TOTAL':20s}  train: {total_train:4d}   val: {total_val:4d}")
    print()

    if total_train < len(classes) * 2:
        print(f"[ERROR] Need at least 2 images per class in train/. Found {total_train} total.")
        sys.exit(1)

    if total_val == 0:
        print("[WARNING] No validation images found. Move ~20% from train/ to val/ for proper evaluation.")
        print("          Training will proceed but metrics may be unreliable.")
        print()

    # ── Train ──
    from ultralytics import YOLO

    print("[INFO] Loading YOLOv8n-cls pretrained backbone...")
    model = YOLO("yolov8n-cls.pt")

    print("[INFO] Starting training...\n")
    results = model.train(
        data=dataset_dir,
        epochs=25,
        imgsz=640,
        batch=16,
        patience=10,       # Early stopping patience
        project=os.path.join(project_dir, "runs", "classify"),
        name="train",
        exist_ok=True,      # Overwrite previous run
        verbose=True,
    )

    # ── Results ──
    best_weights = os.path.join(project_dir, "runs", "classify", "train", "weights", "best.pt")
    print()
    print("=" * 55)
    print("  Training Complete!")
    print("=" * 55)
    print(f"  Best weights:  {best_weights}")
    print()
    print("  Next step:")
    print("    python inspect_live.py")
    print()


if __name__ == "__main__":
    main()
