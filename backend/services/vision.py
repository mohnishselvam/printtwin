import os
import cv2
import time
import threading
import numpy as np
from config import Config

class VisionService:
    CLASS_MAP = {
        "under": "under_extrusion",
        "warp": "warping",
        "shift": "layer_shift",
        "string": "stringing",
        "spag": "spaghetti"
    }

    def __init__(self, config=Config):
        self.config = config
        self.lock = threading.Lock()
        self.model = None
        self.has_weights = False
        self.demo_mode = True
        self.latest_detections = []
        self.latest_frame_jpeg = None
        self.running = False
        self.cap = None
        self.synthetic_frame_tick = 0

        self._load_yolo_model()

    def _load_yolo_model(self):
        """Loads YOLO weights if available."""
        if os.path.exists(self.config.YOLO_WEIGHTS_PATH):
            try:
                from ultralytics import YOLO
                self.model = YOLO(self.config.YOLO_WEIGHTS_PATH)
                self.has_weights = True
                self.demo_mode = False
                print(f"[VisionService] Loaded custom YOLO weights from {self.config.YOLO_WEIGHTS_PATH}")
            except Exception as e:
                print(f"[VisionService] Could not load YOLO weights ({e}). Falling back to demo mode.")
                self.has_weights = False
                self.demo_mode = True
        else:
            print("[VisionService] No custom YOLO weights found. Using demo mode.")
            self.has_weights = False
            self.demo_mode = True

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._capture_and_infer_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def _init_capture(self):
        source = self.config.VIDEO_SOURCE
        try:
            if str(source).isdigit():
                self.cap = cv2.VideoCapture(int(source))
            else:
                self.cap = cv2.VideoCapture(source)
            if not self.cap.isOpened():
                self.cap = None
        except Exception:
            self.cap = None

    def _generate_synthetic_printer_frame(self, active_fault, severity, layer):
        """
        Creates an illustrative real-time synthetic 3D printer chamber frame
        when no physical webcam is plugged in.
        """
        if getattr(self, "print_status", "") == "printing":
            self.synthetic_frame_tick += 1
        h, w = 360, 480
        frame = np.full((h, w, 3), 24, dtype=np.uint8)

        # Draw printer chamber walls and bed
        cv2.rectangle(frame, (40, 40), (440, 320), (40, 42, 48), -1)
        cv2.rectangle(frame, (40, 40), (440, 320), (80, 85, 95), 2)

        # Heated bed plate
        cv2.rectangle(frame, (100, 270), (380, 290), (60, 65, 75), -1)
        cv2.line(frame, (100, 270), (380, 270), (0, 160, 255), 2)

        # Vertical Gantry rails
        cv2.rectangle(frame, (80, 50), (100, 270), (70, 75, 85), -1)
        cv2.rectangle(frame, (380, 50), (400, 270), (70, 75, 85), -1)

        # Horizontal gantry bar and nozzle carriage (moves with layer)
        gantry_y = int(260 - (layer * 7.5))
        gantry_y = max(70, min(260, gantry_y))
        cv2.rectangle(frame, (70, gantry_y - 8), (410, gantry_y + 8), (110, 115, 125), -1)

        # Moving nozzle carriage (oscillates slightly across bed)
        nozzle_x = int(240 + 70 * np.sin(self.synthetic_frame_tick * 0.25))
        cv2.rectangle(frame, (nozzle_x - 18, gantry_y - 12), (nozzle_x + 18, gantry_y + 12), (180, 185, 195), -1)
        # Hotend tip
        cv2.line(frame, (nozzle_x, gantry_y + 12), (nozzle_x, gantry_y + 24), (220, 200, 60), 3)

        # Printed workpiece on the bed
        part_height = int(layer * 6.5)
        part_top = 270 - part_height
        offset_x = 0
        if active_fault == "shift" and severity > 0.3:
            offset_x = int(18 * severity)

        cv2.rectangle(frame, (200 + offset_x, part_top), (280 + offset_x, 270), (50, 180, 150), -1)
        cv2.rectangle(frame, (200 + offset_x, part_top), (280 + offset_x, 270), (100, 220, 190), 2)

        # Render defect visual artifacts in synthetic view
        if active_fault == "warp" and severity > 0.3:
            # Lifted corner
            pts = np.array([[200, 270], [215, 270 - int(15 * severity)], [230, 270]], np.int32)
            cv2.fillPoly(frame, [pts], (24, 24, 24))
            cv2.line(frame, (200, 270 - int(15 * severity)), (230, 270), (0, 80, 255), 2)
        elif active_fault == "string" and severity > 0.3:
            # Thin strands
            for i in range(4):
                sy = part_top + 5 + i * 8
                cv2.line(frame, (170, sy), (200 + offset_x, sy + 3), (200, 220, 240), 1)
        elif active_fault == "spag" and severity > 0.3:
            # Tangled chaotic curves
            for _ in range(int(8 * severity)):
                px = np.random.randint(180, 310)
                py = np.random.randint(part_top - 20, 270)
                cv2.circle(frame, (px, py), 6, (0, 165, 255), 2)

        # Watermark / Camera Status Overlay
        cv2.putText(frame, "CHAMBER 01", (15, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 180), 1)
        cv2.putText(frame, f"LAYER {layer} / {self.config.TOTAL_LAYERS}", (15, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 230, 180), 1)

        return frame

    def _capture_and_infer_loop(self):
        """Continuous camera grab & YOLO / demo detection inference loop."""
        if self.config.VIDEO_SOURCE:
            self._init_capture()
        target_delay = 1.0 / self.config.VISION_FPS

        while self.running:
            start_time = time.time()
            frame = None

            if self.cap is not None and self.cap.isOpened():
                ret, captured = self.cap.read()
                if ret and captured is not None:
                    frame = captured
                else:
                    self.cap = None

            # Twin context reference for synthetic/demo fallback
            active_fault = getattr(self, "current_fault", None)
            severity = getattr(self, "current_severity", 0.0)
            layer = getattr(self, "current_layer", 1)

            if self.cap is None and active_fault == "sensor_camera_spaghetti":
                active_fault, severity = "spag", 1.0
            if frame is None:
                frame = self._generate_synthetic_printer_frame(active_fault, severity, layer)

            if self.cap is None and active_fault == "sensor_camera_occlusion":
                frame = cv2.GaussianBlur(frame, (71, 71), 22)
            h, w = frame.shape[:2]
            detections = []

            if self.has_weights and self.model is not None:
                try:
                    results = self.model.predict(source=frame, conf=self.config.YOLO_CONF_THRESHOLD, verbose=False)
                    if results and len(results) > 0:
                        r = results[0]
                        for box in r.boxes:
                            cls_id = int(box.cls[0])
                            cls_name = self.model.names.get(cls_id, f"class_{cls_id}")
                            conf = float(box.conf[0])
                            xyxy = box.xyxy[0].cpu().numpy().tolist()
                            detections.append({
                                "class": cls_name,
                                "confidence": round(conf, 3),
                                "bbox": [round(c, 1) for c in xyxy]
                            })
                except Exception as e:
                    print(f"[VisionService] Inference error: {e}")

            # Fallback to prototype demo detections when running without custom weights
            if self.demo_mode and self.cap is None:
                if active_fault in self.CLASS_MAP and severity >= 0.5:
                    cls_name = self.CLASS_MAP[active_fault]
                    # Dynamic bbox positioned over affected area
                    if active_fault == "warp":
                        bbox = [185.0, 240.0, 240.0, 280.0]
                    elif active_fault == "shift":
                        bbox = [190.0, 160.0, 310.0, 250.0]
                    elif active_fault == "string":
                        bbox = [160.0, 140.0, 230.0, 220.0]
                    elif active_fault == "spag":
                        bbox = [170.0, 130.0, 320.0, 275.0]
                    else:  # under
                        bbox = [200.0, 180.0, 280.0, 250.0]

                    conf = min(0.96, 0.50 + (severity - 0.5) * 0.9)
                    detections.append({
                        "class": cls_name,
                        "confidence": round(conf, 3),
                        "bbox": bbox
                    })

            # Draw bounding boxes and tags on frame
            for d in detections:
                box = [int(v) for v in d["bbox"]]
                cls = d["class"]
                conf = d["confidence"]
                color = (0, 0, 240) if conf > 0.75 else (0, 165, 255)
                cv2.rectangle(frame, (box[0], box[1]), (box[2], box[3]), color, 2)
                label = f"{cls} {int(conf * 100)}%"
                cv2.putText(frame, label, (box[0], max(18, box[1] - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            # Badge for demo detections (Section 7: "Show a visible Demo detections badge")
            if self.demo_mode:
                cv2.rectangle(frame, (w - 180, 10), (w - 10, 35), (20, 20, 20), -1)
                cv2.rectangle(frame, (w - 180, 10), (w - 10, 35), (0, 165, 255), 1)
                cv2.putText(frame, "DEMO DETECTIONS", (w - 172, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 255), 1)

            # Encode annotated frame as JPEG
            ret, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if ret:
                with self.lock:
                    self.latest_frame_jpeg = buf.tobytes()
                    self.latest_detections = detections

            elapsed = time.time() - start_time
            time.sleep(max(0.01, target_delay - elapsed))

    def update_twin_context(self, fault, severity, layer):
        """Pass active simulation context for demo detection alignment."""
        self.current_fault = fault
        self.current_severity = severity
        self.current_layer = layer

    def get_latest_state(self):
        with self.lock:
            return {
                "detections": list(self.latest_detections),
                "demo_detections": self.demo_mode
            }

    def generate_mjpeg_stream(self):
        """Generator yielding MJPEG frames for /api/video."""
        while self.running:
            with self.lock:
                frame_data = self.latest_frame_jpeg
            if frame_data is not None:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + frame_data + b"\r\n")
            time.sleep(1.0 / self.config.VISION_FPS)
