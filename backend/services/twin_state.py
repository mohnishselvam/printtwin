from datetime import datetime
import time
import threading
from collections import deque
from config import Config
from db import SessionLocal, PrintSession, TelemetryRecord, PredictionRecord, AlertRecord, DetectionRecord
from services.recommendations import RecommendationEngine

class TwinStateManager:
    DEFECT_NAME_MAP = {
        "under": "Under-extrusion",
        "warp": "Warping",
        "shift": "Layer shifting",
        "string": "Stringing",
        "spag": "Spaghetti failure"
    }

    YOLO_CLASS_TO_DEFECT = {
        "under_extrusion": "under",
        "warping": "warp",
        "layer_shift": "shift",
        "stringing": "string",
        "spaghetti": "spag"
    }

    def __init__(self, simulator, risk_engine, vision_service, config=Config):
        self.simulator = simulator
        self.risk_engine = risk_engine
        self.vision = vision_service
        self.config = config
        self.lock = threading.Lock()

        # Active session ID in database
        self.session_id = None
        self._init_session()

        # Alert hysteresis state tracking: defect_key -> bool (is_armed)
        # When armed=True, risk > 0.5 triggers an alert and sets armed=False.
        # When risk drops < 0.25, armed becomes True again.
        self.alert_armed = {
            "under": True,
            "warp": True,
            "shift": True,
            "string": True,
            "spag": True
        }
        self.escalated = set()
        self.alerts_history = deque(maxlen=200)

        # Auto-pause tracking
        self.auto_paused_reason = None   # e.g. {"defect": "spag", "risk": 0.82, "name": "Spaghetti failure"}
        self.last_risk = None

        # Batch write queues
        self.batch_telemetry = []
        self.batch_predictions = []
        self.batch_detections = []
        self.batch_alerts = []
        self.last_db_flush_time = time.time()

    def _init_session(self):
        try:
            db = SessionLocal()
            session = PrintSession(status="printing", notes="Digital Twin Active Session")
            db.add(session)
            db.commit()
            db.refresh(session)
            self.session_id = session.id
            db.close()
        except Exception as e:
            print(f"[TwinStateManager] DB session init error: {e}")
            raise

    def compute_sensor_states(self, per_defect_risks):
        """
        Derives states for the 4 physical sensors based on Section 10:
        - Nozzle thermistor: max(under, string)
        - Bed thermistor: warp
        - Filament flow sensor: max(under, spag)
        - Vibration sensor: max(shift, spag)
        """
        nozzle_risk = max(per_defect_risks.get("under", 0.0), per_defect_risks.get("string", 0.0))
        bed_risk = per_defect_risks.get("warp", 0.0)
        flow_risk = max(per_defect_risks.get("under", 0.0), per_defect_risks.get("spag", 0.0))
        vibe_risk = max(per_defect_risks.get("shift", 0.0), per_defect_risks.get("spag", 0.0))

        sensors = [
            {"id": "nozzle", "name": "Nozzle thermistor", "risk": round(nozzle_risk, 2)},
            {"id": "bed", "name": "Bed thermistor", "risk": round(bed_risk, 2)},
            {"id": "flow", "name": "Filament flow sensor", "risk": round(flow_risk, 2)},
            {"id": "vibration", "name": "Vibration sensor", "risk": round(vibe_risk, 2)}
        ]

        for s in sensors:
            r = s["risk"]
            if r > self.config.SENSOR_ALARM_THRESHOLD:
                s["state"] = "alarm"
            elif r >= self.config.SENSOR_WARN_THRESHOLD:
                s["state"] = "warn"
            else:
                s["state"] = "ok"

        return sensors

    def evaluate_alerts(self, per_defect_risks, detections):
        """
        Raises alerts according to Section 6.4:
        - Risk > 0.5 raises an alert if armed. Disarms until risk < 0.25.
        - Kind is 'early_warning' if YOLO hasn't detected it, 'confirmed' if it has.
        """
        detected_defects = set()
        for d in detections:
            if self.vision.demo_mode:
                continue
            if d["confidence"] >= self.config.YOLO_CONF_THRESHOLD:
                cls_name = d["class"]
                defect_key = self.YOLO_CLASS_TO_DEFECT.get(cls_name)
                if defect_key:
                    detected_defects.add(defect_key)

        new_alerts = []
        for defect, risk in per_defect_risks.items():
            # Check re-arm
            if risk < self.config.ALERT_REARM_THRESHOLD:
                self.alert_armed[defect] = True

                self.escalated.discard(defect)

            high = risk >= self.config.AUTO_PAUSE_RISK_THRESHOLD
            if high and defect not in self.escalated:
                self.alert_armed[defect] = True
                self.escalated.add(defect)
            # Trigger condition
            if risk >= self.config.ALERT_TRIGGER_THRESHOLD and self.alert_armed.get(defect, True):
                self.alert_armed[defect] = False
                level = "high" if risk >= self.config.RISK_HIGH_THRESHOLD else "elevated"
                is_detected = defect in detected_defects
                kind = "confirmed" if is_detected else "early_warning"
                defect_title = self.DEFECT_NAME_MAP.get(defect, defect.title())

                if kind == "early_warning":
                    msg = f"Telemetry trend signals {defect_title} risk ({int(risk * 100)}%). No camera confirmation."
                else:
                    msg = f"Camera matches {defect_title}. Telemetry risk {int(risk * 100)}%."

                alert = {
                    "id": len(self.alerts_history) + 1,
                    "session_id": self.session_id,
                    "ts": time.time(),
                    "defect": defect,
                    "level": level,
                    "kind": kind,
                    "message": msg
                }
                self.alerts_history.appendleft(alert)
                new_alerts.append(alert)
                self.batch_alerts.append(alert)

                # ── Auto-pause on HIGH-risk defect ──────────────────────────
                if (high
                        and self.config.AUTO_PAUSE_ON_HIGH_RISK
                        and self.simulator.status == "printing"):
                    self.simulator.pause()
                    self.auto_paused_reason = {
                        "defect":   defect,
                        "name":     defect_title,
                        "risk":     round(risk, 2),
                        "message":  msg,
                        "kind":     kind,
                        "ts":       time.time()
                    }
                    print(f"[AUTO-PAUSE] Print paused — {defect_title} risk {int(risk*100)}%")

        return new_alerts

    def tick(self):
        """
        Executes one twin update cycle:
        1. Simulator tick
        2. Update vision context
        3. Risk engine evaluation
        4. Sensor state calculation
        5. Alert triggers
        6. Recommendation synthesis
        7. Batch persistence
        """
        with self.lock:
            # 1. Telemetry
            advancing = self.simulator.status == "printing"
            telemetry_sample = self.simulator.tick()
            self.vision.print_status = self.simulator.status
            history = self.simulator.history

            # 2. Vision sync
            self.vision.update_twin_context(
                fault=self.simulator.fault_active,
                severity=self.simulator.severity,
                layer=self.simulator.layer
            )
            vision_state = self.vision.get_latest_state()
            detections = vision_state.get("detections", [])
            demo_detections = vision_state.get("demo_detections", False)

            # 3. Risk scoring
            if advancing or self.last_risk is None:
                self.last_risk = self.risk_engine.evaluate(history)
            risk_data = self.last_risk

            # 4. Sensor states
            sensors = self.compute_sensor_states(risk_data["per_defect"])

            # 5. Alerts
            new_alerts = self.evaluate_alerts(risk_data["per_defect"], detections) if advancing else []

            # 6. Recommendations
            recommendations = RecommendationEngine.generate(risk_data["per_defect"])

            # Clear auto_paused_reason when print has been manually resumed
            if self.auto_paused_reason and self.simulator.status == "printing":
                self.auto_paused_reason = None

            # State assembly (Section 8 twin state schema)
            state = {
                "sample_time": telemetry_sample["ts"],
                "camera_active": self.vision.cap is not None,
                "target_fault": self.simulator.target_fault,
                "alerts": list(self.alerts_history)[:30],
                "session_id": self.session_id,
                "status": self.simulator.status,
                "layer": self.simulator.layer,
                "layer_total": self.simulator.layer_total,
                "progress": self.simulator.progress,
                "fault_active": self.simulator.fault_active,
                "severity": self.simulator.severity,
                "demo_detections": demo_detections,
                "auto_paused_reason": self.auto_paused_reason,   # None or {defect,name,risk,message,...}
                "telemetry": {
                    "nozzle_temp": telemetry_sample["nozzle_temp"],
                    "bed_temp": telemetry_sample["bed_temp"],
                    "flow": telemetry_sample["flow"],
                    "vibration": telemetry_sample["vibration"]
                },
                "risk": {
                    "overall": risk_data["overall"],
                    "level": risk_data["level"],
                    "per_defect": risk_data["per_defect"],
                    "used_ml": risk_data.get("used_ml", False)
                },
                "detections": detections,
                "sensors": sensors,
                "recommendations": recommendations,
                "alerts_new": new_alerts
            }

            if not advancing:
                if self.batch_telemetry:
                    self._flush_db_batches()
                return state
            # Queue for DB batch write
            self.batch_telemetry.append(telemetry_sample)
            self.batch_predictions.append({
                "ts": telemetry_sample["ts"],
                "overall": risk_data["overall"],
                "under": risk_data["per_defect"]["under"],
                "warp": risk_data["per_defect"]["warp"],
                "shift": risk_data["per_defect"]["shift"],
                "string": risk_data["per_defect"]["string"],
                "spag": risk_data["per_defect"]["spag"]
            })
            for d in detections:
                self.batch_detections.append({
                    "ts": telemetry_sample["ts"],
                    "class": d["class"],
                    "confidence": d["confidence"],
                    "bbox": d["bbox"]
                })

            if time.time() - self.last_db_flush_time > self.config.DB_BATCH_FLUSH_INTERVAL_SEC:
                self._flush_db_batches()

            return state

    def _flush_db_batches(self, closing=False):
        try:
            db = SessionLocal()
            session = db.get(PrintSession, self.session_id)
            session.status = self.simulator.status
            if closing and session.status != "finished":
                session.status = "aborted"
            if closing or session.status == "finished":
                session.ended_at = session.ended_at or datetime.utcnow()
            for t in self.batch_telemetry:
                db.add(TelemetryRecord(
                    session_id=self.session_id,
                    ts=t["ts"],
                    nozzle_temp=t["nozzle_temp"],
                    bed_temp=t["bed_temp"],
                    flow=t["flow"],
                    vibration=t["vibration"],
                    fault_active=t["fault_active"]
                ))
            for p in self.batch_predictions:
                db.add(PredictionRecord(
                    session_id=self.session_id,
                    ts=p["ts"],
                    overall=p["overall"],
                    under=p["under"],
                    warp=p["warp"],
                    shift=p["shift"],
                    string=p["string"],
                    spag=p["spag"]
                ))
            for a in self.batch_alerts:
                db.add(AlertRecord(
                    session_id=self.session_id,
                    ts=a["ts"],
                    defect=a["defect"],
                    level=a["level"],
                    kind=a["kind"],
                    message=a["message"]
                ))
            for d in self.batch_detections:
                box = d["bbox"]
                db.add(DetectionRecord(
                    session_id=self.session_id,
                    ts=d["ts"],
                    detection_class=d["class"],
                    confidence=d["confidence"],
                    x1=box[0], y1=box[1], x2=box[2], y2=box[3]
                ))
            db.commit()
            db.close()
            self.batch_telemetry.clear()
            self.batch_predictions.clear()
            self.batch_alerts.clear()
            self.batch_detections.clear()
            self.last_db_flush_time = time.time()
        except Exception as e:
            SessionLocal.remove()
            raise RuntimeError("Could not persist session") from e

    def resume(self):
        with self.lock:
            if self.auto_paused_reason:
                self.simulator.recover()
                self.risk_engine.reset()
                self.auto_paused_reason = None
                self.escalated.clear()
                self.alert_armed = dict.fromkeys(self.alert_armed, True)
            else:
                self.simulator.resume()

    def reset(self):
        with self.lock:
            self._flush_db_batches(closing=True)
            self.last_risk = None
            self.escalated.clear()
            self.simulator.reset()
            self.risk_engine.reset()
            for k in self.alert_armed:
                self.alert_armed[k] = True
            self.alerts_history.clear()
            self.auto_paused_reason = None
            self._init_session()

    def fail_safe_pause(self):
        with self.lock:
            if self.simulator.status == "printing":
                self.simulator.pause()
                self.auto_paused_reason = {
                    "defect": "error",
                    "name": "Print paused after a system error",
                    "risk": 1.0,
                    "message": "Twin monitoring encountered an error. The print was paused to prevent further damage.",
                    "kind": "system_error",
                    "ts": time.time()
                }

    def get_alerts(self, limit=50):
        with self.lock:
            return list(self.alerts_history)[:limit]
