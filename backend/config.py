import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:
    # App
    HOST = os.getenv("PRINTTWIN_HOST", "127.0.0.1")
    PORT = int(os.getenv("PRINTTWIN_PORT", "5000"))
    DEBUG = os.getenv("PRINTTWIN_DEBUG", "False").lower() in ("true", "1")
    CORS_ORIGINS = os.getenv("PRINTTWIN_CORS_ORIGINS", "*")

    # Database
    DB_PATH = os.getenv("PRINTTWIN_DB_PATH", str(BASE_DIR / "printtwin.db"))
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DB_PATH}"

    # Telemetry Simulator settings
    TICK_INTERVAL_SEC = float(os.getenv("PRINTTWIN_TICK_INTERVAL", "0.5"))  # 500ms
    TELEMETRY_WINDOW_SIZE = int(os.getenv("PRINTTWIN_WINDOW_SIZE", "60"))

    # Baselines
    NOZZLE_TEMP_NORMAL = 210.0
    NOZZLE_TEMP_STD = 1.5
    BED_TEMP_NORMAL = 60.0
    BED_TEMP_STD = 0.6
    FLOW_NORMAL = 100.0
    FLOW_STD = 2.0
    VIBRATION_MIN = 0.20
    VIBRATION_MAX = 0.28

    # Fault Dynamics
    FAULT_RAMP_STEP = 0.04
    FAULT_DECAY_STEP = 0.06

    # Risk Scoring Windows and Thresholds
    RISK_WINDOW_SHORT = 10
    RISK_WINDOW_LONG = 30
    RISK_WINDOW_VIBRATION = 6

    RISK_ELEVATED_THRESHOLD = 0.35
    RISK_HIGH_THRESHOLD = 0.65
    ALERT_TRIGGER_THRESHOLD = 0.50
    ALERT_REARM_THRESHOLD = 0.25

    # Sensor States
    SENSOR_WARN_THRESHOLD = 0.35
    SENSOR_ALARM_THRESHOLD = 0.50

    # ML Risk Model
    PREDICTION_HORIZON_SEC = float(os.getenv("PRINTTWIN_HORIZON_SEC", "20.0"))
    SEVERITY_THRESHOLD_FOR_LABEL = 0.60
    ML_MODEL_PATH = os.getenv("PRINTTWIN_ML_MODEL", str(BASE_DIR / "ml" / "models" / "risk_model.joblib"))
    METRICS_PATH = os.getenv("PRINTTWIN_METRICS_PATH", str(BASE_DIR / "ml" / "models" / "metrics.json"))

    # Computer Vision (YOLO)
    VIDEO_SOURCE = os.getenv("PRINTTWIN_VIDEO_SOURCE", "")  # '0' for webcam or path to file
    YOLO_WEIGHTS_PATH = os.getenv("PRINTTWIN_YOLO_WEIGHTS", str(BASE_DIR / "vision" / "weights" / "best.pt"))
    YOLO_CONF_THRESHOLD = float(os.getenv("PRINTTWIN_YOLO_CONF", "0.50"))
    VISION_FPS = int(os.getenv("PRINTTWIN_VISION_FPS", "8"))

    # Print Session Simulation
    TOTAL_LAYERS = int(os.getenv("PRINTTWIN_TOTAL_LAYERS", "24"))
    TICKS_PER_LAYER = int(os.getenv("PRINTTWIN_TICKS_PER_LAYER", "15"))  # ~7.5s per layer, total ~3min print
    DB_BATCH_FLUSH_INTERVAL_SEC = 5.0

    # Auto-Pause on High-Risk Defect Detection
    AUTO_PAUSE_ON_HIGH_RISK = os.getenv("PRINTTWIN_AUTO_PAUSE", "True").lower() in ("true", "1")
    AUTO_PAUSE_RISK_THRESHOLD = float(os.getenv("PRINTTWIN_AUTO_PAUSE_THRESHOLD", "0.65"))  # must be HIGH level
