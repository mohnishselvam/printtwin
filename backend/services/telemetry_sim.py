import time
import random
import threading
from collections import deque
from config import Config

class TelemetrySimulator:
    def __init__(self, config=Config):
        self.config = config
        self.lock = threading.Lock()

        # Session state
        self.status = "printing"  # printing, paused, finished
        self.layer = 1
        self.layer_total = config.TOTAL_LAYERS
        self.layer_tick_count = 0
        self.progress = 0.0

        # Fault injection state
        self.fault_active = None      # 'under', 'warp', 'shift', 'string', 'spag' or custom sensor defect
        self.target_fault = None      # Fault queued or active
        self.severity = 0.0           # 0.0 to 1.0 ramped
        self.custom_sensor_fault = None  # Specific defect mode for sensor lab

        # Rolling histories (last 60 samples)
        self.history = deque(maxlen=config.TELEMETRY_WINDOW_SIZE)

        # Current telemetry sample
        self.current_sample = {
            "nozzle_temp": config.NOZZLE_TEMP_NORMAL,
            "bed_temp": config.BED_TEMP_NORMAL,
            "flow": config.FLOW_NORMAL,
            "vibration": (config.VIBRATION_MIN + config.VIBRATION_MAX) / 2.0,
            "ts": time.time(),
            "fault_active": None,
            "severity": 0.0
        }

        # Seed history with normal baseline samples so formulas have data immediately
        for _ in range(config.TELEMETRY_WINDOW_SIZE):
            self._generate_baseline_sample()

    def _generate_baseline_sample(self):
        nt = random.gauss(self.config.NOZZLE_TEMP_NORMAL, self.config.NOZZLE_TEMP_STD)
        bt = random.gauss(self.config.BED_TEMP_NORMAL, self.config.BED_TEMP_STD)
        fl = random.gauss(self.config.FLOW_NORMAL, self.config.FLOW_STD)
        vb = random.uniform(self.config.VIBRATION_MIN, self.config.VIBRATION_MAX)
        sample = {
            "nozzle_temp": round(nt, 2),
            "bed_temp": round(bt, 2),
            "flow": round(fl, 2),
            "vibration": round(vb, 4),
            "ts": time.time(),
            "fault_active": None,
            "severity": 0.0
        }
        self.history.append(sample)
        self.current_sample = sample
        return sample

    def set_fault(self, fault_type):
        """Set or clear active fault ('under', 'warp', 'shift', 'string', 'spag', or None)."""
        with self.lock:
            if fault_type is None or fault_type == "none" or fault_type == "":
                self.target_fault = None
            else:
                self.target_fault = fault_type
                self.fault_active = fault_type

    def set_sensor_defect(self, sensor_defect_id):
        """Set granular sensor defect for the sensor lab demo, or None to clear."""
        with self.lock:
            self.custom_sensor_fault = sensor_defect_id
            if sensor_defect_id is None:
                self.target_fault = None
            else:
                self.target_fault = sensor_defect_id
                self.fault_active = sensor_defect_id

    def tick(self):
        """Advance simulation by 1 tick (500 ms)."""
        with self.lock:
            if self.status != "printing":
                return self.current_sample

            # Update severity with ramp/decay
            if self.target_fault is not None:
                self.fault_active = self.target_fault
                self.severity = min(1.0, self.severity + self.config.FAULT_RAMP_STEP)
            else:
                if self.severity > 0.0:
                    self.severity = max(0.0, self.severity - self.config.FAULT_DECAY_STEP)
                    if self.severity == 0.0:
                        self.fault_active = None
                else:
                    self.fault_active = None

            sev = self.severity
            fault = self.fault_active

            # Baseline normal generation
            nt = random.gauss(self.config.NOZZLE_TEMP_NORMAL, self.config.NOZZLE_TEMP_STD)
            bt = random.gauss(self.config.BED_TEMP_NORMAL, self.config.BED_TEMP_STD)
            fl = random.gauss(self.config.FLOW_NORMAL, self.config.FLOW_STD)
            vb = random.uniform(self.config.VIBRATION_MIN, self.config.VIBRATION_MAX)

            # Apply standard fault injection effects
            if fault == "under":
                fl -= 30.0 * sev
                nt -= 8.0 * sev
            elif fault == "warp":
                bt -= 12.0 * sev
                vb += 0.05 * sev
            elif fault == "shift":
                vb += 1.2 * sev * (0.5 + random.random())
            elif fault == "string":
                nt += 16.0 * sev
                fl += 6.0 * sev
            elif fault == "spag":
                noise = random.gauss(0.0, 0.5)
                fl -= (15.0 * sev + noise * 30.0 * sev)
                vb += 0.6 * sev * random.random()
                nt -= 4.0 * sev

            # Granular Sensor Defect Scenarios (for the dedicated Sensor Defect Demo)
            elif fault == "sensor_nozzle_runaway":
                nt += 45.0 * sev + random.gauss(0.0, 2.0)
            elif fault == "sensor_nozzle_clog":
                nt -= 25.0 * sev
                fl -= 50.0 * sev
            elif fault == "sensor_nozzle_open":
                # Detached sensor reads freezing/zero or noisy chaos
                nt = max(18.0, 210.0 - (190.0 * sev) + random.gauss(0.0, 10.0 * sev))
            elif fault == "sensor_nozzle_drift":
                nt += 12.0 * sev
            elif fault == "sensor_bed_failure":
                bt -= 35.0 * sev
            elif fault == "sensor_bed_shock":
                bt -= 15.0 * sev + random.gauss(0.0, 2.0)
            elif fault == "sensor_bed_short":
                bt = max(0.0, 60.0 - 55.0 * sev)
            elif fault == "sensor_flow_jam":
                fl = max(0.0, 100.0 - 95.0 * sev)
            elif fault == "sensor_flow_runout":
                fl = max(0.0, 100.0 - 100.0 * sev)
            elif fault == "sensor_flow_slip":
                fl -= 35.0 * sev + random.gauss(0.0, 8.0 * sev)
            elif fault == "sensor_vibe_slip":
                vb += 1.5 * sev * (0.8 + random.random())
            elif fault == "sensor_vibe_resonance":
                vb += 0.45 * sev + 0.1 * random.random()
            elif fault == "sensor_vibe_crash":
                vb += 2.5 * sev

            # Floor values to realistic boundaries
            sample = {
                "nozzle_temp": round(max(0.0, nt), 2),
                "bed_temp": round(max(0.0, bt), 2),
                "flow": round(max(0.0, fl), 2),
                "vibration": round(max(0.05, vb), 4),
                "ts": time.time(),
                "fault_active": fault,
                "severity": round(sev, 3)
            }

            self.history.append(sample)
            self.current_sample = sample

            # Advance layer progress
            self.layer_tick_count += 1
            if self.layer_tick_count >= self.config.TICKS_PER_LAYER:
                self.layer_tick_count = 0
                if self.layer < self.layer_total:
                    self.layer += 1
                else:
                    self.status = "finished"
                    self.layer_tick_count = self.config.TICKS_PER_LAYER

            self.progress = round(min(1.0, (self.layer - 1 + (self.layer_tick_count / self.config.TICKS_PER_LAYER)) / self.layer_total), 3)

            return sample

    def reset(self):
        """Reset print progress and fault states."""
        with self.lock:
            self.status = "printing"
            self.layer = 1
            self.layer_tick_count = 0
            self.progress = 0.0
            self.fault_active = None
            self.target_fault = None
            self.severity = 0.0
            self.custom_sensor_fault = None
            self.history.clear()
            for _ in range(self.config.TELEMETRY_WINDOW_SIZE):
                self._generate_baseline_sample()

    def pause(self):
        with self.lock:
            if self.status == "printing":
                self.status = "paused"

    def recover(self):
        with self.lock:
            self.target_fault = self.fault_active = self.custom_sensor_fault = None
            self.severity = 0.0
            self.history.clear()
            for _ in range(self.config.TELEMETRY_WINDOW_SIZE):
                self._generate_baseline_sample()
            self.status = "printing"

    def resume(self):
        with self.lock:
            if self.status == "paused":
                self.status = "printing"

    def get_history(self, limit=60):
        with self.lock:
            items = list(self.history)
            return items[-limit:]
