
import os
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey,
    Integer, String, create_engine, inspect
)
from sqlalchemy.orm import (
    DeclarativeBase, Mapped, mapped_column, sessionmaker
)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./safety.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    rainfall_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    detection_count: Mapped[int] = mapped_column(Integer, default=0)
    detection_score: Mapped[int] = mapped_column(Integer, default=0)
    combined_score: Mapped[int] = mapped_column(Integer, default=0)
    risk_level: Mapped[str] = mapped_column(String(16))
    compliance_status: Mapped[str] = mapped_column(String(32))
    detections: Mapped[list] = mapped_column(JSON, default=list)
    findings: Mapped[list] = mapped_column(JSON, default=list)
    environmental_findings: Mapped[list] = mapped_column(JSON, default=list)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    image_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="Medium")
    status: Mapped[str] = mapped_column(String(20), default="Unread")
    confidence: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )


# Milestone 2: PPE Event Persistence
class PPEEvent(Base):
    __tablename__ = "ppe_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(
        String(100), unique=True, index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    image_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    zone_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zone_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    ppe_class: Mapped[str] = mapped_column(String(100), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    timestamp: Mapped[str] = mapped_column(String(100))
    requires_human_review: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )


def init_db():
    # Create any new tables, then safely add missing PPE columns to existing databases.
    Base.metadata.create_all(engine)

    inspector = inspect(engine)
    if "ppe_events" in inspector.get_table_names():
        existing_columns = {
            column["name"] for column in inspector.get_columns("ppe_events")
        }
        new_columns = {
            "zone_id": "VARCHAR(100)",
            "zone_name": "VARCHAR(150)",
            "worker_id": "VARCHAR(100)",
        }

        with engine.begin() as connection:
            for column_name, column_type in new_columns.items():
                if column_name not in existing_columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE ppe_events ADD COLUMN {column_name} {column_type}"
                    )


def save_assessment(
    image_id,
    environmental_data,
    detections,
    agent_result,
    compliance_result,
):
    env = environmental_data or {}

    row = Assessment(
        image_id=image_id,
        rainfall_mm=env.get("rainfall_mm"),
        wind_speed_kmh=env.get("wind_speed_kmh"),
        temperature_c=env.get("temperature_c"),
        detection_count=len(detections),
        detection_score=agent_result["risk_analysis"]["risk_score"],
        combined_score=agent_result["combined_risk"]["risk_score"],
        risk_level=agent_result["combined_risk"]["risk_level"],
        compliance_status=compliance_result["status"],
        detections=detections,
        findings=agent_result["risk_analysis"]["findings"],
        environmental_findings=agent_result["environmental_analysis"]["findings"],
    )

    with SessionLocal() as session:
        session.add(row)
        session.commit()


def save_notifications(user_id, image_id, alerts):
    if not alerts:
        return

    with SessionLocal() as session:
        for alert in alerts:
            confidence = float(alert.get("confidence", 0) or 0)

            session.add(Notification(
                user_id=user_id,
                image_id=image_id,
                title="Possible PPE Concern",
                message=str(alert.get("message", "Safety review required")),
                severity="High" if confidence >= 0.70 else "Medium",
                status="Unread",
                confidence=confidence,
            ))

        session.commit()


# Save PPE events generated by the Safety Agent
def save_ppe_events(user_id, image_id, events):
    if not events:
        return

    with SessionLocal() as session:
        for event in events:
            event_id = event.get("event_id")

            if not event_id:
                continue

            existing = session.query(PPEEvent).filter(
                PPEEvent.event_id == event_id
            ).first()

            if existing:
                continue

            record = PPEEvent(
                event_id=event_id,
                user_id=user_id,
                image_id=image_id,
                zone_id=event.get("zone_id"),
                zone_name=event.get("zone_name"),
                worker_id=event.get("worker_id"),
                event_type=str(event.get("event_type", "PPE Violation")),
                ppe_class=str(event.get("class") or event.get("ppe_class") or "Unknown"),
                message=str(event.get("message", "Safety review required")),
                confidence=float(event.get("confidence", 0) or 0),
                timestamp=str(event.get("timestamp", "")),
                requires_human_review=event.get(
                    "requires_human_review", True
                ),
            )

            session.add(record)

        session.commit()


# Fetch saved PPE events for the logged-in user
def list_ppe_events(user_id, limit=100):
    with SessionLocal() as session:
        rows = (
            session.query(PPEEvent)
            .filter(PPEEvent.user_id == user_id)
            .order_by(PPEEvent.created_at.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "id": row.id,
                "event_id": row.event_id,
                "user_id": row.user_id,
                "image_id": row.image_id,
                "zone_id": row.zone_id,
                "zone_name": row.zone_name,
                "worker_id": row.worker_id,
                "event_type": row.event_type,
                "class": row.ppe_class,
                "message": row.message,
                "confidence": row.confidence,
                "timestamp": row.timestamp,
                "requires_human_review": row.requires_human_review,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]


def get_zone_safety_analytics(user_id: int):
    """Aggregate saved PPE events by the image-based zone assigned at detection."""
    with SessionLocal() as session:
        rows = (
            session.query(PPEEvent)
            .filter(PPEEvent.user_id == user_id)
            .all()
        )

        grouped = {}
        for row in rows:
            key = row.zone_id or "unassigned"
            item = grouped.setdefault(key, {
                "zone_id": key,
                "zone_name": row.zone_name or "Unassigned zone",
                "violation_count": 0,
                "images_with_violations": set(),
                "ppe_classes": {},
                "confidence_total": 0.0,
            })
            item["violation_count"] += 1
            item["images_with_violations"].add(row.image_id)
            item["ppe_classes"][row.ppe_class] = (
                item["ppe_classes"].get(row.ppe_class, 0) + 1
            )
            item["confidence_total"] += float(row.confidence or 0)

        zones = []
        for item in grouped.values():
            count = item["violation_count"]
            zones.append({
                "zone_id": item["zone_id"],
                "zone_name": item["zone_name"],
                "violation_count": count,
                "images_with_violations": len(item["images_with_violations"]),
                "ppe_classes": item["ppe_classes"],
                "average_confidence": round(item["confidence_total"] / count, 3),
            })

        zones.sort(key=lambda item: item["violation_count"], reverse=True)
        return {"total_events": len(rows), "zones": zones}


def get_worker_safety_analytics(user_id: int):
    """Aggregate only explicitly supplied worker IDs; never infer identities."""
    with SessionLocal() as session:
        rows = (
            session.query(PPEEvent)
            .filter(PPEEvent.user_id == user_id)
            .all()
        )

        workers = {}
        unassigned_events = 0
        for row in rows:
            if not row.worker_id:
                unassigned_events += 1
                continue

            item = workers.setdefault(row.worker_id, {
                "worker_id": row.worker_id,
                "violation_count": 0,
                "images": set(),
                "ppe_classes": {},
            })
            item["violation_count"] += 1
            item["images"].add(row.image_id)
            item["ppe_classes"][row.ppe_class] = (
                item["ppe_classes"].get(row.ppe_class, 0) + 1
            )

        result = [
            {
                "worker_id": item["worker_id"],
                "violation_count": item["violation_count"],
                "images_with_violations": len(item["images"]),
                "ppe_classes": item["ppe_classes"],
            }
            for item in workers.values()
        ]
        result.sort(key=lambda item: item["violation_count"], reverse=True)

        return {
            "total_events": len(rows),
            "identified_workers": len(result),
            "unassigned_worker_events": unassigned_events,
            "workers": result,
            "note": (
                "Only explicit worker IDs are grouped. Still images do not provide "
                "reliable identity across separate uploads."
            ),
        }


def get_repeated_violation_zones(user_id: int, minimum_events: int = 3, minimum_images: int = 2):
    """Flag zones with repeated observations as review candidates, not proven accident sites."""
    analytics = get_zone_safety_analytics(user_id)
    candidates = []
    for zone in analytics["zones"]:
        if (
            zone["violation_count"] >= minimum_events
            and zone["images_with_violations"] >= minimum_images
        ):
            candidates.append({
                **zone,
                "indicator": "Repeated safety concerns",
                "requires_human_review": True,
            })

    return {
        "candidate_zone_count": len(candidates),
        "zones": candidates,
        "note": (
            "Repeated PPE observations are screening indicators only; they do not "
            "prove that an accident occurred or that a zone is inherently unsafe."
        ),
    }


def list_notifications(user_id):
    with SessionLocal() as session:
        rows = (
            session.query(Notification)
            .filter(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .all()
        )

        return [
            {
                "id": row.id,
                "image_id": row.image_id,
                "title": row.title,
                "message": row.message,
                "severity": row.severity,
                "status": row.status,
                "confidence": row.confidence,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]


def update_notification_status(user_id, notification_id, status):
    with SessionLocal() as session:
        row = session.query(Notification).filter(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        ).first()

        if row is None:
            return False

        row.status = status
        session.commit()
        return True


def _to_dict(row):
    return {
        "image_id": row.image_id,
        "created_at": row.created_at.isoformat(),
        "rainfall_mm": row.rainfall_mm,
        "wind_speed_kmh": row.wind_speed_kmh,
        "temperature_c": row.temperature_c,
        "detection_count": row.detection_count,
        "detection_score": row.detection_score,
        "combined_score": row.combined_score,
        "risk_level": row.risk_level,
        "compliance_status": row.compliance_status,
        "findings": row.findings,
        "environmental_findings": row.environmental_findings,
    }


def list_assessments(limit=50):
    with SessionLocal() as session:
        rows = (
            session.query(Assessment)
            .order_by(Assessment.created_at.desc())
            .limit(limit)
            .all()
        )
        return [_to_dict(row) for row in rows]


from pwdlib import PasswordHash

password_hash = PasswordHash.recommended()


def get_user_by_email(email: str):
    with SessionLocal() as session:
        return session.query(User).filter(
            User.email == email.lower().strip()
        ).first()


def create_user(name: str, email: str, password: str, role: str = "user"):
    normalized_email = email.lower().strip()

    with SessionLocal() as session:
        existing = session.query(User).filter(
            User.email == normalized_email
        ).first()

        if existing:
            raise ValueError("An account with this email already exists.")

        user = User(
            name=name.strip(),
            email=normalized_email,
            password_hash=password_hash.hash(password),
            role=role,
        )
        session.add(user)
        session.commit()
        session.refresh(user)

        return {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        }


def verify_user_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def ensure_admin_account():
    with SessionLocal() as session:
        admin = session.query(User).filter(User.email == "admin").first()

        if admin is None:
            admin = User(
                name="Admin",
                email="admin",
                password_hash=password_hash.hash("admin@123"),
                role="admin",
                is_active=True,
            )
            session.add(admin)
            session.commit()
