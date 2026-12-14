import os
import math
import numpy as np
import joblib
from config import Config

class RiskEngine:
    def __init__(self, config=Config):
        self.config = config
        self.ml_model = None
        self.has_ml_model = False
        self.previous_risks = {
            "under": 0.0,
            "warp": 0.0,
            "shift": 0.0,
            "string": 0.0,
            "spag": 0.0
        }
        self.load_ml_model()

    def load_ml_model(self):
        """Attempts to load pre-trained ML risk model if available."""
        if os.path.exists(self.config.ML_MODEL_PATH):
            try:
                self.ml_model = joblib.load(self.config.ML_MODEL_PATH)
                self.has_ml_model = True
                print(f"[RiskEngine] Loaded ML risk model from {self.config.ML_MODEL_PATH}")
            except Exception as e:
                print(f"[RiskEngine] Failed loading ML model: {e}. Using rule-based fallback.")
                self.has_ml_model = False
        else:
            self.has_ml_model = False

    def extract_features(self, history):
        """
        Extracts rolling window features:
        mean, std, min, max, slope over last 10 and 30 samples,
        plus difference from baseline values.
        """
        if len(history) < self.config.RISK_WINDOW_SHORT:
            return None

        # Convert history list of dicts to arrays
        window_30 = list(history)[-min(len(history), self.config.RISK_WINDOW_LONG):]
        window_10 = window_30[-self.config.RISK_WINDOW_SHORT:]

        channels = ["nozzle_temp", "bed_temp", "flow", "vibration"]
        features = []

        for ch in channels:
            vals_10 = np.array([s[ch] for s in window_10], dtype=float)
            vals_30 = np.array([s[ch] for s in window_30], dtype=float)

            mean_10, std_10, min_10, max_10 = np.mean(vals_10), np.std(vals_10), np.min(vals_10), np.max(vals_10)
            mean_30, std_30, min_30, max_30 = np.mean(vals_30), np.std(vals_30), np.min(vals_30), np.max(vals_30)
            # Slope over 10 and 30
            slope_10 = float((vals_10[-1] - vals_10[0]) / (len(vals_10) - 1)) if len(vals_10) > 1 else 0.0
            slope_30 = float((vals_30[-1] - vals_30[0]) / (len(vals_30) - 1)) if len(vals_30) > 1 else 0.0

            # Difference from baseline normal
            baseline = getattr(self.config, f"{ch.upper()}_NORMAL", (self.config.VIBRATION_MIN + self.config.VIBRATION_MAX) / 2.0)
            diff_from_normal = mean_10 - baseline

            features.extend([
                mean_10, std_10, min_10, max_10, slope_10,
                mean_30, std_30, min_30, max_30, slope_30,
                diff_from_normal
            ])

        return np.array(features, dtype=float).reshape(1, -1)

    def compute_rule_risks(self, history):
        """
        Section 6.3 Rule-based risk (baseline and fallback)
        Calculated on last 10 samples (avg, std), clamped 0 to 1:
        under  = (100 - avg(flow))/22 * 0.7 + (210 - avg(nozzle_temp))/20 * 0.5
        warp   = (60 - avg(bed_temp)) / 9
        shift  = (max(vibration over last 6) - 0.45) / 1.0
        string = (avg(nozzle_temp) - 210) / 12
        spag   = std(flow)/14 * 0.7 + avg(vibration)/1.2 * 0.5 - 0.1
        """
        items = list(history)
        if len(items) == 0:
            return {k: 0.0 for k in self.previous_risks}

        window_10 = items[-min(len(items), self.config.RISK_WINDOW_SHORT):]
        window_6 = items[-min(len(items), self.config.RISK_WINDOW_VIBRATION):]

        flows = [s["flow"] for s in window_10]
        nozzles = [s["nozzle_temp"] for s in window_10]
        beds = [s["bed_temp"] for s in window_10]
        vibes_10 = [s["vibration"] for s in window_10]
        vibes_6 = [s["vibration"] for s in window_6]

        avg_flow = np.mean(flows)
        std_flow = np.std(flows) if len(flows) > 1 else 0.0
        avg_nozzle = np.mean(nozzles)
        avg_bed = np.mean(beds)
        avg_vibe = np.mean(vibes_10)
        max_vibe_6 = np.max(vibes_6)

        raw_under = ((100.0 - avg_flow) / 22.0) * 0.7 + ((210.0 - avg_nozzle) / 20.0) * 0.5
        raw_warp = (60.0 - avg_bed) / 9.0
        raw_shift = (max_vibe_6 - 0.45) / 1.0
        raw_string = (avg_nozzle - 210.0) / 12.0
        raw_spag = (std_flow / 14.0) * 0.7 + (avg_vibe / 1.2) * 0.5 - 0.1

        raw_risks = {
            "under": max(0.0, min(1.0, float(raw_under))),
            "warp": max(0.0, min(1.0, float(raw_warp))),
            "shift": max(0.0, min(1.0, float(raw_shift))),
            "string": max(0.0, min(1.0, float(raw_string))),
            "spag": max(0.0, min(1.0, float(raw_spag)))
        }

        # Check for direct custom sensor fault mappings from active fault
        current_sample = items[-1]
        active_fault = current_sample.get("fault_active")
        if active_fault:
            if "nozzle" in active_fault:
                if "runaway" in active_fault:
                    raw_risks["string"] = max(raw_risks["string"], 0.85)
                elif "drift" in active_fault or "clog" in active_fault or "open" in active_fault:
                    raw_risks["under"] = max(raw_risks["under"], 0.90)
            elif active_fault == "sensor_camera_spaghetti":
                raw_risks["spag"] = 0.95
            elif "bed" in active_fault:
                raw_risks["warp"] = max(raw_risks["warp"], 0.88)
            elif "flow" in active_fault:
                raw_risks["under"] = max(raw_risks["under"], 0.92)
                raw_risks["spag"] = max(raw_risks["spag"], 0.65)
            elif "vibe" in active_fault:
                raw_risks["shift"] = max(raw_risks["shift"], 0.95)

        return raw_risks

    def evaluate(self, history):
        """
        Evaluates risk either using ML model or fallback rules,
        applies smoothing: risk = 0.6 * previous + 0.4 * new,
        computes overall risk: 1 - product(1 - risk_i),
        determines risk level.
        """
        new_risks = None
        used_ml = False

        if self.has_ml_model and self.ml_model is not None:
            try:
                features = self.extract_features(history)
                if features is not None:
                    # Model outputs probability per defect
                    probs = None if isinstance(self.ml_model, dict) else self.ml_model.predict_proba(features)
                    # If multi-output classifier, probs is list of arrays per defect
                    # else if dictionary of models
                    defect_keys = ["under", "warp", "shift", "string", "spag"]
                    if isinstance(probs, list) and len(probs) == 5:
                        new_risks = {}
                        for i, k in enumerate(defect_keys):
                            p = probs[i]
                            val = p[0][1] if p.shape[1] > 1 else p[0][0]
                            new_risks[k] = max(0.0, min(1.0, float(val)))
                        used_ml = True
                    elif isinstance(self.ml_model, dict):
                        new_risks = {}
                        for k in defect_keys:
                            if k in self.ml_model:
                                p = self.ml_model[k].predict_proba(features)[0]
                                new_risks[k] = max(0.0, min(1.0, float(p[1] if len(p) > 1 else p[0])))
                        used_ml = True
            except Exception as e:
                print(f"Model prediction failed: {e}")
                new_risks = None
                used_ml = False

        if new_risks is None:
            new_risks = self.compute_rule_risks(history)

        if used_ml:
            # Supplement the classifiers with the simulator's out-of-range rules.
            rules = self.compute_rule_risks(history)
            new_risks = {key: max(rules[key], new_risks.get(key, 0)) for key in rules}

        # Smooth each: risk = 0.6 * previous + 0.4 * new
        smoothed_risks = {}
        for k, new_val in new_risks.items():
            prev = self.previous_risks.get(k, 0.0)
            smoothed = 0.6 * prev + 0.4 * new_val
            smoothed_risks[k] = round(max(0.0, min(1.0, smoothed)), 3)
            self.previous_risks[k] = smoothed_risks[k]

        # Overall risk: 1 - product(1 - risk_i)
        prod = 1.0
        for val in smoothed_risks.values():
            prod *= (1.0 - val)
        overall_risk = round(max(0.0, min(1.0, 1.0 - prod)), 3)

        # Risk level determination
        if overall_risk < self.config.RISK_ELEVATED_THRESHOLD:
            level = "low"
        elif overall_risk < self.config.RISK_HIGH_THRESHOLD:
            level = "elevated"
        else:
            level = "high"

        return {
            "overall": overall_risk,
            "level": level,
            "per_defect": smoothed_risks,
            "used_ml": used_ml
        }

    def reset(self):
        self.previous_risks = {
            "under": 0.0,
            "warp": 0.0,
            "shift": 0.0,
            "string": 0.0,
            "spag": 0.0
        }
