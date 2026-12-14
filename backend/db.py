from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, Float, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session, relationship
from config import Config

Base = declarative_base()

class PrintSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    status = Column(String(50), default="printing", nullable=False)  # printing, paused, finished, aborted
    notes = Column(Text, nullable=True)

    telemetries = relationship("TelemetryRecord", back_populates="session", cascade="all, delete-orphan")
    predictions = relationship("PredictionRecord", back_populates="session", cascade="all, delete-orphan")
    detections = relationship("DetectionRecord", back_populates="session", cascade="all, delete-orphan")
    alerts = relationship("AlertRecord", back_populates="session", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "status": self.status,
            "notes": self.notes
        }

class TelemetryRecord(Base):
    __tablename__ = "telemetry"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    ts = Column(Float, nullable=False)
    nozzle_temp = Column(Float, nullable=False)
    bed_temp = Column(Float, nullable=False)
    flow = Column(Float, nullable=False)
    vibration = Column(Float, nullable=False)
    fault_active = Column(String(50), nullable=True)

    session = relationship("PrintSession", back_populates="telemetries")

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "ts": self.ts,
            "nozzle_temp": round(self.nozzle_temp, 2),
            "bed_temp": round(self.bed_temp, 2),
            "flow": round(self.flow, 2),
            "vibration": round(self.vibration, 3),
            "fault_active": self.fault_active
        }

class PredictionRecord(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    ts = Column(Float, nullable=False)
    overall = Column(Float, nullable=False)
    under = Column(Float, nullable=False)
    warp = Column(Float, nullable=False)
    shift = Column(Float, nullable=False)
    string = Column(Float, nullable=False)
    spag = Column(Float, nullable=False)

    session = relationship("PrintSession", back_populates="predictions")

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "ts": self.ts,
            "overall": round(self.overall, 3),
            "under": round(self.under, 3),
            "warp": round(self.warp, 3),
            "shift": round(self.shift, 3),
            "string": round(self.string, 3),
            "spag": round(self.spag, 3)
        }

class DetectionRecord(Base):
    __tablename__ = "detections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    ts = Column(Float, nullable=False)
    detection_class = Column("class", String(50), nullable=False)
    confidence = Column(Float, nullable=False)
    x1 = Column(Float, nullable=False)
    y1 = Column(Float, nullable=False)
    x2 = Column(Float, nullable=False)
    y2 = Column(Float, nullable=False)

    session = relationship("PrintSession", back_populates="detections")

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "ts": self.ts,
            "class": self.detection_class,
            "confidence": round(self.confidence, 3),
            "bbox": [round(self.x1, 1), round(self.y1, 1), round(self.x2, 1), round(self.y2, 1)]
        }

class AlertRecord(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False, index=True)
    ts = Column(Float, nullable=False)
    defect = Column(String(50), nullable=False)
    level = Column(String(50), nullable=False)  # elevated, high
    kind = Column(String(50), nullable=False)   # early_warning, confirmed
    message = Column(Text, nullable=False)

    session = relationship("PrintSession", back_populates="alerts")

    def to_dict(self):
        return {
            "id": self.id,
            "session_id": self.session_id,
            "ts": self.ts,
            "defect": self.defect,
            "level": self.level,
            "kind": self.kind,
            "message": self.message
        }

# Database engine & session initialization
engine = create_engine(Config.SQLALCHEMY_DATABASE_URI, echo=False)
SessionLocal = scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))

def init_db():
    Base.metadata.create_all(bind=engine)
