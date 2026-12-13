import os
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path

import jwt
from dotenv import load_dotenv
from fastapi import (
    Depends, FastAPI, File, HTTPException, UploadFile
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from ultralytics import YOLO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape

from site_risk_agent import run_site_risk_agent
from compliance_agent import run_compliance_agent
from backend.app_safety import run_safety_graph
from insurance_agent import run_insurance_agent
from violation_claim_agent import run_violation_claim_documentation_agent
from regulatory_reporting_agent import run_regulatory_reporting_agent

from db import (
    init_db,
    save_assessment,
    list_assessments,
    create_user,
    get_user_by_email,
    verify_user_password,
    ensure_admin_account,
    save_notifications,
    list_notifications,
    update_notification_status,
    save_ppe_events,
    list_ppe_events,
    get_zone_safety_analytics,
    get_worker_safety_analytics,
    get_repeated_violation_zones,
    save_compliance_audits,
    list_compliance_audits,
    review_compliance_audit,
    create_inspector,
    list_inspectors,
    set_inspector_status,
    get_insurance_incident,
    save_insurance_incident,
)

from gemini_agent import generate_safety_explanation


load_dotenv()

app = FastAPI(title="Construction Site Safety Monitoring API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing. Add it to your .env file.")

ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60
security = HTTPBearer()

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "best.pt"
UPLOAD_DIR = BASE_DIR / "uploads"
RESULT_DIR = BASE_DIR / "results"

UPLOAD_DIR.mkdir(exist_ok=True)
RESULT_DIR.mkdir(exist_ok=True)

model = YOLO(str(MODEL_PATH))

init_db()
ensure_admin_account()


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class AlertStatusUpdate(BaseModel):
    status: str


class InspectorCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    sites: list[str] = Field(min_length=1)


class InspectorStatusRequest(BaseModel):
    is_active: bool


class ComplianceReviewRequest(BaseModel):
    decision: str = Field(min_length=1, max_length=40)
    remarks: str | None = Field(default=None, max_length=1000)


class InsuranceIncidentRequest(BaseModel):
    worker_name: str | None = Field(default=None, max_length=150)
    worker_id: str | None = Field(default=None, max_length=100)
    incident_type: str | None = Field(default=None, max_length=100)
    incident_date: str | None = Field(default=None, max_length=20)
    location: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    injury_type: str | None = Field(default=None, max_length=100)
    injury_severity: str | None = Field(default=None, max_length=50)
    repair_cost: float | None = Field(default=None, ge=0)
    medical_expenses: float | None = Field(default=None, ge=0)
    interruption_loss: float | None = Field(default=None, ge=0)
    third_party_liability: float | None = Field(default=None, ge=0)
    other_expenses: float | None = Field(default=None, ge=0)


def make_access_token(user_id: int, role: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": expires_at,
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )

        user_id = int(payload["sub"])

    except (
        jwt.InvalidTokenError,
        KeyError,
        TypeError,
        ValueError,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    from db import SessionLocal, User

    with SessionLocal() as session:
        user = session.query(User).filter(User.id == user_id).first()

        if user is None or not user.is_active:
            raise HTTPException(
                status_code=401,
                detail="Account not found or inactive.",
            )

        return {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        }


def require_admin(user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required."
        )

    return user


def require_admin_or_inspector(user=Depends(get_current_user)):
    """Allow only authorized site roles to create or review incident records."""
    if user["role"] not in {"admin", "inspector"}:
        raise HTTPException(
            status_code=403,
            detail="Only Admin or Inspector accounts can add or edit these records.",
        )
    return user


@app.get("/")
def home():
    return {
        "message": "Construction Safety Monitoring API is running"
    }


@app.post("/auth/signup", status_code=201)
def signup(data: SignupRequest):
    name = data.name.strip()
    email = data.email.strip().lower()

    if not name or not email:
        raise HTTPException(
            status_code=400,
            detail="Name and email are required."
        )

    if email == "admin":
        raise HTTPException(
            status_code=400,
            detail="This username is reserved."
        )

    try:
        user = create_user(
            name=name,
            email=email,
            password=data.password,
            role="user",
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc)
        ) from exc

    return {
        "message": "Account created. You can now log in.",
        "user": user,
    }


@app.get("/admin/inspectors")
def admin_list_inspectors(user=Depends(require_admin)):
    return {"inspectors": list_inspectors()}


@app.post("/admin/inspectors", status_code=201)
def admin_create_inspector(data: InspectorCreateRequest, user=Depends(require_admin)):
    name = data.name.strip()
    email = data.email.strip().lower()
    if not name or not email:
        raise HTTPException(status_code=400, detail="Name and email are required.")
    try:
        inspector = create_inspector(name, email, data.password, data.sites)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"message": "Site Inspector account created.", "inspector": inspector}


@app.patch("/admin/inspectors/{inspector_id}/status")
def admin_update_inspector_status(
    inspector_id: int,
    data: InspectorStatusRequest,
    user=Depends(require_admin),
):
    inspector = set_inspector_status(
        inspector_id=inspector_id,
        is_active=data.is_active,
    )
    if inspector is None:
        raise HTTPException(
            status_code=404,
            detail="Inspector account not found.",
        )
    action = "activated" if data.is_active else "deactivated"
    return {
        "message": f"Inspector account {action} successfully.",
        "inspector": inspector,
    }


@app.post("/auth/login")
def login(data: LoginRequest):
    username = data.username.strip().lower()
    user = get_user_by_email(username)

    if (
        user is None
        or not user.is_active
        or not verify_user_password(
            data.password,
            user.password_hash
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username/email or password.",
        )

    token = make_access_token(user.id, user.role)

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_MINUTES * 60,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        },
    }


@app.get("/auth/me")
def get_my_account(user=Depends(get_current_user)):
    return {"user": user}


# --------------------------------------------------
# SITE RISK + PPE DETECTION
# --------------------------------------------------

@app.post("/detect")
async def detect_hazards(
    current_user=Depends(get_current_user),
    file: UploadFile = File(...),
):
    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp"
    }

    if file.content_type not in allowed_types:
        await file.close()

        raise HTTPException(
            status_code=400,
            detail="Please upload a JPG, PNG, or WEBP image.",
        )

    image_id = uuid.uuid4().hex
    extension = Path(file.filename or "").suffix.lower()

    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = (
            ".jpg" if file.content_type == "image/jpeg"
            else ".png" if file.content_type == "image/png"
            else ".webp"
        )

    image_path = UPLOAD_DIR / f"{image_id}{extension}"
    output_path = RESULT_DIR / f"{image_id}.jpg"

    try:
        with image_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        predictions = model.predict(
            source=str(image_path),
            conf=0.25,
            verbose=False,
        )

        result = predictions[0]
        result.save(filename=str(output_path))

        detections = []

        # Prototype site layout: split the uploaded image into three
        # equal vertical zones. This is a demo mapping, not a real site map.
        image_height, image_width = result.orig_shape

        for box in result.boxes:
            class_id = int(box.cls[0].item())

            x1, y1, x2, y2 = [
                float(value) for value in box.xyxy[0].tolist()
            ]
            center_x = (x1 + x2) / 2
            center_y = (y1 + y2) / 2

            if center_x < image_width / 3:
                zone_id, zone_name = "zone_a", "Zone A"
            elif center_x < (2 * image_width) / 3:
                zone_id, zone_name = "zone_b", "Zone B"
            else:
                zone_id, zone_name = "zone_c", "Zone C"

            detections.append({
                "class": model.names[class_id],
                "confidence": round(
                    float(box.conf[0].item()), 3
                ),
                "bounding_box": [
                    round(x1, 2),
                    round(y1, 2),
                    round(x2, 2),
                    round(y2, 2),
                ],
                "center": [
                    round(center_x, 2),
                    round(center_y, 2),
                ],
                "zone_id": zone_id,
                "zone_name": zone_name,
                # No worker identity is inferred from a still image.
                "worker_id": None,
            })

        environmental_data = None

        try:
            # Existing Milestone 1 agents
            agent_result = run_site_risk_agent(
                detections,
                environmental_data=environmental_data,
            )

            compliance_result = run_compliance_agent(detections)

            # Run Safety Agent graph only once
            day3_safety_result = run_safety_graph(detections)

            # Milestone 3: generate a prototype insurance risk assessment.
            # Use the inner Safety Agent result, which contains PPE events/alerts.
            insurance_result = run_insurance_agent(
                site_risk_result=agent_result,
                compliance_result=compliance_result,
                safety_result=day3_safety_result.get("safety_result", {}),
            )

            # Milestone 3: prepare a draft violation/claim documentation report.
            documentation_result = run_violation_claim_documentation_agent(
                image_id=image_id,
                detections=detections,
                compliance_result=compliance_result,
                safety_result=day3_safety_result,
                insurance_result=insurance_result,
                site_risk_result=agent_result,
            )

        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc)
            ) from exc

        # Preserve existing assessment storage
        save_assessment(
            image_id,
            environmental_data,
            detections,
            agent_result,
            compliance_result,
        )

        # Milestone 3: persist checklist results with detection evidence.
        compliance_audit_records = save_compliance_audits(
            user_id=current_user["id"],
            image_id=image_id,
            checklist_results=compliance_result.get("checklist_results", []),
        )

        # Extract PPE events and alerts
        safety_result = day3_safety_result.get(
            "safety_result", {}
        )

        generated_events = safety_result.get("events", [])
        generated_alerts = safety_result.get("alerts", [])

        # Milestone 2: Permanently save PPE events
        save_ppe_events(
            user_id=current_user["id"],
            image_id=image_id,
            events=generated_events,
        )

        # Preserve existing notification system
        save_notifications(
            user_id=current_user["id"],
            image_id=image_id,
            alerts=generated_alerts,
        )

        # Existing Gemini explanation
        gemini_result = generate_safety_explanation(
            detections=detections,
            risk_analysis=agent_result["risk_analysis"],
            environmental_data=environmental_data,
        )

        return {
            "image_id": image_id,
            "detections": detections,
            "count": len(detections),
            "risk_analysis": agent_result["risk_analysis"],
            "agent": agent_result,
            "compliance": compliance_result,
            "compliance_audits": compliance_audit_records,
            "insurance_assessment": insurance_result,
            "violation_claim_documentation": documentation_result,

            # Keep both keys for frontend compatibility
            "safety_workflow": day3_safety_result,
            "day3_safety_workflow": day3_safety_result,

            "ppe_events": generated_events,
            "ppe_event_count": len(generated_events),

            "gemini_analysis": gemini_result,
            "result_image": f"/result/{image_id}",
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Detection failed: {str(exc)}",
        ) from exc

    finally:
        await file.close()


# --------------------------------------------------
# EXISTING ASSESSMENTS
# --------------------------------------------------

@app.get("/assessments")
def get_assessments(
    limit: int = 50,
    current_user=Depends(require_admin),
):
    return list_assessments(min(max(limit, 1), 200))


# --------------------------------------------------
# EXISTING ALERTS
# --------------------------------------------------

@app.get("/alerts")
def get_my_alerts(current_user=Depends(get_current_user)):
    alerts = list_notifications(current_user["id"])

    return {
        "alerts": alerts,
        "unread_count": sum(
            1 for alert in alerts
            if alert["status"] == "Unread"
        ),
    }


@app.patch("/alerts/{alert_id}")
def update_my_alert(
    alert_id: int,
    data: AlertStatusUpdate,
    current_user=Depends(get_current_user),
):
    if data.status not in {"Acknowledged", "Resolved"}:
        raise HTTPException(
            status_code=400,
            detail="Status must be Acknowledged or Resolved.",
        )

    updated = update_notification_status(
        current_user["id"],
        alert_id,
        data.status,
    )

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Alert not found."
        )

    return {
        "message": "Alert status updated.",
        "status": data.status,
    }


# --------------------------------------------------
# MILESTONE 2: PPE EVENTS API
# --------------------------------------------------

@app.get("/ppe-events")
def get_my_ppe_events(
    limit: int = 100,
    current_user=Depends(get_current_user),
):
    events = list_ppe_events(
        user_id=current_user["id"],
        limit=min(max(limit, 1), 500),
    )

    return {
        "events": events,
        "total_events": len(events),
        "note": (
            "PPE detections are AI-generated observations. "
            "Human review is required before confirming violations."
        ),
    }


# --------------------------------------------------
# MILESTONE 2: SAFETY ANALYTICS
# --------------------------------------------------

@app.get("/safety-analytics/zones")
def get_zone_analytics(current_user=Depends(get_current_user)):
    return get_zone_safety_analytics(current_user["id"])


@app.get("/safety-analytics/workers")
def get_worker_analytics(current_user=Depends(get_current_user)):
    return get_worker_safety_analytics(current_user["id"])


@app.get("/safety-analytics/accident-prone-zones")
def get_accident_prone_zone_candidates(
    current_user=Depends(get_current_user),
):
    return get_repeated_violation_zones(current_user["id"])


# --------------------------------------------------
# MILESTONE 3: COMPLIANCE AUDIT API
# --------------------------------------------------

@app.get("/compliance-audits")
def get_my_compliance_audits(
    limit: int = 100,
    current_user=Depends(get_current_user),
):
    audits = list_compliance_audits(
        user_id=current_user["id"],
        limit=min(max(limit, 1), 500),
    )
    return {
        "audits": audits,
        "total_audits": len(audits),
    }


@app.patch("/compliance-audits/{audit_id}/review")
def review_my_compliance_audit(
    audit_id: str,
    data: ComplianceReviewRequest,
    current_user=Depends(require_admin_or_inspector),
):
    allowed_decisions = {
        "confirmed_violation",
        "not_a_violation",
        "needs_more_evidence",
    }

    if data.decision not in allowed_decisions:
        raise HTTPException(
            status_code=400,
            detail=(
                "Decision must be confirmed_violation, "
                "not_a_violation, or needs_more_evidence."
            ),
        )

    updated = review_compliance_audit(
        user_id=current_user["id"],
        audit_id=audit_id,
        decision=data.decision,
        remarks=data.remarks,
        reviewer_user_id=current_user["id"],
    )

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Compliance audit record not found.",
        )

    return {
        "message": "Human review saved.",
        "audit_id": audit_id,
        "reviewer_decision": data.decision,
    }


@app.post("/regulatory-report/{image_id}")
def generate_my_regulatory_report(
    image_id: str,
    jurisdiction: str | None = None,
    industry: str = "construction",
    organization_policy: str | None = None,
    current_user=Depends(get_current_user),
):
    # Fetch only the logged-in user's compliance audit records.
    image_audits = list_compliance_audits(
        user_id=current_user["id"],
        image_id=image_id,
        limit=500,
    )

    if not image_audits:
        raise HTTPException(
            status_code=404,
            detail="No compliance audit records found for this assessment.",
        )

    # Reconstruct checklist results from saved audit records.
    checklist_results = [
        {
            "check_id": audit["check_id"],
            "title": audit["policy_title"],
            "status": audit["status"],
            "evidence": audit.get("evidence") or [],
            "requires_human_review": True,
        }
        for audit in image_audits
    ]

    # Identify checks that require further human review.
    review_required_audits = [
        audit
        for audit in image_audits
        if str(audit.get("status", "")).strip().lower()
        == "review required"
    ]

    # Build possible concerns from the saved checklist results.
    possible_concerns = [
        {
            "type": "possible_policy_concern",
            "check_id": audit["check_id"],
            "message": audit["policy_title"],
            "requires_human_review": True,
        }
        for audit in review_required_audits
    ]

    has_review_required = len(review_required_audits) > 0

    compliance_result = {
        "agent": "Compliance Agent",
        "status": (
            "Review Required"
            if has_review_required
            else "No Issues Detected"
        ),
        "checklist_results": checklist_results,
        "possible_concerns": possible_concerns,
    }

    try:
        report = run_regulatory_reporting_agent(
            image_id=image_id,
            compliance_result=compliance_result,
            compliance_audits=image_audits,
            jurisdiction=jurisdiction,
            industry=industry,
            organization_policy=organization_policy,
        )

    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return report


# --------------------------------------------------
# EXISTING RESULT IMAGE
# --------------------------------------------------

@app.get("/result/{image_id}")
def get_result(
    image_id: str,
    current_user=Depends(get_current_user),
):
    if not image_id.isalnum():
        raise HTTPException(
            status_code=400,
            detail="Invalid image ID"
        )

    result_path = RESULT_DIR / f"{image_id}.jpg"

    if not result_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Result image not found"
        )

    return FileResponse(
        result_path,
        media_type="image/jpeg"
    )


# --------------------------------------------------
# MILESTONE 3: INSURANCE INCIDENT DETAILS
# --------------------------------------------------

def _require_owned_assessment(image_id: str, user_id: int):
    if not image_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid assessment ID.")
    owned_audits = list_compliance_audits(
        user_id=user_id,
        image_id=image_id,
        limit=1,
    )
    if not owned_audits:
        raise HTTPException(status_code=404, detail="Assessment not found for this account.")


@app.get("/insurance/incidents/{image_id}")
def get_my_insurance_incident(
    image_id: str,
    current_user=Depends(get_current_user),
):
    _require_owned_assessment(image_id, current_user["id"])
    return {"incident": get_insurance_incident(current_user["id"], image_id)}


@app.put("/insurance/incidents/{image_id}")
def save_my_insurance_incident(
    image_id: str,
    data: InsuranceIncidentRequest,
    current_user=Depends(require_admin_or_inspector),
):
    _require_owned_assessment(image_id, current_user["id"])
    values = data.model_dump()
    for key, value in values.items():
        if isinstance(value, str):
            values[key] = value.strip() or None
    incident = save_insurance_incident(current_user["id"], image_id, values)
    supplied_costs = [
        incident.get(key) for key in (
            "repair_cost", "medical_expenses", "interruption_loss",
            "third_party_liability", "other_expenses",
        ) if incident.get(key) is not None
    ]
    return {
        "message": "Incident details saved.",
        "incident": incident,
        "supplied_cost_subtotal": round(sum(supplied_costs), 2) if supplied_costs else None,
        "exposure_status": "partial_inputs" if supplied_costs else "insufficient_data",
        "note": "This is only the subtotal of supplied cost fields; missing cost categories are not assumed to be zero.",
    }


# --------------------------------------------------
# MILESTONE 3: DOWNLOAD INSURANCE / INCIDENT PDF REPORT
# --------------------------------------------------

@app.get("/reports/{image_id}/pdf")
def download_incident_report(
    image_id: str,
    current_user=Depends(get_current_user),
):
    """Download a PDF using an assessment and this user's saved audit records."""
    from db import SessionLocal, Assessment, ComplianceAudit, User, InsuranceIncident

    if not image_id.isalnum():
        raise HTTPException(status_code=400, detail="Invalid image ID.")

    with SessionLocal() as session:
        # Ownership is established through the user's own compliance audit.
        audits = (
            session.query(ComplianceAudit)
            .filter(
                ComplianceAudit.image_id == image_id,
                ComplianceAudit.user_id == current_user["id"],
            )
            .order_by(ComplianceAudit.created_at.asc())
            .all()
        )

        if not audits:
            raise HTTPException(
                status_code=404,
                detail="No compliance records found for this assessment.",
            )

        assessment = (
            session.query(Assessment)
            .filter(Assessment.image_id == image_id)
            .first()
        )

        incident = (
            session.query(InsuranceIncident)
            .filter(
                InsuranceIncident.image_id == image_id,
                InsuranceIncident.user_id == current_user["id"],
            )
            .first()
        )

        if assessment is None:
            raise HTTPException(
                status_code=404,
                detail="Assessment not found.",
            )

        reviewer_ids = {
            audit.reviewer_user_id
            for audit in audits
            if audit.reviewer_user_id is not None
        }
        reviewers = (
            session.query(User).filter(User.id.in_(reviewer_ids)).all()
            if reviewer_ids else []
        )
        reviewer_names = {reviewer.id: reviewer.name for reviewer in reviewers}

        report_data = {
            "image_id": assessment.image_id,
            "incident": {
                "worker_name": incident.worker_name if incident else None,
                "worker_id": incident.worker_id if incident else None,
                "incident_type": incident.incident_type if incident else None,
                "incident_date": incident.incident_date if incident else None,
                "location": incident.location if incident else None,
                "description": incident.description if incident else None,
                "injury_type": incident.injury_type if incident else None,
                "injury_severity": incident.injury_severity if incident else None,
                "repair_cost": incident.repair_cost if incident else None,
                "medical_expenses": incident.medical_expenses if incident else None,
                "interruption_loss": incident.interruption_loss if incident else None,
                "third_party_liability": incident.third_party_liability if incident else None,
                "other_expenses": incident.other_expenses if incident else None,
            },
            "created_at": (
                assessment.created_at.isoformat()
                if assessment.created_at else "Not provided"
            ),
            "risk_level": assessment.risk_level,
            "detection_score": assessment.detection_score,
            "combined_score": assessment.combined_score,
            "compliance_status": assessment.compliance_status,
            "detections": assessment.detections or [],
            "findings": assessment.findings or [],
            "environmental_findings": assessment.environmental_findings or [],
            "rainfall_mm": assessment.rainfall_mm,
            "wind_speed_kmh": assessment.wind_speed_kmh,
            "temperature_c": assessment.temperature_c,
            "audits": [
                {
                    "policy_title": audit.policy_title,
                    "status": audit.status,
                    "evidence": audit.evidence or [],
                    "decision": audit.reviewer_decision,
                    "remarks": audit.reviewer_remarks,
                    "reviewer": reviewer_names.get(
                        audit.reviewer_user_id, "Not available"
                    ),
                    "reviewed_at": (
                        audit.reviewed_at.isoformat()
                        if audit.reviewed_at else "Not reviewed"
                    ),
                }
                for audit in audits
            ],
        }

    buffer = BytesIO()
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    story = []

    def display_value(value):
        if value is None or value == "":
            return "Not provided"
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, default=str)
        return escape(str(value))

    def add_section(title):
        story.append(Spacer(1, 12))
        story.append(Paragraph(escape(title), styles["Heading2"]))
        story.append(Spacer(1, 5))

    def add_table(rows):
        data = [
            [
                Paragraph(f"<b>{display_value(label)}</b>", styles["BodyText"]),
                Paragraph(display_value(value), styles["BodyText"]),
            ]
            for label, value in rows
        ]
        table = Table(data, colWidths=[48 * mm, 120 * mm], repeatRows=0)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(table)

    story.append(Paragraph("INSURANCE INCIDENT &amp; SAFETY REPORT", styles["Title"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(
        "Generated from the saved construction-site assessment and its compliance review records.",
        styles["BodyText"],
    ))

    add_section("1. Assessment Details")
    add_table([
        ("Image ID", report_data["image_id"]),
        ("Assessment Date", report_data["created_at"]),
        ("Risk Level", report_data["risk_level"]),
        ("Detection Risk Score", report_data["detection_score"]),
        ("Combined Risk Score", report_data["combined_score"]),
        ("Compliance Status", report_data["compliance_status"]),
    ])

    incident_data = report_data["incident"]
    add_section("2. Incident, Worker and Injury Details")
    add_table([
        ("Worker Name", incident_data["worker_name"]),
        ("Worker ID", incident_data["worker_id"]),
        ("Incident Type", incident_data["incident_type"]),
        ("Incident Date", incident_data["incident_date"]),
        ("Location", incident_data["location"]),
        ("Incident Description", incident_data["description"]),
        ("Injury Type", incident_data["injury_type"]),
        ("Injury Severity", incident_data["injury_severity"]),
    ])

    add_section("3. Detection Evidence")
    if report_data["detections"]:
        for index, detection in enumerate(report_data["detections"], start=1):
            story.append(Paragraph(
                f"{index}. {display_value(detection)}", styles["BodyText"]
            ))
            story.append(Spacer(1, 4))
    else:
        story.append(Paragraph("No detection records available.", styles["BodyText"]))

    add_section("4. Risk and Environmental Findings")
    add_table([
        ("Rainfall (mm)", report_data["rainfall_mm"]),
        ("Wind Speed (km/h)", report_data["wind_speed_kmh"]),
        ("Temperature (C)", report_data["temperature_c"]),
        ("Risk Findings", report_data["findings"]),
        ("Environmental Findings", report_data["environmental_findings"]),
    ])

    add_section("5. Evidence and Financial Inputs")
    expense_fields = [
        ("Repair Cost", incident_data["repair_cost"]),
        ("Medical Expenses", incident_data["medical_expenses"]),
        ("Interruption Loss", incident_data["interruption_loss"]),
        ("Third-party Liability", incident_data["third_party_liability"]),
        ("Other Expenses", incident_data["other_expenses"]),
    ]
    supplied_amounts = [amount for _, amount in expense_fields if amount is not None]
    add_table(
        [("Compliance Evidence", "See compliance review records below")]
        + expense_fields
        + [("Subtotal of supplied cost fields", round(sum(supplied_amounts), 2) if supplied_amounts else None)]
    )
    story.append(Paragraph(
        "The subtotal includes only amounts entered. Missing cost categories are not assumed to be zero; this subtotal is not a complete financial exposure estimate or an insurance decision.",
        styles["BodyText"],
    ))

    add_section("6. Compliance Review Decisions")
    for index, audit in enumerate(report_data["audits"], start=1):
        story.append(Paragraph(f"Review Record {index}", styles["Heading3"]))
        add_table([
            ("Policy", audit["policy_title"]),
            ("Original Status", audit["status"]),
            ("Reviewer Decision", audit["decision"]),
            ("Reviewer Remarks", audit["remarks"]),
            ("Reviewer", audit["reviewer"]),
            ("Review Date", audit["reviewed_at"]),
            ("Evidence", audit["evidence"]),
        ])

    add_section("7. Important Disclaimer")
    story.append(Paragraph(
        "This report is generated from saved assessment and compliance review data. "
        "Missing worker, injury, incident-description and expense information has "
        "not been invented. Automated detections and risk scores are preliminary "
        "indicators and require appropriate human verification. A compliance "
        "review decision does not by itself constitute a final legal or insurance claim determination.",
        styles["BodyText"],
    ))

    pdf.build(story)
    buffer.seek(0)
    filename = f"safety-report-{image_id}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )