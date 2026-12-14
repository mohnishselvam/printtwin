import os
import json
import time
import threading
from flask import send_from_directory, Flask, Response, jsonify, request
from pathlib import Path
from config import Config
from db import init_db, SessionLocal, PrintSession, TelemetryRecord, AlertRecord
from services.telemetry_sim import TelemetrySimulator
from services.risk_engine import RiskEngine
from services.vision import VisionService
from services.twin_state import TwinStateManager

def create_app():
    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    app = Flask(__name__, static_folder=str(dist / "assets"))
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

    @app.get("/")
    def index():
        return send_from_directory(dist, "index.html")

    # Initialize DB tables
    init_db()

    # Core singletons
    simulator = TelemetrySimulator(Config)
    risk_engine = RiskEngine(Config)
    vision_service = VisionService(Config)
    twin_state = TwinStateManager(simulator, risk_engine, vision_service, Config)

    # Start vision worker
    vision_service.start()

    # Background tick thread for 2 Hz simulation loop
    latest = twin_state.tick()

    def background_ticker():
        nonlocal latest
        while True:
            try:
                latest = twin_state.tick()
            except Exception as e:
                twin_state.fail_safe_pause()
                latest = {"error": "Monitoring interrupted"}
                print(f"[Ticker] Error: {e}")
            time.sleep(Config.TICK_INTERVAL_SEC)

    ticker_thread = threading.Thread(target=background_ticker, daemon=True)
    ticker_thread.start()

    # SENSOR DEFECT CATALOG (Detailed reference for the Sensor Lab / Defect Demo page)
    SENSOR_DEFECT_CATALOG = [
        {
            "sensor_id": "nozzle",
            "name": "Nozzle Thermistor & Hotend Assembly",
            "type": "NTC 100K 3950 Beta Thermistor / PT1000 RTD",
            "mount_location": "Directly seated in hotend heater block near copper nozzle",
            "normal_range": "205°C - 215°C (PLA baseline: 210°C)",
            "impacted_defects": ["under", "string"],
            "defect_modes": [
                {
                    "id": "sensor_nozzle_runaway",
                    "title": "Thermal Runaway / MOSFET Short (Overheating)",
                    "severity_impact": "Extreme Stringing, Polymer Degradation, Hotend Charring",
                    "telemetry_signature": "Nozzle temp spikes > 245°C, high positive slope",
                    "root_cause": "Mainboard heater MOSFET failure stuck ON, PID tuning runaway, or uncalibrated high duty cycle.",
                    "countermeasure": "Emergency heater kill, inspect MOSFET driver on controller, verify PID calibration."
                },
                {
                    "id": "sensor_nozzle_clog",
                    "title": "Heater Cartridge Failure / Cold Clog",
                    "severity_impact": "Severe Under-extrusion, Filament Grinding, Nozzle Jam",
                    "telemetry_signature": "Nozzle temp drops to < 185°C while commanded 210°C, flow plummets",
                    "root_cause": "Broken heater cartridge wire, loose terminal block, or ceramic element fracture.",
                    "countermeasure": "Replace heater cartridge, perform atomic cold pull, check wiring harness continuity."
                },
                {
                    "id": "sensor_nozzle_open",
                    "title": "Thermistor Disconnect / Open-Circuit",
                    "severity_impact": "MINTEMP Trigger, Print Abort, Thermal Shock",
                    "telemetry_signature": "Instant drop to ambient room temperature or erratic 0°C readings with extreme noise",
                    "root_cause": "Thermistor wire sheared near hotend flex point or pulled out of heater block clamping screw.",
                    "countermeasure": "Immediately shut down hotend, inspect delicate glass bead insulation, replace cartridge thermistor."
                },
                {
                    "id": "sensor_nozzle_drift",
                    "title": "Thermistor Calibration Drift / Poor Thermal Contact",
                    "severity_impact": "Gradual Under-extrusion and Layer Delamination",
                    "telemetry_signature": "Steady offset of -15°C from actual molten polymer temperature",
                    "root_cause": "Degraded thermal paste/boron nitride in thermistor cartridge bore or loose retention screw.",
                    "countermeasure": "Re-seat thermistor with high-temp boron nitride paste, verify temperature with external thermocouple."
                }
            ]
        },
        {
            "sensor_id": "bed",
            "name": "Heated Bed Thermistor & Surface Sensor",
            "type": "Epoxy Encapsulated NTC 100K Thermistor",
            "mount_location": "Adhered to underside center/corner of aluminum heated bed",
            "normal_range": "58°C - 62°C (PLA baseline: 60°C)",
            "impacted_defects": ["warp"],
            "defect_modes": [
                {
                    "id": "sensor_bed_failure",
                    "title": "Bed Heater Element Open / Solid State Relay Dropout",
                    "severity_impact": "Critical Bed Warping, Complete Adhesion Loss, Part Detachment",
                    "telemetry_signature": "Continuous exponential decay from 60°C towards room temp (25°C)",
                    "root_cause": "Fatigued silicone heater wiring harness or failed solid-state relay/MOSFET.",
                    "countermeasure": "Stop print before nozzle drags detached part, re-solder bed flex cables, inspect SSR LED."
                },
                {
                    "id": "sensor_bed_shock",
                    "title": "Draft Cooling / Thermal Shock",
                    "severity_impact": "Corner Warping, Bottom Layer Curling, Dimensional Distortion",
                    "telemetry_signature": "Bed temp oscillation 50°C - 55°C with fluctuating gradient",
                    "root_cause": "External room draft, air conditioner vent, or open enclosure door during early layers.",
                    "countermeasure": "Close enclosure door, shield printer from cross-ventilation, add wide brim."
                },
                {
                    "id": "sensor_bed_short",
                    "title": "Bed Thermistor Signal Short-Circuit",
                    "severity_impact": "MAXTEMP Sensor Fault, False Thermal Shutdown",
                    "telemetry_signature": "Bed reading snaps to max ADC ceiling (> 120°C) instantaneously",
                    "root_cause": "Insulation worn through against bed metal spring or frame bracket.",
                    "countermeasure": "Re-insulate bed thermistor leads with Kapton tape and silicone sleeve."
                }
            ]
        },
        {
            "sensor_id": "flow",
            "name": "Filament Flow & Optical Extruder Motion Sensor",
            "type": "Optical Rotary Encoder / Dual-Bearing Motion Sensor",
            "mount_location": "Directly before filament extruder intake / spool feed guide",
            "normal_range": "96% - 104% (Nominal: 100%)",
            "impacted_defects": ["under", "spag"],
            "defect_modes": [
                {
                    "id": "sensor_flow_jam",
                    "title": "Severe Nozzle Jam / Heat Creep Clog",
                    "severity_impact": "Total Under-extrusion, Air Printing, Motor Grinding",
                    "telemetry_signature": "Flow drops to < 10% while extruder motor continues advancing",
                    "root_cause": "Heatsink cooling fan failure causing filament to soften prematurely in heatbreak.",
                    "countermeasure": "Pause print, clear heatbreak jam, inspect heatsink 30mm/40mm cooling fan RPM."
                },
                {
                    "id": "sensor_flow_runout",
                    "title": "Filament Runout / Spool Depletion",
                    "severity_impact": "Print Halts mid-layer, Ghost Printing",
                    "telemetry_signature": "Flow abruptly falls to 0% with optical pulse detection lost",
                    "root_cause": "Spool empty, snapped brittle PLA filament before extruder inlet.",
                    "countermeasure": "Trigger automated pause, load new spool, purge 50mm filament, resume."
                },
                {
                    "id": "sensor_flow_slip",
                    "title": "Extruder Drive Gear Slippage / Filament Grinding",
                    "severity_impact": "Gappy Perimeters, Weak Infill, Intermittent Under-extrusion",
                    "telemetry_signature": "Flow drops to 60-70% with high variance and variance spikes",
                    "root_cause": "Extruder idler tension too loose, or drive gear teeth filled with plastic dust.",
                    "countermeasure": "Tighten extruder tension thumb screw, clean drive gear teeth with brass brush."
                }
            ]
        },
        {
            "sensor_id": "vibration",
            "name": "Gantry Accelerometer & Vibration Sensor",
            "type": "ADXL345 3-Axis Digital Accelerometer (SPI/I2C)",
            "mount_location": "Mounted on X/Y Gantry Toolhead Carriage",
            "normal_range": "0.20g - 0.28g",
            "impacted_defects": ["shift", "spag"],
            "defect_modes": [
                {
                    "id": "sensor_vibe_slip",
                    "title": "X/Y Timing Belt Slip / Stepper Motor Stall",
                    "severity_impact": "Permanent Layer Shifting, Complete Geometric Failure",
                    "telemetry_signature": "Sudden shock impulse > 1.2g followed by elevated erratic jitter",
                    "root_cause": "Loose belt tension, loose drive pulley grub screw, or excessive travel acceleration.",
                    "countermeasure": "Verify belt tension frequency (e.g. 110Hz on Gates belts), tighten pulley grub screws on motor flats."
                },
                {
                    "id": "sensor_vibe_resonance",
                    "title": "Mechanical Resonance / Loose Gantry Bearing Play",
                    "severity_impact": "Severe Ghosting, Ringing Patterns, Reduced Surface Accuracy",
                    "telemetry_signature": "Sustained high-frequency baseline vibration (0.5g - 0.75g)",
                    "root_cause": "Worn linear bearings, loose V-slot eccentric nuts, or uncalibrated input shaping.",
                    "countermeasure": "Calibrate resonance frequencies (Klipper Input Shaper / Marlin S-Curve), adjust eccentric nuts."
                },
                {
                    "id": "sensor_vibe_crash",
                    "title": "Nozzle Collision / Infill Grid Head Crash",
                    "severity_impact": "Dislodged Printhead, Motor Step Skipping, Bed Scratch",
                    "telemetry_signature": "Extreme deceleration spike > 2.0g on toolhead accelerometer",
                    "root_cause": "Curled overhang lifting into nozzle path, infill line crossings in Grid infill.",
                    "countermeasure": "Switch from Grid to Gyroid infill (non-crossing), enable 0.4mm Z-hop on retraction."
                }
            ]
        },
        {
            "sensor_id": "camera",
            "name": "Optical Machine Vision Sensor (Camera)",
            "type": "1080p Wide-Angle RGB Optical Sensor + YOLO Object Detector",
            "mount_location": "Chamber Corner / Toolhead-Mounted Macro Camera",
            "normal_range": "30 FPS, Detection Confidence > 0.80",
            "impacted_defects": ["warp", "shift", "string", "spag", "under"],
            "defect_modes": [
                {
                    "id": "sensor_camera_spaghetti",
                    "title": "Spaghetti Failure Optical Detection",
                    "severity_impact": "Catastrophic bird-nest filament explosion",
                    "telemetry_signature": "YOLO confidence > 0.85 for 'spaghetti' class with multi-region bounding boxes",
                    "root_cause": "Bed adhesion failure allows nozzle to extrude in free air while gantry traverses.",
                    "countermeasure": "Immediate print pause via twin manager; notify operator before hotend encasement."
                },
                {
                    "id": "sensor_camera_occlusion",
                    "title": "Camera Lens Contamination / Fogging / Lighting Drop",
                    "severity_impact": "Reduced Vision Reliability, Missed Visual Confirmations",
                    "telemetry_signature": "Zero bounding box detections despite elevated telemetry risk",
                    "root_cause": "Vaporized plastic condensation on camera lens or LED chamber light failure.",
                    "countermeasure": "Wipe lens with isopropyl alcohol, inspect chamber auxiliary LED strip."
                }
            ]
        }
    ]

    # --- API Routes ---

    @app.route("/api/health", methods=["GET"])
    def health():
        metrics = {}
        if os.path.exists(Config.METRICS_PATH):
            try:
                with open(Config.METRICS_PATH, "r") as f:
                    metrics = json.load(f)
            except Exception:
                pass

        return jsonify({
            "status": "healthy",
            "services": {
                "telemetry_simulator": "running",
                "risk_engine": "ready",
                "vision_service": "running"
            },
            "camera_active": vision_service.cap is not None,
            "yolo_weights_loaded": vision_service.has_weights,
            "demo_detections_active": vision_service.demo_mode,
            "ml_model_loaded": risk_engine.has_ml_model,
            "metrics": metrics
        })

    @app.route("/api/state", methods=["GET"])
    def get_state():
        state = latest
        return jsonify(state)

    @app.route("/api/stream", methods=["GET"])
    def stream_state():
        """Server-Sent Events (SSE) pushing full twin state every 500 ms."""
        def event_stream():
            while True:
                try:
                    state = latest
                    payload = json.dumps(state)
                    yield f"data: {payload}\n\n"
                except Exception as e:
                    twin_state.fail_safe_pause()
                    print(f"[Stream] Error: {e}")
                    yield f"data: {json.dumps({'error': str(e)})}\n\n"
                time.sleep(Config.TICK_INTERVAL_SEC)

        response = Response(event_stream(), mimetype="text/event-stream")
        response.headers["Cache-Control"] = "no-cache"
        response.headers["X-Accel-Buffering"] = "no"
        return response

    @app.route("/api/video", methods=["GET"])
    def video_stream():
        """MJPEG video stream of camera frames annotated with YOLO bounding boxes."""
        return Response(
            vision_service.generate_mjpeg_stream(),
            mimetype="multipart/x-mixed-replace; boundary=frame"
        )

    @app.route("/api/simulate/start", methods=["POST"])
    def simulate_start():
        twin_state.resume()
        return jsonify({"status": simulator.status})

    @app.route("/api/simulate/pause", methods=["POST"])
    def simulate_pause():
        simulator.pause()
        return jsonify({"status": simulator.status})

    @app.route("/api/simulate/reset", methods=["POST"])
    def simulate_reset():
        twin_state.reset()
        return jsonify({"status": simulator.status, "message": "Simulation reset successfully"})

    @app.route("/api/simulate/fault", methods=["POST"])
    def simulate_fault():
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict) or "type" not in data:
            return jsonify(error="Expected a fault type"), 400
        fault_type = data.get("type")
        if fault_type is not None and fault_type not in tuple(TwinStateManager.DEFECT_NAME_MAP):
            return jsonify(error="Unknown fault"), 400
        simulator.set_fault(fault_type)
        return jsonify({
            "fault_active": simulator.fault_active,
            "severity": simulator.severity
        })

    @app.route("/api/simulate/sensor_defect", methods=["POST"])
    def simulate_sensor_defect():
        """Allows injecting specific sensor-level defect modes for the Sensor Lab page."""
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict) or "defect_id" not in data:
            return jsonify(error="Expected a sensor scenario"), 400
        defect_id = data.get("defect_id")
        if defect_id is not None and not any(
            mode["id"] == defect_id for sensor in SENSOR_DEFECT_CATALOG for mode in sensor["defect_modes"]
        ):
            return jsonify(error="Unknown sensor scenario"), 400
        simulator.set_sensor_defect(defect_id)
        return jsonify({
            "sensor_defect": defect_id,
            "fault_active": simulator.fault_active,
            "severity": simulator.severity
        })

    @app.route("/api/sensors/catalog", methods=["GET"])
    def get_sensors_catalog():
        """Returns the full catalog of sensors and all possible defect modes."""
        return jsonify(SENSOR_DEFECT_CATALOG)

    @app.route("/api/telemetry", methods=["GET"])
    def get_telemetry():
        limit = max(1, min(300, request.args.get("limit", 300, type=int)))
        history = simulator.get_history(limit=limit)
        return jsonify(history)

    @app.route("/api/alerts", methods=["GET"])
    def get_alerts():
        limit = max(1, min(200, request.args.get("limit", 50, type=int)))
        alerts = twin_state.get_alerts(limit=limit)
        return jsonify(alerts)

    @app.route("/api/detect", methods=["POST"])
    def detect_image():
        if "image" not in request.files:
            return jsonify({"error": "No image uploaded"}), 400
        file = request.files["image"]
        import numpy as np
        import cv2
        image_bytes = file.read()
        if not image_bytes:
            return jsonify(error="Empty image"), 400
        nparr = np.frombuffer(image_bytes, np.uint8)
        try:
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        except cv2.error:
            return jsonify(error="Invalid image"), 400
        if img is None:
            return jsonify({"error": "Invalid image"}), 400

        detections = []
        if vision_service.has_weights and vision_service.model is not None:
            results = vision_service.model.predict(source=img, conf=Config.YOLO_CONF_THRESHOLD, verbose=False)
            if results and len(results) > 0:
                r = results[0]
                for box in r.boxes:
                    cls_id = int(box.cls[0])
                    cls_name = vision_service.model.names.get(cls_id, f"class_{cls_id}")
                    conf = float(box.conf[0])
                    xyxy = box.xyxy[0].cpu().numpy().tolist()
                    detections.append({
                        "class": cls_name,
                        "confidence": round(conf, 3),
                        "bbox": [round(c, 1) for c in xyxy]
                    })
        else:
            return jsonify(error="Image detection requires YOLO weights", demo_mode=True), 503

        return jsonify({
            "detections": detections,
            "demo_mode": vision_service.demo_mode
        })

    @app.route("/api/sessions", methods=["GET"])
    def get_sessions():
        db = SessionLocal()
        sessions = db.query(PrintSession).order_by(PrintSession.id.desc()).limit(20).all()
        result = [s.to_dict() for s in sessions]
        db.close()
        return jsonify(result)

    @app.route("/api/model/metrics", methods=["GET"])
    def get_model_metrics():
        if os.path.exists(Config.METRICS_PATH):
            try:
                with open(Config.METRICS_PATH, "r") as f:
                    metrics = json.load(f)
                return jsonify(metrics)
            except Exception as e:
                return jsonify({"error": str(e)}), 500
        return jsonify({
            "status": "not_trained",
            "message": "Model not trained yet. Run ml/train_risk_model.py."
        })

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False)
