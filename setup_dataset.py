"""
setup_dataset.py
================
Creates the folder structure required by YOLOv8 classification training.

Run once before collecting data:
    python setup_dataset.py
"""

import os

DATASET_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset")

FOLDERS = [
    os.path.join(DATASET_ROOT, "train", "OK"),
    os.path.join(DATASET_ROOT, "train", "NG"),
    os.path.join(DATASET_ROOT, "val", "OK"),
    os.path.join(DATASET_ROOT, "val", "NG"),
]


def main():
    print("=" * 50)
    print("  Dataset Folder Setup")
    print("=" * 50)

    for folder in FOLDERS:
        os.makedirs(folder, exist_ok=True)
        print(f"  [OK] {folder}")

    print()
    print("Dataset structure created successfully!")
    print()
    print("Next steps:")
    print("  1. Run  camera_stream.py  to collect sample images")
    print("  2. Press 't' to toggle between OK / NG label")
    print("  3. Press 's' to save the current frame")
    print("  4. Move ~20% of images from train/ to val/ for validation")
    print("  5. Run  train_model.py  to train your classifier")


if __name__ == "__main__":
    main()
