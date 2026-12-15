# Digital Twin Implementation Guide
## Industrial AI Vision & Automation Cell

**Target Hardware:**
- **PLC:** Siemens S7-1200 (CPU 1212C / 1214C / 1215C)
- **HMI:** Siemens SIMATIC KTP400 Basic
- **Conveyor Drive:** Siemens Sinamics V20 VFD (RS-485 / Modbus RTU / USS)
- **Reject / Pusher Axis:** Schneider Electric Lexium 26 (LXM26) Servo Drive (PTO / Modbus)
- **Vision Subsystem:** Hikrobot MV-CS060-10GM GigE Camera + YOLOv8 AI Model
- **Workstation:** Industrial Edge PC (Python, OpenCV, Ultralytics)

---

## 1. Executive Summary

This engineering document provides the architecture, communication topology, memory mapping, and implementation roadmap to build a **real-time Digital Twin** for an automated vision inspection and sorting cell.

A **Digital Twin** is a real-time, synchronized virtual representation of the physical machine. In this automation cell, the Digital Twin achieves three operational objectives:
1. **Real-Time Data Mirroring (Digital Shadow):** Live bidirectional telemetry between S7-1200, drives, and the AI inspection engine.
2. **Kinematic & Physics Simulation (Virtual Commissioning):** A 3D virtual simulation of part movement along the conveyor, triggering of the virtual camera, and virtual ejection by the Schneider servo arm without wasting raw material.
3. **Predictive Maintenance & Process Optimization:** Correlating drive torque/current with optical defect rates to detect mechanical wear prior to component failure.

---

## 2. System Hardware & Communication Topology

```
+-----------------------------------------------------------------------------------+
|                              PHYSICAL AUTOMATION CELL                             |
|                                                                                   |
|   +-------------------+                     +-------------------+                 |
|   | Sinamics V20 VFD  |                     | Schneider LXM26   |                 |
|   | (Conveyor Motor)  |                     | (Servo Ejector)   |                 |
|   +---------+---------+                     +---------+---------+                 |
|             | RS-485 Modbus RTU                       | PTO (Pulse/Dir)           |
|             | (via CM 1241)                           | (Q0.0 / Q0.1)             |
|             v                                         v                           |
|   +-------------------------------------------------------------+                 |
|   |                  Siemens S7-1200 PLC                        |                 |
|   |  - Part Tracking FIFO Queue   - Motion Control (MC_Move)    |                 |
|   |  - Sensor Debouncing          - DB10 (Digital Twin Cache)   |                 |
|   +------------------+-----------------------+------------------+                 |
|                      |                       |                                    |
|             PROFINET |                       | S7Comm Protocol                    |
|                      v                       | (Ethernet TCP 102)                 |
|   +---------------------+                    v                                    |
|   | Siemens KTP400 HMI  |          +----------------------------------+           |
|   | (Operator Controls) |          | Industrial PC (Vision + Gateway) |           |
|   +---------------------+          |  - Python Snap7 Bridge           |           |
|                                    |  - YOLOv8 Inference Engine       |           |
|                                    +-----------------+----------------+           |
|                                                      | GigE Vision                |
|                                                      v                            |
|                                    +----------------------------------+           |
|                                    | Hikrobot MV-CS060-10GM Camera    |           |
+------------------------------------+----------------------------------+-----------+
                                                       |
                                           WebSockets / MQTT / REST
                                                       v
+-----------------------------------------------------------------------------------+
|                                DIGITAL TWIN PLATFORM                              |
|                                                                                   |
|   +-------------------------+   +-----------------------+   +-----------------+   |
|   |   3D Virtual Replica    |   |  Live SCADA Dashboard |   | Predictive AI   |   |
|   | (Three.js / WebGL 60FPS)|   | (Yield, Speed, Queue) |   | (Torque vs NG)  |   |
|   +-------------------------+   +-----------------------+   +-----------------+   |
+-----------------------------------------------------------------------------------+
```

---

## 3. Data Dictionary & Memory Map (S7-1200 DB10)

To allow the Digital Twin and Python AI vision script to interface with the S7-1200 PLC, create a dedicated non-optimized Data Block named `DB10` (**`DigitalTwin_DB`**).

| Byte Offset | Variable Name | Data Type | Direction | Description |
| :--- | :--- | :---: | :---: | :--- |
| `DBB0.0` | `PLC_Heartbeat` | `Byte` | PLC -> Twin | Increments 0..255 every 100ms |
| `DBX1.0` | `System_Auto_Mode` | `Bool` | PLC -> Twin | 1 = Machine in Automatic Run |
| `DBX1.1` | `Conveyor_Running` | `Bool` | PLC -> Twin | 1 = Sinamics V20 actively running |
| `DBX1.2` | `Part_At_Camera_PE` | `Bool` | PLC -> Twin | Photoelectric trigger sensor state |
| `DBX1.3` | `Reject_Pusher_Active` | `Bool` | PLC -> Twin | 1 = LXM26 actively executing push |
| `DBD2` | `V20_Actual_RPM` | `Real` | PLC -> Twin | Current conveyor speed in RPM |
| `DBD6` | `V20_Motor_Current_A` | `Real` | PLC -> Twin | Motor current in Amperes |
| `DBD10` | `LXM26_Actual_Pos_mm` | `Real` | PLC -> Twin | Servo pusher position in millimeters |
| `DBD14` | `LXM26_Torque_Pct` | `Real` | PLC -> Twin | Actual motor torque (% of nominal) |
| `DBW18` | `AI_Trigger_Signal` | `Int` | PLC -> PC | 1 = Latch frame, 0 = Idle |
| `DBW20` | `AI_Inspection_Result`| `Int` | PC -> PLC | 0 = Empty, 1 = OK, 2 = NG |
| `DBW22` | `AI_Defect_Class_ID` | `Int` | PC -> PLC | 1:Crazing, 2:Inclusion, 3:Patches, 4:Pitting, 5:Scale, 6:Scratch |
| `DBD24` | `AI_Confidence_Score` | `Real` | PC -> PLC | Detection confidence (0.00 to 1.00) |
| `DBD28` | `Part_Tracking_Encoder`| `DInt` | PLC -> Twin | High-speed counter value for part FIFO |
| `DBD32` | `Total_Inspected_Parts`| `DInt` | PLC -> Twin | Cumulative production counter |
| `DBD36` | `Total_OK_Parts` | `DInt` | PLC -> Twin | Total accepted parts |
| `DBD40` | `Total_NG_Parts` | `DInt` | PLC -> Twin | Total rejected parts |

---

## 4. Hardware Configuration Details

### 4.1 Siemens S7-1200 PLC Configuration (TIA Portal)
1. **Security Settings**:
   - Open CPU Device Configuration > **Protection & Security** > **Connection mechanisms**.
   - Check the option: **"Permit access with PUT/GET communication from remote partner"**.
2. **Data Block Setup**:
   - Add new DB named `DigitalTwin_DB` (`DB10`).
   - In DB Properties > **Attributes**, **uncheck "Optimized block access"**. This assigns fixed memory offsets (`DBB`, `DBW`, `DBD`) required by Snap7.
3. **Part Tracking FIFO Queue**:
   - Implement an array of Structs in S7-1200 (`FIFO[0..15]`). When a part triggers the photoelectric sensor under the camera, push a record: `{ Part_ID, Encoder_Ticks_At_Capture, AI_Result }`.
   - When `Encoder_Current_Ticks >= Encoder_Ticks_At_Capture + Eject_Distance_Ticks`, trigger the LXM26 reject sequence if `AI_Result == 2 (NG)`.

### 4.2 Siemens Sinamics V20 Configuration (Conveyor)
- **Control Interface**: Modbus RTU over RS-485 via S7-1200 communication module **CM 1241 (RS422/485)**.
- **Key Parameters**:
  - `P0700 = 5` (Command source: RS485 / USS / Modbus)
  - `P1000 = 5` (Frequency setpoint: RS485 Modbus)
  - `P2010[0] = 6` (Baud rate: 9600 bps or 19200 bps)
  - `P2014[0] = 1000 ms` (Telegram off-time monitoring)
  - `P2034 = 1` (Modbus slave address)
- **Digital Twin Benefit**: The twin monitors actual conveyor velocity against the setpoint. If the VFD slips or decelerates under load, the virtual part queue automatically adjusts position calculations.

### 4.3 Schneider Electric Lexium 26 (LXM26) Servo Configuration (Reject Pusher)
- **Control Interface**: PTO (Pulse Train Output) from S7-1200 fast outputs `Q0.0` (Pulse) and `Q0.1` (Direction), or Modbus RTU / CANopen.
- **TIA Portal Motion Control**:
  - Add a **Technology Object (TO_PositioningAxis)** in TIA Portal.
  - Use PLCopen standard blocks: `MC_Power` (enable servo), `MC_Reset` (clear faults), `MC_MoveAbsolute` / `MC_MoveRelative` (execute reject stroke).
- **LXM26 Drive Parameters**:
  - `P1-00 = 0` (Position control mode via external pulse input)
  - `P1-01 = 0` (Pulse + Sign pulse format)
  - `P1-44 / P1-45` (Electronic gear ratio numerator/denominator to map motor revolutions to millimeters of pusher stroke)
- **Digital Twin Benefit**: Live tracking of servo arm position prevents mechanical collisions between the reject arm and advancing products.

### 4.4 Siemens KTP400 HMI Integration
- Create a dedicated **"Digital Twin & AI Vision"** screen in WinCC Basic:
  - **Live Yield Gauge**: Visual gauge linked to `Total_OK_Parts / Total_Inspected_Parts`.
  - **Active Conveyor Velocity**: Direct display of `V20_Actual_RPM`.
  - **Camera Status Indicator**: Green circle when Python inference engine is active.
  - **Recent Defect Image Indicator**: Text label displaying last detected defect class (`Crazing`, `Inclusion`, etc.).

---

## 5. Bidirectional Python Bridge (`digital_twin_bridge.py`)

This production-ready Python script bridges the **YOLOv8 AI camera inspection** directly to the **Siemens S7-1200 PLC** via the S7Comm protocol:

```python
import time
import snap7
from snap7.util import get_real, get_dint, get_bool, set_int, set_real

class DigitalTwinBridge:
    def __init__(self, plc_ip="192.168.0.1", rack=0, slot=1, db_number=10):
        self.plc_ip = plc_ip
        self.rack = rack
        self.slot = slot
        self.db = db_number
        self.client = snap7.client.Client()

    def connect(self):
        try:
            self.client.connect(self.plc_ip, self.rack, self.slot)
            print(f"[OK] Connected to S7-1200 PLC at {self.plc_ip}")
            return True
        except Exception as e:
            print(f"[ERROR] PLC connection failed: {e}")
            return False

    def read_telemetry(self):
        # Read first 44 bytes of DB10
        raw = self.client.db_read(self.db, 0, 44)
        return {
            "v20_rpm": get_real(raw, 2),
            "v20_current_a": get_real(raw, 6),
            "lxm26_pos_mm": get_real(raw, 10),
            "lxm26_torque_pct": get_real(raw, 14),
            "part_at_pe": get_bool(raw, 1, 2),
            "total_inspected": get_dint(raw, 32),
            "total_ok": get_dint(raw, 36),
            "total_ng": get_dint(raw, 40)
        }

    def write_ai_result(self, is_ok: bool, defect_class_id: int, confidence: float):
        # Result: 1 = OK, 2 = NG
        verdict = 1 if is_ok else 2
        buf = bytearray(8)
        set_int(buf, 0, verdict)
        set_int(buf, 2, defect_class_id)
        set_real(buf, 4, confidence)
        # Write DB10.DBW20 (Result), DB10.DBW22 (Class), DB10.DBD24 (Confidence)
        self.client.db_write(self.db, 20, buf)

    def close(self):
        self.client.disconnect()
```

---

## 6. Digital Twin Implementation Levels & Software Stack

### Level 1: WebGL / 3D Dashboard Digital Twin (Recommended Starting Point)
- **Stack**: Python (`python-snap7` + FastAPI/WebSockets) + **Three.js** (Frontend 3D viewport).
- **Functionality**:
  - Loads 3D CAD mesh of your conveyor, camera gantry, and Schneider reject arm.
  - As parts travel down the virtual belt, their speed matches the **Sinamics V20** live RPM.
  - When a physical defect is detected by YOLOv8, the corresponding virtual 3D part highlights in **Red** with the defect tag (`Crazing`, `Scratches`, etc.).
  - When the physical part reaches the reject station, the virtual pusher arm extends synchronously with the **Schneider LXM26** position.

### Level 2: Virtual Commissioning with Factory I/O & S7-PLCSIM
- **Stack**: **Factory I/O** (Siemens PLC simulator) + **S7-PLCSIM**.
- **Functionality**:
  - Simulate the conveyor, photo-eyes, and reject diverter in a full physics sandbox before touching live machinery.
  - Test edge cases: What happens if two consecutive parts are defective? Does the reject pusher recover in time?

### Level 3: Enterprise Simulation (Siemens NX MCD + SIMIT)
- **Stack**: **Siemens NX Mechatronics Concept Designer (MCD)** + **SIMIT Unit**.
- **Functionality**:
  - Full hardware-in-the-loop (HIL) testing with exact kinematic mass, friction, and motor power curves.

---

## 7. High-Impact Use Cases & ROI

1. **Zero-Waste Reject Calibration**:
   - In traditional commissioning, tuning the delay between camera image capture and reject pusher firing requires running 50+ defective parts and risking belt jams.
   - The Digital Twin calculates the exact millisecond travel time based on `v20_rpm` and belt length, eliminating physical calibration scrap.
2. **Defect vs. Electrical Correlation (Predictive Quality)**:
   - By charting **Sinamics V20 current** against the frequency of `Scratches` or `RolledInScale`, you can immediately tell if high mechanical belt tension or roller bearing resistance is causing physical surface marks on parts.
3. **Remote Monitoring & Virtual Factory Tour**:
   - Plant managers can inspect live machine yield, belt speed, and visual inspection quality from any tablet or web browser in real time without being on the factory floor.

---

## 8. Summary Checklist for Deployment

- [ ] Check "Permit PUT/GET communication" in S7-1200 CPU Properties.
- [ ] Create non-optimized `DB10` in TIA Portal matching the memory map above.
- [ ] Establish RS-485 Modbus RTU communication between S7-1200 CM1241 and Sinamics V20.
- [ ] Configure Technology Object in TIA Portal for Schneider LXM26 servo PTO outputs.
- [ ] Install `pip install python-snap7` on the AI vision PC.
- [ ] Integrate `DigitalTwinBridge` into `inspect_live.py` to write inspection results directly into `DB10`.
- [ ] Deploy web-based 3D visualization dashboard using Three.js and WebSockets.
