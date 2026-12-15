"""
camera_utils.py
===============
Shared Hikrobot MVS camera helpers for MV-CS060-10GM.
Provides device discovery, frame conversion, fast-conveyor exposure/ROI setup,
and optional hardware digital output pulsing for PLC integration.
"""

import ctypes
import time
import threading
import numpy as np
import cv2

from MvImport.MvCameraControl_class import (
    MvCamera,
    MV_CC_DEVICE_INFO,
    MV_CC_DEVICE_INFO_LIST,
    MVCC_FLOATVALUE,
    MV_GIGE_DEVICE,
    MV_USB_DEVICE,
    MV_ACCESS_Exclusive,
    PixelType_Gvsp_Mono8,
    PixelType_Gvsp_BGR8_Packed,
    PixelType_Gvsp_RGB8_Packed,
    PixelType_Gvsp_BayerGR8,
    PixelType_Gvsp_BayerRG8,
    PixelType_Gvsp_BayerGB8,
    PixelType_Gvsp_BayerBG8,
)


def print_device_info(device_info):
    """Print discovered camera details."""
    if device_info.nTLayerType == MV_GIGE_DEVICE:
        gige = device_info.SpecialInfo.stGigEInfo
        ip = (
            f"{(gige.nCurrentIp >> 24) & 0xFF}."
            f"{(gige.nCurrentIp >> 16) & 0xFF}."
            f"{(gige.nCurrentIp >> 8) & 0xFF}."
            f"{gige.nCurrentIp & 0xFF}"
        )
        model = bytes(gige.chModelName).decode("ascii", errors="ignore").strip("\x00 ")
        print(f"  GigE Camera  |  IP: {ip}  |  Model: {model}")
    elif device_info.nTLayerType == MV_USB_DEVICE:
        usb = device_info.SpecialInfo.stUsb3VInfo
        model = bytes(usb.chModelName).decode("ascii", errors="ignore").strip("\x00 ")
        print(f"  USB Camera   |  Model: {model}")


def frame_to_bgr(out_frame):
    """Convert an MV_FRAME_OUT structure to a BGR numpy array for OpenCV & YOLO."""
    width = out_frame.stFrameInfo.nWidth
    height = out_frame.stFrameInfo.nHeight
    pixel_type = out_frame.stFrameInfo.enPixelType
    data_size = out_frame.stFrameInfo.nFrameLen

    buf_addr = ctypes.addressof(out_frame.pBufAddr.contents)
    p_data = (ctypes.c_ubyte * data_size).from_address(buf_addr)
    img_np = np.frombuffer(p_data, dtype=np.uint8)

    if pixel_type == PixelType_Gvsp_Mono8:
        frame = img_np.reshape((height, width))
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    if pixel_type == PixelType_Gvsp_BGR8_Packed:
        return img_np.reshape((height, width, 3)).copy()
    if pixel_type == PixelType_Gvsp_RGB8_Packed:
        rgb = img_np.reshape((height, width, 3))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    bayer_map = {
        PixelType_Gvsp_BayerGR8: cv2.COLOR_BayerGR2BGR,
        PixelType_Gvsp_BayerRG8: cv2.COLOR_BayerRG2BGR,
        PixelType_Gvsp_BayerGB8: cv2.COLOR_BayerGB2BGR,
        PixelType_Gvsp_BayerBG8: cv2.COLOR_BayerBG2BGR,
    }
    if pixel_type in bayer_map:
        bayer = img_np.reshape((height, width))
        return cv2.cvtColor(bayer, bayer_map[pixel_type])

    try:
        frame = img_np.reshape((height, width))
        return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
    except ValueError:
        print(f"[WARN] Unsupported pixel format: {pixel_type:#010x}")
        return None


def set_exposure(cam, exposure_us):
    """Disable auto-exposure and set fixed exposure time in microseconds."""
    cam.MV_CC_SetEnumValueByString("ExposureAuto", "Off")
    ret = cam.MV_CC_SetFloatValue("ExposureTime", float(exposure_us))
    if ret != 0:
        print(f"[WARN] Set ExposureTime={exposure_us} failed [0x{ret:08X}]")
        return False
    return True


def get_exposure(cam):
    """Read current camera exposure time in microseconds, or None on error."""
    st_float = MVCC_FLOATVALUE()
    ctypes.memset(ctypes.byref(st_float), 0, ctypes.sizeof(st_float))
    ret = cam.MV_CC_GetFloatValue("ExposureTime", st_float)
    if ret == 0:
        return float(st_float.fCurValue)
    return None


def apply_roi(cam, roi):
    """
    Apply on-camera ROI (offset_x, offset_y, width, height) to boost FPS on GigE.
    Must be called before MV_CC_StartGrabbing().
    """
    if not roi:
        return
    offset_x, offset_y, width, height = roi
    # Reset offsets first so shrinking/expanding doesn't exceed sensor bounds
    cam.MV_CC_SetIntValue("OffsetX", 0)
    cam.MV_CC_SetIntValue("OffsetY", 0)
    cam.MV_CC_SetIntValue("Width", int(width))
    cam.MV_CC_SetIntValue("Height", int(height))
    cam.MV_CC_SetIntValue("OffsetX", int(offset_x))
    cam.MV_CC_SetIntValue("OffsetY", int(offset_y))
    print(f"[OK] Camera ROI set to {width}x{height} at ({offset_x}, {offset_y})")


def open_hikrobot_camera(exposure_us=None, roi=None, trigger_mode=0):
    """
    Enumerate, open, configure, and start grabbing from the first Hikrobot camera.
    Returns the opened MvCamera instance, or None on failure.
    """
    device_list = MV_CC_DEVICE_INFO_LIST()
    tlayer_type = MV_GIGE_DEVICE | MV_USB_DEVICE

    ret = MvCamera.MV_CC_EnumDevices(tlayer_type, device_list)
    if ret != 0:
        print(f"[ERROR] EnumDevices failed [0x{ret:08X}]")
        return None

    if device_list.nDeviceNum == 0:
        print("[ERROR] No cameras found. Ensure the MVS desktop app is closed and the camera is connected.")
        return None

    print(f"\nFound {device_list.nDeviceNum} camera(s):")
    for i in range(device_list.nDeviceNum):
        dev = ctypes.cast(device_list.pDeviceInfo[i], ctypes.POINTER(MV_CC_DEVICE_INFO)).contents
        print(f"  [{i}] ", end="")
        print_device_info(dev)

    cam = MvCamera()
    st_device_info = ctypes.cast(device_list.pDeviceInfo[0], ctypes.POINTER(MV_CC_DEVICE_INFO)).contents

    ret = cam.MV_CC_CreateHandle(st_device_info)
    if ret != 0:
        print(f"[ERROR] CreateHandle failed [0x{ret:08X}]")
        return None

    ret = cam.MV_CC_OpenDevice(MV_ACCESS_Exclusive, 0)
    if ret != 0:
        print(f"[ERROR] OpenDevice failed [0x{ret:08X}]")
        cam.MV_CC_DestroyHandle()
        return None

    print("\n[OK] Camera opened successfully.")

    if st_device_info.nTLayerType == MV_GIGE_DEVICE:
        packet_size = cam.MV_CC_GetOptimalPacketSize()
        if int(packet_size) > 0:
            cam.MV_CC_SetIntValue("GevSCPSPacketSize", packet_size)
            print(f"[OK] GigE packet size set to {packet_size}")

    # TriggerMode: 0 = Continuous free-run (no hardware trigger sensor)
    cam.MV_CC_SetEnumValue("TriggerMode", int(trigger_mode))

    if roi is not None:
        apply_roi(cam, roi)

    if exposure_us is not None:
        if set_exposure(cam, exposure_us):
            print(f"[OK] Fixed exposure set to {exposure_us:.0f} us")

    ret = cam.MV_CC_StartGrabbing()
    if ret != 0:
        print(f"[ERROR] StartGrabbing failed [0x{ret:08X}]")
        cam.MV_CC_CloseDevice()
        cam.MV_CC_DestroyHandle()
        return None

    return cam


def pulse_camera_line_out(cam, line="Line1", duration_ms=50):
    """
    Non-blocking pulse on the camera's opto-isolated digital output (Line1/Line2).
    Can be wired directly to a PLC 24V Digital Input to trigger a reject actuator.
    """
    def _pulse():
        cam.MV_CC_SetEnumValueByString("LineSelector", line)
        cam.MV_CC_SetEnumValueByString("LineMode", "Strobe")
        cam.MV_CC_SetBoolValue("LineInverter", False)
        cam.MV_CC_SetBoolValue("UserOutputValue", True)
        time.sleep(duration_ms / 1000.0)
        cam.MV_CC_SetBoolValue("UserOutputValue", False)

    threading.Thread(target=_pulse, daemon=True).start()


def close_camera(cam):
    """Stop grabbing and release camera handle."""
    if cam is None:
        return
    cam.MV_CC_StopGrabbing()
    cam.MV_CC_CloseDevice()
    cam.MV_CC_DestroyHandle()
