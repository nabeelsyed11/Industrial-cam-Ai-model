"""
inspect_live.py
===============
Real-time PCB defect object detection using Hikrobot MV-CS060-10GM + YOLOv8.
Supports .onnx (AMD GPU via onnxruntime-directml) and .pt weights, threaded
camera capture, object tracking, and PLC reject triggering (Modbus TCP or
camera Line1 opto-isolated output).

Controls:
    q       - Quit
    s       - Save current annotated frame
    r       - Toggle auto-save of NG frames
    + / =   - Increase exposure time (+100 us)
    - / _   - Decrease exposure time (-100 us)

Usage:
    python inspect_live.py
    python inspect_live.py --exposure 300 --conf 0.35
    python inspect_live.py --plc-ip 192.168.1.50 --plc-coil 0
    python inspect_live.py --source test_pcb.jpg
"""

import argparse
from collections import Counter
import csv
import ctypes
import os
import queue
import sys
import threading
import time
import cv2
from ultralytics import YOLO

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from MvImport.MvCameraControl_class import MV_FRAME_OUT
from camera_utils import (
    close_camera,
    frame_to_bgr,
    get_exposure,
    open_hikrobot_camera,
    pulse_camera_line_out,
    set_exposure,
)


def parse_args():
    parser = argparse.ArgumentParser(description="Real-time Conveyor Defect Detection")
    parser.add_argument("--model", type=str, default=None,
                        help="Path to .onnx or .pt detection model (auto-detects runs/detect/train/weights/)")
    parser.add_argument("--source", type=str, default=None,
                        help="Optional image/video file to test without a camera")
    parser.add_argument("--conf", type=float, default=0.35, help="Detection confidence threshold")
    parser.add_argument("--imgsz", type=int, default=640, help="Inference image size")
    parser.add_argument("--exposure", type=float, default=None,
                        help="Fixed camera exposure in microseconds (e.g. 300)")
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "W", "H"), default=None,
                        help="On-camera ROI: offset_x offset_y width height")
    parser.add_argument("--no-track", action="store_true",
                        help="Disable object tracking (use raw per-frame detection)")
    parser.add_argument("--mode", choices=["defect", "detect"], default="defect",
                        help="'defect' flags non-OK detections as NG; 'detect' shows general object recognition")
    parser.add_argument("--classes", nargs="+", default=None,
                        help="Optional class names to detect (e.g. --classes Bolt Nut)")
    parser.add_argument("--ok-classes", nargs="+", default=["OK"],
                        help="Class names treated as GOOD/OK in defect mode (e.g. --ok-classes Bolt)")
    parser.add_argument("--ng-classes", nargs="+", default=None,
                        help="Class names treated as NOT GOOD/NG in defect mode (e.g. --ng-classes Nut)")
    parser.add_argument("--plc-ip", type=str, default=None,
                        help="Optional PLC IP for Modbus TCP reject trigger")
    parser.add_argument("--plc-port", type=int, default=502, help="PLC Modbus TCP port")
    parser.add_argument("--plc-coil", type=int, default=0, help="PLC Modbus coil address for reject")
    parser.add_argument("--plc-pulse-ms", type=int, default=100, help="Reject pulse duration in ms")
    parser.add_argument("--plc-cooldown", type=float, default=0.5,
                        help="Minimum seconds between PLC reject triggers")
    parser.add_argument("--cam-line-out", action="store_true",
                        help="Also pulse camera Line1 opto-isolated output on defect")
    parser.add_argument("--gpio-pin", type=int, default=None,
                        help="Alias for --gpio-ng-pin (BCM GPIO pin to pulse on NG/NOT GOOD)")
    parser.add_argument("--gpio-ng-pin", type=int, default=None,
                        help="Raspberry Pi 5 BCM GPIO pin to pulse on NG/NOT GOOD (e.g. 17)")
    parser.add_argument("--gpio-ok-pin", type=int, default=None,
                        help="Raspberry Pi 5 BCM GPIO pin to pulse on OK/GOOD (e.g. 27)")
    parser.add_argument("--gpio-pulse-ms", type=int, default=100,
                        help="Raspberry Pi GPIO reject pulse duration in ms")
    parser.add_argument("--gpio-cooldown", type=float, default=0.5,
                        help="Minimum seconds between Raspberry Pi GPIO pulses")
    parser.add_argument("--gpio-active-low", action="store_true",
                        help="Use active-low logic for relay boards (LOW triggers reject)")
    return parser.parse_args()


def resolve_model_path(project_dir, explicit_path):
    """Find best_ncnn_model (fastest on ARM64/Pi), best.onnx, or best.pt."""
    if explicit_path:
        return explicit_path
    candidates = [
        os.path.join(project_dir, "runs", "detect", "train", "weights", "best_ncnn_model"),
        os.path.join(project_dir, "runs", "detect", "train", "weights", "best.onnx"),
        os.path.join(project_dir, "runs", "detect", "train", "weights", "best.pt"),
        os.path.join(project_dir, "best_ncnn_model"),
        os.path.join(project_dir, "best.onnx"),
        os.path.join(project_dir, "best.pt"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[1]


class PLCRejectController:
    """Non-blocking Modbus TCP coil pulse controller for PLC actuator triggering."""

    def __init__(self, ip=None, port=502, coil=0, pulse_ms=100, cooldown_s=0.5):
        self.ip = ip
        self.port = port
        self.coil = coil
        self.pulse_ms = pulse_ms
        self.cooldown_s = cooldown_s
        self.client = None
        self._lock = threading.Lock()
        self._last_trigger = 0.0

        if not ip:
            return

        try:
            from pymodbus.client import ModbusTcpClient
            self.client = ModbusTcpClient(ip, port=port, timeout=1.0)
            if self.client.connect():
                print(f"[OK] Connected to PLC Modbus TCP at {ip}:{port} (coil {coil})")
            else:
                print(f"[WARN] Could not connect to PLC at {ip}:{port} — running without PLC.")
                self.client = None
        except ImportError:
            print("[WARN] pymodbus not installed (pip install pymodbus). PLC output disabled.")
            self.client = None

    def trigger_reject(self):
        """Send a non-blocking reject pulse to the PLC coil if cooldown has elapsed."""
        if self.client is None:
            return False
        now = time.time()
        with self._lock:
            if now - self._last_trigger < self.cooldown_s:
                return False
            self._last_trigger = now

        def _pulse():
            try:
                self.client.write_coil(self.coil, True)
                time.sleep(self.pulse_ms / 1000.0)
                self.client.write_coil(self.coil, False)
            except Exception as exc:
                print(f"[WARN] PLC write failed: {exc}")

        threading.Thread(target=_pulse, daemon=True).start()
        return True

    def close(self):
        if self.client is not None:
            self.client.close()


class PiGPIOController:
    """Non-blocking Raspberry Pi 5 GPIO pulse controller (via gpiozero/lgpio)."""

    def __init__(self, pin=None, pulse_ms=100, cooldown_s=0.5, active_low=False, label="OUTPUT"):
        self.pin = pin
        self.pulse_ms = pulse_ms
        self.cooldown_s = cooldown_s
        self.label = label
        self.device = None
        self._lock = threading.Lock()
        self._last_trigger = 0.0

        if pin is None:
            return

        try:
            from gpiozero import OutputDevice
            self.device = OutputDevice(pin, active_high=not active_low, initial_value=False)
            polarity = "active-low" if active_low else "active-high"
            print(f"[OK] Raspberry Pi GPIO BCM {pin} ({label}) ready ({polarity}, {pulse_ms}ms pulse)")
        except ImportError:
            print(f"[WARN] gpiozero not installed (pip install gpiozero lgpio). GPIO {label} disabled.")
        except Exception as exc:
            print(f"[WARN] Could not initialize GPIO {pin} ({label}): {exc} — running without GPIO.")
            self.device = None

    def trigger_reject(self):
        """Send a non-blocking pulse on the configured GPIO pin if cooldown has elapsed."""
        if self.device is None:
            return False
        now = time.time()
        with self._lock:
            if now - self._last_trigger < self.cooldown_s:
                return False
            self._last_trigger = now

        def _pulse():
            try:
                self.device.on()
                time.sleep(self.pulse_ms / 1000.0)
                self.device.off()
            except Exception as exc:
                print(f"[WARN] GPIO pulse failed: {exc}")

        threading.Thread(target=_pulse, daemon=True).start()
        return True

    def close(self):
        if self.device is not None:
            try:
                self.device.off()
                self.device.close()
            except Exception:
                pass


class FrameGrabber:
    """Dedicated camera grab thread that always keeps the latest frame."""

    def __init__(self, cam):
        self.cam = cam
        self._lock = threading.Lock()
        self._latest_frame = None
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        st_out_frame = MV_FRAME_OUT()
        ctypes.memset(ctypes.byref(st_out_frame), 0, ctypes.sizeof(st_out_frame))
        while self._running:
            ret = self.cam.MV_CC_GetImageBuffer(st_out_frame, 500)
            if ret != 0:
                continue
            bgr = frame_to_bgr(st_out_frame)
            self.cam.MV_CC_FreeImageBuffer(st_out_frame)
            if bgr is not None:
                with self._lock:
                    self._latest_frame = bgr

    def read(self):
        with self._lock:
            frame = self._latest_frame
            self._latest_frame = None
            return frame

    def stop(self):
        self._running = False
        self._thread.join(timeout=1.5)


class AsyncImageSaver:
    """Background worker to save NG images without stalling inference."""

    def __init__(self, max_queue=32):
        self._q = queue.Queue(maxsize=max_queue)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running or not self._q.empty():
            try:
                path, img = self._q.get(timeout=0.2)
                cv2.imwrite(path, img)
                self._q.task_done()
            except queue.Empty:
                continue

    def save(self, path, img):
        try:
            self._q.put_nowait((path, img.copy()))
            return True
        except queue.Full:
            return False

    def stop(self):
        self._running = False
        self._thread.join(timeout=2.0)


def class_color(cls_id):
    """Deterministic bright BGR color for general object detection classes."""
    palette = [
        (0, 200, 0), (255, 160, 0), (0, 200, 255), (220, 80, 255),
        (255, 220, 0), (80, 255, 160), (255, 100, 100), (140, 200, 255),
    ]
    return palette[int(cls_id) % len(palette)]


def draw_detections(display, boxes, names, scale_x, scale_y, mode="defect", ok_classes=None, ng_classes=None):
    """Draw bounding boxes and labels onto the scaled display frame."""
    detections = []
    if boxes is None or len(boxes) == 0:
        return detections

    ok_set = {c.lower() for c in (ok_classes or ["OK"])}
    ng_set = {c.lower() for c in ng_classes} if ng_classes else None
    custom_labels = (ok_set != {"ok"}) or (ng_set is not None)

    xyxy_list = boxes.xyxy.cpu().numpy()
    conf_list = boxes.conf.cpu().numpy()
    cls_list = boxes.cls.cpu().numpy().astype(int)
    id_list = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else [None] * len(cls_list)

    for (x1, y1, x2, y2), conf, cls_id, track_id in zip(xyxy_list, conf_list, cls_list, id_list):
        label = names.get(cls_id, str(cls_id))
        detections.append((label, float(conf), track_id))

        dx1, dy1 = int(x1 * scale_x), int(y1 * scale_y)
        dx2, dy2 = int(x2 * scale_x), int(y2 * scale_y)
        status_tag = ""
        if mode == "detect":
            color = class_color(cls_id)
        else:
            lbl_low = label.lower()
            if lbl_low in ok_set:
                color = (0, 200, 0)
                if custom_labels:
                    status_tag = " [GOOD]"
            elif ng_set is None or lbl_low in ng_set:
                color = (0, 0, 230)
                if custom_labels:
                    status_tag = " [NOT GOOD]"
            else:
                color = (180, 180, 180)

        cv2.rectangle(display, (dx1, dy1), (dx2, dy2), color, 2)
        prefix = f"#{track_id} " if track_id is not None else ""
        tag = f"{prefix}{label}{status_tag} {conf * 100:.0f}%"
        cv2.putText(display, tag, (dx1, max(20, dy1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    return detections


def draw_count_panel(display, detections, session_counts=None, max_rows=10):
    """Draw a semi-transparent item & session counter panel below the top banner."""
    session_total = sum(session_counts.values()) if session_counts else 0
    if not detections and session_total == 0:
        return

    lines = [
        f"Session Total: {session_total}",
        f"In Frame     : {len(detections)}",
    ]

    display_counts = session_counts if session_total > 0 else Counter(d[0] for d in detections)
    items = sorted(display_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:max_rows]
    if items:
        lines.append("-" * 20)
        lines.extend(f"  {name}: {cnt}" for name, cnt in items)
    if len(display_counts) > max_rows:
        lines.append(f"  +{len(display_counts) - max_rows} more...")

    panel_w = 270
    line_h = 24
    panel_h = 16 + len(lines) * line_h
    x0, y0 = 12, 62

    overlay = display.copy()
    cv2.rectangle(overlay, (x0, y0), (x0 + panel_w, y0 + panel_h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.72, display, 0.28, 0, display)
    cv2.rectangle(display, (x0, y0), (x0 + panel_w, y0 + panel_h), (100, 100, 100), 1)

    for idx, text in enumerate(lines):
        y = y0 + 22 + idx * line_h
        color = (0, 230, 255) if idx == 0 else ((180, 255, 180) if idx == 1 else (240, 240, 240))
        weight = 2 if idx == 0 else 1
        cv2.putText(display, text, (x0 + 10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.58, color, weight)


def draw_count_panel(display, detections, session_counts=None, max_rows=10):
    """Draw a semi-transparent item & session counter panel below the top banner."""
    session_total = sum(session_counts.values()) if session_counts else 0
    if not detections and session_total == 0:
        return

    lines = [
        f"Session Total: {session_total}",
        f"In Frame     : {len(detections)}",
    ]

    display_counts = session_counts if session_total > 0 else Counter(d[0] for d in detections)
    items = sorted(display_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:max_rows]
    if items:
        lines.append("-" * 20)
        lines.extend(f"  {name}: {cnt}" for name, cnt in items)
    if len(display_counts) > max_rows:
        lines.append(f"  +{len(display_counts) - max_rows} more...")

    panel_w = 270
    line_h = 24
    panel_h = 16 + len(lines) * line_h
    x0, y0 = 12, 62

    overlay = display.copy()
    cv2.rectangle(overlay, (x0, y0), (x0 + panel_w, y0 + panel_h), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.72, display, 0.28, 0, display)
    cv2.rectangle(display, (x0, y0), (x0 + panel_w, y0 + panel_h), (100, 100, 100), 1)

    for idx, text in enumerate(lines):
        y = y0 + 22 + idx * line_h
        color = (0, 230, 255) if idx == 0 else ((180, 255, 180) if idx == 1 else (240, 240, 240))
        weight = 2 if idx == 0 else 1
        cv2.putText(display, text, (x0 + 10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.58, color, weight)


def main():
    args = parse_args()
    project_dir = os.path.dirname(os.path.abspath(__file__))

    model_path = resolve_model_path(project_dir, args.model)
    is_hub_model = args.model and os.sep not in args.model and "/" not in args.model and args.model.endswith(".pt")
    if not is_hub_model and not os.path.exists(model_path):
        print(f"[ERROR] Detection model not found at:\n  {model_path}")
        print("        Place your Colab-trained best.onnx / best.pt in runs/detect/train/weights/")
        return

    print(f"[INFO] Loading detection model: {model_path}")
    model = YOLO(model_path, task="detect")
    print(f"[OK]   Classes: {model.names}")

    class_ids = None
    if args.classes:
        name_map = {str(v).lower(): int(k) for k, v in model.names.items()}
        class_ids = []
        for cname in args.classes:
            if cname.lower() in name_map:
                class_ids.append(name_map[cname.lower()])
            else:
                print(f"[WARN] Class '{cname}' not found in model.names")
        if not class_ids:
            print("[ERROR] None of the requested --classes exist in this model.")
            return
        print(f"[OK]   Filtering to classes: {[model.names[i] for i in class_ids]}")

    ok_set = {c.lower() for c in args.ok_classes}
    ng_set = {c.lower() for c in args.ng_classes} if args.ng_classes else None

    log_path = os.path.join(project_dir, "inspection_log.csv")
    log_exists = os.path.isfile(log_path)
    log_file = open(log_path, "a", newline="")
    csv_writer = csv.writer(log_file)
    if not log_exists:
        csv_writer.writerow(["timestamp", "status", "defects", "max_conf", "saved_frame"])

    ng_save_dir = os.path.join(project_dir, "ng_captures")
    os.makedirs(ng_save_dir, exist_ok=True)

    plc = PLCRejectController(
        ip=args.plc_ip,
        port=args.plc_port,
        coil=args.plc_coil,
        pulse_ms=args.plc_pulse_ms,
        cooldown_s=args.plc_cooldown,
    )
    ng_pin = args.gpio_ng_pin if args.gpio_ng_pin is not None else args.gpio_pin
    gpio_ng = PiGPIOController(
        pin=ng_pin,
        pulse_ms=args.gpio_pulse_ms,
        cooldown_s=args.gpio_cooldown,
        active_low=args.gpio_active_low,
        label="NG/NOT GOOD",
    )
    gpio_ok = PiGPIOController(
        pin=args.gpio_ok_pin,
        pulse_ms=args.gpio_pulse_ms,
        cooldown_s=args.gpio_cooldown,
        active_low=args.gpio_active_low,
        label="OK/GOOD",
    )
    saver = AsyncImageSaver()

    cam = None
    grabber = None
    cap = None
    static_image = None

    if args.source:
        if args.source.lower().endswith((".jpg", ".jpeg", ".png", ".bmp")):
            static_image = cv2.imread(args.source)
            if static_image is None:
                print(f"[ERROR] Could not read image: {args.source}")
                return
        else:
            cap = cv2.VideoCapture(args.source)
            if not cap.isOpened():
                print(f"[ERROR] Could not open video: {args.source}")
                return
    else:
        cam = open_hikrobot_camera(exposure_us=args.exposure, roi=args.roi, trigger_mode=0)
        if cam is None:
            plc.close()
            gpio_ng.close()
            gpio_ok.close()
            saver.stop()
            log_file.close()
            return
        grabber = FrameGrabber(cam)
        print("[OK] Streaming started — running live PCB defect detection.\n")

    auto_save_ng = True
    frame_idx = 0
    ng_frames = 0
    seen_ng_tracks = set()
    seen_ok_tracks = set()
    seen_session_tracks = set()
    session_class_counts = Counter()
    fps_count = 0
    fps_start = time.time()
    fps_display = 0.0
    exposure_us = get_exposure(cam) if cam else 0.0

    print("-" * 60)
    print("  Controls:  [q] Quit  [s] Save frame  [c] Reset counter  [r] NG-save  [+/-] Exposure")
    print("-" * 60)

    try:
        while True:
            if static_image is not None:
                bgr = static_image.copy()
            elif cap is not None:
                ok, bgr = cap.read()
                if not ok:
                    break
            else:
                bgr = grabber.read()
                if bgr is None:
                    time.sleep(0.002)
                    continue

            fps_count += 1
            elapsed = time.time() - fps_start
            if elapsed >= 1.0:
                fps_display = fps_count / elapsed
                fps_count = 0
                fps_start = time.time()

            if args.no_track or static_image is not None:
                results = model.predict(bgr, conf=args.conf, imgsz=args.imgsz,
                                        classes=class_ids, verbose=False)
            else:
                results = model.track(bgr, persist=True, conf=args.conf, imgsz=args.imgsz,
                                      classes=class_ids, tracker="bytetrack.yaml", verbose=False)

            res = results[0]
            h, w = bgr.shape[:2]
            scale = min(1280 / w, 960 / h, 1.0)
            if scale < 1.0:
                dw, dh = int(w * scale), int(h * scale)
                display = cv2.resize(bgr, (dw, dh), interpolation=cv2.INTER_LINEAR)
            else:
                dw, dh = w, h
                display = bgr.copy()

            detections = draw_detections(
                display, res.boxes, model.names, dw / w, dh / h,
                mode=args.mode, ok_classes=args.ok_classes, ng_classes=args.ng_classes,
            )
            for label, _, track_id in detections:
                if track_id is not None and track_id not in seen_session_tracks:
                    seen_session_tracks.add(track_id)
                    session_class_counts[label] += 1
            sharpness = cv2.Laplacian(cv2.cvtColor(display[::4, ::4], cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            if args.mode == "defect":
                if ng_set is not None:
                    defect_dets = [d for d in detections if d[0].lower() in ng_set]
                else:
                    defect_dets = [d for d in detections if d[0].lower() not in ok_set]
                good_dets = [d for d in detections if d[0].lower() in ok_set]
            else:
                defect_dets = []
                good_dets = []

            frame_idx += 1
            is_ng = len(defect_dets) > 0
            status = "NG" if is_ng else "OK"
            max_conf = max((d[1] for d in defect_dets), default=0.0)
            defect_summary = ";".join(f"{d[0]}:{d[1]:.2f}" for d in defect_dets)
            saved_path = ""

            if is_ng:
                ng_frames += 1
                # Trigger PLC once per tracked defect (or on cooldown if untracked)
                new_defect = any(d[2] is None or d[2] not in seen_ng_tracks for d in defect_dets)
                for d in defect_dets:
                    if d[2] is not None:
                        seen_ng_tracks.add(d[2])

                if new_defect:
                    plc.trigger_reject()
                    gpio_ng.trigger_reject()
                    if args.cam_line_out and cam is not None:
                        pulse_camera_line_out(cam, line="Line1", duration_ms=args.plc_pulse_ms)

                if auto_save_ng:
                    ts_ms = int(time.time() * 1000)
                    saved_path = os.path.join(ng_save_dir, f"NG_{ts_ms}_{len(defect_dets)}def.jpg")
                    saver.save(saved_path, display)

                csv_writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), status, defect_summary, f"{max_conf:.4f}", saved_path])
                log_file.flush()

            if good_dets:
                new_good = any(d[2] is None or d[2] not in seen_ok_tracks for d in good_dets)
                for d in good_dets:
                    if d[2] is not None:
                        seen_ok_tracks.add(d[2])
                if new_good:
                    gpio_ok.trigger_reject()

            # Top status bar
            if args.mode == "detect":
                banner_color = (180, 110, 0) if detections else (70, 70, 70)
                banner_text = f"DETECTED: {len(detections)} OBJECT(S)" if detections else "SCANNING - NO OBJECTS"
            else:
                if is_ng:
                    banner_color = (0, 0, 200)
                    banner_text = f"NOT GOOD ({len(defect_dets)})" if ng_set else f"DEFECT DETECTED ({len(defect_dets)})"
                elif good_dets:
                    banner_color = (0, 170, 0)
                    banner_text = f"GOOD ({len(good_dets)})"
                else:
                    banner_color = (0, 170, 0)
                    banner_text = "PASS / NO DEFECTS"

            overlay = display.copy()
            cv2.rectangle(overlay, (0, 0), (dw, 52), banner_color, -1)
            cv2.addWeighted(overlay, 0.7, display, 0.3, 0, display)
            cv2.putText(display, banner_text, (15, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)

            draw_count_panel(display, detections, session_counts=session_class_counts)
            session_total = sum(session_class_counts.values())
            if args.mode == "detect":
                stats_text = (
                    f"FPS: {fps_display:.1f}  |  Focus: {sharpness:.0f}  |  "
                    f"In Frame: {len(detections)}  |  Session Total: {session_total}"
                )
            else:
                stats_text = (
                    f"FPS: {fps_display:.1f}  |  Focus: {sharpness:.0f}  |  "
                    f"Session: {session_total}  |  NG: {ng_frames}  |  "
                    f"NG-save: {'ON' if auto_save_ng else 'OFF'}"
                )
            if cam is not None and exposure_us:
                stats_text += f"  |  Exp: {exposure_us:.0f}us"
            cv2.putText(display, stats_text, (15, dh - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)

            cv2.imshow("PCB Defect Detection — MV-CS060-10GM", display)

            wait_ms = 0 if static_image is not None else 1
            key = cv2.waitKey(wait_ms) & 0xFF

            if key == ord("q") or static_image is not None:
                break
            elif key == ord("r"):
                auto_save_ng = not auto_save_ng
                print(f"[TOGGLE] NG auto-save: {'ON' if auto_save_ng else 'OFF'}")
            elif key == ord("c"):
                seen_session_tracks.clear()
                session_class_counts.clear()
                print("[RESET] Session object counter cleared.")
            elif key == ord("s"):
                save_path = os.path.join(project_dir, f"inspect_{status}_{int(time.time() * 1000)}.jpg")
                cv2.imwrite(save_path, display)
                print(f"[SAVED] {save_path}")
            elif cam is not None and key in (ord("+"), ord("=")):
                exposure_us = min((exposure_us or 1000.0) + 100.0, 100000.0)
                set_exposure(cam, exposure_us)
            elif cam is not None and key in (ord("-"), ord("_")):
                exposure_us = max((exposure_us or 1000.0) - 100.0, 20.0)
                set_exposure(cam, exposure_us)

    except KeyboardInterrupt:
        print("\n[INFO] Interrupted by user.")

    if grabber is not None:
        grabber.stop()
    if cam is not None:
        close_camera(cam)
    if cap is not None:
        cap.release()
    saver.stop()
    plc.close()
    gpio_ng.close()
    gpio_ok.close()
    cv2.destroyAllWindows()
    log_file.close()

    print("\n" + "=" * 55)
    print("  Inspection Session Report")
    print("=" * 55)
    print(f"  Frames processed : {frame_idx}")
    print(f"  Session objects  : {sum(session_class_counts.values())}")
    if session_class_counts:
        for cls_name, cnt in sorted(session_class_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            print(f"    - {cls_name:18s}: {cnt}")
    print(f"  NG frames        : {ng_frames}")
    print(f"  Log file         : {log_path}")
    print(f"  NG captures      : {ng_save_dir}")
    print("=" * 55)


if __name__ == "__main__":
    main()
