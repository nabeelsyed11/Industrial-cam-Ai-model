"""
camera_stream.py
================
Live camera streaming & data collection for Hikrobot MV-CS060-10GM.

Controls:
    q       - Quit
    s       - Save current frame to dataset (under current label)
    t       - Toggle label between OK and NG
    + / =   - Increase exposure time (+100 us)
    - / _   - Decrease exposure time (-100 us)

Usage:
    python camera_stream.py
    python camera_stream.py --exposure 400 --roi 0 400 3072 1200

Requirements:
    - MVS desktop app must be CLOSED before running
    - Camera must be connected via GigE Ethernet
    - Run setup_dataset.py first to create folder structure
"""

import argparse
import ctypes
import os
import sys
import time
import cv2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from MvImport.MvCameraControl_class import MV_FRAME_OUT
from camera_utils import (
    close_camera,
    frame_to_bgr,
    get_exposure,
    open_hikrobot_camera,
    set_exposure,
)


def parse_args():
    parser = argparse.ArgumentParser(description="Hikrobot MV-CS060-10GM Data Collection")
    parser.add_argument("--exposure", type=float, default=None,
                        help="Fixed exposure time in microseconds (e.g. 300 for fast conveyor)")
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"), default=None,
                        help="Optional on-camera ROI: offset_x offset_y width height")
    parser.add_argument("--out-dir", type=str, default=None,
                        help="Optional flat folder for raw object-detection captures (e.g. dataset/raw_captures)")
    return parser.parse_args()


def main():
    args = parse_args()
    project_dir = os.path.dirname(os.path.abspath(__file__))
    if args.out_dir:
        raw_dir = os.path.abspath(args.out_dir)
        os.makedirs(raw_dir, exist_ok=True)
        dataset_dir = None
    else:
        raw_dir = None
        dataset_dir = os.path.join(project_dir, "dataset", "train")
        if not os.path.isdir(dataset_dir):
            print("[ERROR] Dataset folders not found. Run setup_dataset.py first.")
            return

    cam = open_hikrobot_camera(exposure_us=args.exposure, roi=args.roi, trigger_mode=0)
    if cam is None:
        return

    print("[OK] Streaming started.\n")

    current_label = "OK"
    img_counter = {"OK": 0, "NG": 0}
    frame_count = 0
    fps_start = time.time()
    fps_display = 0.0
    exposure_us = get_exposure(cam) or 1000.0

    st_out_frame = MV_FRAME_OUT()
    ctypes.memset(ctypes.byref(st_out_frame), 0, ctypes.sizeof(st_out_frame))

    print("-" * 55)
    print("  Controls:")
    print("    q      ->  Quit")
    print("    s      ->  Save frame to dataset")
    print(f"    t      ->  Toggle label (current: {current_label})")
    print("    + / -  ->  Adjust exposure time (+/- 100 us)")
    print("-" * 55)

    try:
        while True:
            ret = cam.MV_CC_GetImageBuffer(st_out_frame, 1000)
            if ret != 0:
                continue

            bgr = frame_to_bgr(st_out_frame)
            cam.MV_CC_FreeImageBuffer(st_out_frame)

            if bgr is None:
                continue

            frame_count += 1
            elapsed = time.time() - fps_start
            if elapsed >= 1.0:
                fps_display = frame_count / elapsed
                frame_count = 0
                fps_start = time.time()

            h, w = bgr.shape[:2]
            scale = min(1280 / w, 960 / h, 1.0)
            if scale < 1.0:
                display = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            else:
                display = bgr.copy()

            sharpness = cv2.Laplacian(cv2.cvtColor(display, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            if raw_dir:
                cv2.putText(display, "Mode: RAW CAPTURE (for Roboflow/CVAT)", (15, 35),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 200, 255), 2)
            else:
                label_color = (0, 200, 0) if current_label == "OK" else (0, 0, 220)
                cv2.putText(display, f"Label: {current_label}", (15, 35),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.0, label_color, 2)
            cv2.putText(display, f"FPS: {fps_display:.1f}  |  Focus: {sharpness:.0f}  |  Exp: {exposure_us:.0f} us", (15, 70),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 1)
            cv2.putText(display, f"Saved  OK:{img_counter['OK']}  NG:{img_counter['NG']}", (15, 100),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 180, 180), 1)
            cv2.putText(display, "[s] Save  [t] Toggle  [+/-] Exposure  [q] Quit", (15, display.shape[0] - 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (140, 140, 140), 1)

            cv2.imshow("Hikrobot MV-CS060-10GM — Data Collection", display)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                print("\n[INFO] Quitting...")
                break

            elif key == ord("t"):
                current_label = "NG" if current_label == "OK" else "OK"
                print(f"[LABEL] Switched to: {current_label}")

            elif key in (ord("+"), ord("=")):
                exposure_us = min(exposure_us + 100.0, 100000.0)
                if set_exposure(cam, exposure_us):
                    print(f"[EXPOSURE] {exposure_us:.0f} us")

            elif key in (ord("-"), ord("_")):
                exposure_us = max(exposure_us - 100.0, 20.0)
                if set_exposure(cam, exposure_us):
                    print(f"[EXPOSURE] {exposure_us:.0f} us")

            elif key == ord("s"):
                ts = int(time.time() * 1000)
                if raw_dir:
                    save_dir = raw_dir
                    filename = f"cap_{ts}_{img_counter['OK']:04d}.jpg"
                    img_counter["OK"] += 1
                    count_now = img_counter["OK"]
                else:
                    save_dir = os.path.join(dataset_dir, current_label)
                    os.makedirs(save_dir, exist_ok=True)
                    filename = f"{current_label}_{ts}_{img_counter[current_label]:04d}.jpg"
                    img_counter[current_label] += 1
                    count_now = img_counter[current_label]
                filepath = os.path.join(save_dir, filename)
                cv2.imwrite(filepath, bgr)
                print(f"[SAVED] {filepath}  (total: {count_now})")

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted by user.")

    close_camera(cam)
    cv2.destroyAllWindows()

    print("\n[OK] Camera released. Session summary:")
    print(f"     OK images saved: {img_counter['OK']}")
    print(f"     NG images saved: {img_counter['NG']}")


if __name__ == "__main__":
    main()
