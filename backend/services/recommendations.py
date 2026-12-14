class RecommendationEngine:
    RECOMMENDATION_TEMPLATES = {
        "under": {
            "elevated": "Flow dropping slightly below target. Consider increasing nozzle temperature +3 °C or checking filament path for friction.",
            "high": "Severe under-extrusion detected! Raise nozzle temperature 5–10 °C, check for a partial nozzle clog, and reduce print speed by 15%."
        },
        "warp": {
            "elevated": "Bed surface cooling detected. Clean heated bed and ensure enclosure is closed against air drafts.",
            "high": "Critical warping risk! Increase bed temperature +5–10 °C, inspect corner bed adhesion, and apply bed adhesive or brim."
        },
        "shift": {
            "elevated": "Gantry vibration anomaly. Check X/Y timing belt tension and reduce jerk/acceleration speeds.",
            "high": "Severe mechanical shock/layer shift imminent! Inspect stepper motor drivers, tighten loose pulleys, and lower travel acceleration."
        },
        "string": {
            "elevated": "Nozzle temperature higher than nominal. Increase retraction distance by 0.5 mm and lower print speed.",
            "high": "High stringing risk! Lower nozzle temperature by 5–10 °C, verify retraction settings, and enable coasting/wipe."
        },
        "spag": {
            "elevated": "Unstable flow and erratic vibration detected. Verify first layer bonding before print continues.",
            "high": "Critical spaghetti failure likely! Part may have lost bed adhesion. Pause print immediately to prevent filament blob on hotend."
        }
    }

    @classmethod
    def generate(cls, per_defect_risks, min_threshold=0.35):
        """
        Generates prioritized recommendations for defects whose risk meets or exceeds min_threshold.
        """
        recs = []
        for defect, risk in sorted(per_defect_risks.items(), key=lambda x: x[1], reverse=True):
            if risk >= min_threshold:
                level_key = "high" if risk >= 0.50 else "elevated"
                text = cls.RECOMMENDATION_TEMPLATES.get(defect, {}).get(level_key, "Inspect printer parameters.")
                recs.append({
                    "defect": defect,
                    "risk": round(risk, 2),
                    "text": text
                })
        return recs
