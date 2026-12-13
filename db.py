import os
from collections.abc import Mapping
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey,
    Integer, String, Text, UniqueConstraint, create_engine, inspect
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


class InsuranceIncident(Base):
    __tablename__ = "insurance_incidents"
    __table_args__ = (UniqueConstraint("user_id", "image_id", name="uq_insurance_incident_user_image"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    image_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    worker_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    incident_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    incident_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    injury_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    injury_severity: Mapped[str | None] = mapped_column(String(50), nullable=True)
    repair_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    medical_expenses: Mapped[float | None] = mapped_column(Float, nullable=True)
    interruption_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    third_party_liability: Mapped[float | None] = mapped_column(Float, nullable=True)
    other_expenses: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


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


# Milestone 3: Compliance Evidence & Audit Trail
class ComplianceAudit(Base):
    __tablename__ = "compliance_audits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    audit_id: Mapped[str] = mapped_column(
        String(100), unique=True, index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    image_id: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False
    )
    check_id: Mapped[str] = mapped_column(String(100), nullable=False)
    policy_title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="Not Assessed", nullable=False
    )
    evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reviewer_decision: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )
    reviewer_remarks: Mapped[str | None] = mapped_column(
        String(1000), nullable=True
    )
    reviewer_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class InspectorSiteAssignment(Base):
    __tablename__ = "inspector_site_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inspector_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    site_name: Mapped[str] = mapped_column(String(150), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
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


def _insurance_incident_to_dict(row):
    if row is None:
        return None
    return {
        "image_id": row.image_id,
        "worker_name": row.worker_name,
        "worker_id": row.worker_id,
        "incident_type": row.incident_type,
        "incident_date": row.incident_date,
        "location": row.location,
        "description": row.description,
        "injury_type": row.injury_type,
        "injury_severity": row.injury_severity,
        "repair_cost": row.repair_cost,
        "medical_expenses": row.medical_expenses,
        "interruption_loss": row.interruption_loss,
        "third_party_liability": row.third_party_liability,
        "other_expenses": row.other_expenses,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_insurance_incident(user_id, image_id):
    with SessionLocal() as session:
        row = session.query(InsuranceIncident).filter(
            InsuranceIncident.user_id == user_id,
            InsuranceIncident.image_id == image_id,
        ).first()
        return _insurance_incident_to_dict(row)


def save_insurance_incident(user_id, image_id, values):
    allowed = {
        "worker_name", "worker_id", "incident_type", "incident_date",
        "location", "description", "injury_type", "injury_severity",
        "repair_cost", "medical_expenses", "interruption_loss",
        "third_party_liability", "other_expenses",
    }
    clean_values = {key: values.get(key) for key in allowed}
    with SessionLocal() as session:
        row = session.query(InsuranceIncident).filter(
            InsuranceIncident.user_id == user_id,
            InsuranceIncident.image_id == image_id,
        ).first()
        if row is None:
            row = InsuranceIncident(user_id=user_id, image_id=image_id)
            session.add(row)
        for key, value in clean_values.items():
            setattr(row, key, value)
        row.updated_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(row)
        return _insurance_incident_to_dict(row)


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


# ---------------- Milestone 3: Compliance Audit Functions ----------------

def save_compliance_audits(user_id, image_id, checklist_results):
    """Persist checklist results and their supporting detection evidence."""
    if not isinstance(checklist_results, list):
        raise ValueError("checklist_results must be a list")

    records = []
    with SessionLocal() as session:
        try:
            for item in checklist_results:
                if not isinstance(item, Mapping):
                    raise ValueError("Each checklist result must be a dictionary")

                check_id = item.get("check_id")
                title = item.get("title")
                status = item.get("status", "Not Assessed")
                evidence = item.get("evidence", [])

                if not isinstance(check_id, str) or not check_id.strip():
                    raise ValueError("Every checklist result needs a check_id")
                if not isinstance(title, str) or not title.strip():
                    raise ValueError("Every checklist result needs a title")
                if not isinstance(status, str) or not status.strip():
                    raise ValueError("Checklist status must be non-empty text")
                if not isinstance(evidence, list):
                    raise ValueError("Evidence must be a list")

                record = ComplianceAudit(
                    audit_id=str(uuid4()),
                    user_id=user_id,
                    image_id=image_id,
                    check_id=check_id.strip(),
                    policy_title=title.strip(),
                    status=status.strip(),
                    evidence=evidence,
                )
                session.add(record)
                records.append(record)

            session.commit()
            return [
                {
                    "audit_id": record.audit_id,
                    "check_id": record.check_id,
                    "status": record.status,
                }
                for record in records
            ]
        except Exception:
            session.rollback()
            raise


def list_compliance_audits(user_id, limit=100, image_id=None):
    """Return compliance audit records belonging to one user."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")

    with SessionLocal() as session:
        query = session.query(ComplianceAudit).filter(
            ComplianceAudit.user_id == user_id
        )
        if image_id is not None:
            if not isinstance(image_id, str) or not image_id.strip():
                raise ValueError("image_id must be non-empty text when supplied")
            query = query.filter(ComplianceAudit.image_id == image_id.strip())

        rows = (
            query
            .order_by(ComplianceAudit.created_at.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                "audit_id": row.audit_id,
                "image_id": row.image_id,
                "check_id": row.check_id,
                "policy_title": row.policy_title,
                "status": row.status,
                "evidence": row.evidence,
                "reviewer_decision": row.reviewer_decision,
                "reviewer_remarks": row.reviewer_remarks,
                "reviewer_user_id": row.reviewer_user_id,
                "created_at": row.created_at.isoformat(),
                "reviewed_at": (
                    row.reviewed_at.isoformat() if row.reviewed_at else None
                ),
            }
            for row in rows
        ]


def review_compliance_audit(
    user_id, audit_id, decision, remarks=None, reviewer_user_id=None
):
    """Save a human review decision for an audit owned by user_id."""
    allowed_decisions = {
        "confirmed_violation",
        "not_a_violation",
        "needs_more_evidence",
    }
    if decision not in allowed_decisions:
        raise ValueError(
            "decision must be confirmed_violation, not_a_violation, "
            "or needs_more_evidence"
        )
    if remarks is not None and not isinstance(remarks, str):
        raise ValueError("remarks must be text or None")

    with SessionLocal() as session:
        row = (
            session.query(ComplianceAudit)
            .filter(
                ComplianceAudit.audit_id == audit_id,
                ComplianceAudit.user_id == user_id,
            )
            .first()
        )
        if row is None:
            return False

        row.reviewer_decision = decision
        row.reviewer_remarks = remarks.strip() if remarks else None
        row.reviewer_user_id = reviewer_user_id
        row.reviewed_at = datetime.now(timezone.utc)
        session.commit()
        return True


def list_inspectors():
    with SessionLocal() as session:
        users = (
            session.query(User)
            .filter(User.role == "inspector")
            .order_by(User.name)
            .all()
        )
        result = []
        for user in users:
            sites = [
                row.site_name
                for row in session.query(InspectorSiteAssignment)
                .filter(InspectorSiteAssignment.inspector_id == user.id)
                .all()
            ]
            result.append({
                "id": user.id,
                "name": user.name,
                "email": user.email,
                "role": user.role,
                "sites": sites,
                "is_active": user.is_active,
            })
        return result


def set_inspector_status(inspector_id: int, is_active: bool):
    with SessionLocal() as session:
        user = (
            session.query(User)
            .filter(User.id == inspector_id, User.role == "inspector")
            .first()
        )
        if user is None:
            return None

        user.is_active = bool(is_active)
        session.commit()
        session.refresh(user)

        sites = [
            row.site_name
            for row in session.query(InspectorSiteAssignment)
            .filter(InspectorSiteAssignment.inspector_id == user.id)
            .all()
        ]
        return {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "sites": sites,
            "is_active": user.is_active,
        }


def create_inspector(name: str, email: str, password: str, sites: list[str]):
    normalized_email = email.lower().strip()
    clean_sites = list(dict.fromkeys(site.strip() for site in sites if site.strip()))
    if not clean_sites:
        raise ValueError("Assign at least one construction site.")
    with SessionLocal() as session:
        if session.query(User).filter(User.email == normalized_email).first():
            raise ValueError("An account with this email already exists.")
        user = User(name=name.strip(), email=normalized_email, password_hash=password_hash.hash(password), role="inspector", is_active=True)
        session.add(user)
        session.flush()
        for site in clean_sites:
            session.add(InspectorSiteAssignment(inspector_id=user.id, site_name=site))
        session.commit()
        return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "sites": clean_sites}