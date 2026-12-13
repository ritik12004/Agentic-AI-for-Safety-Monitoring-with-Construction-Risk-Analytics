"""Violation and Claim Documentation Agent.

Creates a structured, evidence-linked draft report from existing agent outputs.
This module does not determine legal liability, policy coverage, or claim approval.
All findings remain subject to qualified human review.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
from math import isfinite
from typing import Any
import uuid


def _as_mapping(value: Any, field_name: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise TypeError(f"{field_name} must be a mapping/dictionary.")
    return value


def _safe_text(value: Any, field_name: str, *, required: bool = False,
               max_length: int = 2000) -> str | None:
    if value is None:
        if required:
            raise ValueError(f"{field_name} is required.")
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string.")
    cleaned = value.strip()
    if required and not cleaned:
        raise ValueError(f"{field_name} cannot be empty.")
    if len(cleaned) > max_length:
        raise ValueError(f"{field_name} must be at most {max_length} characters.")
    return cleaned or None


def _number(value: Any, field_name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise TypeError(f"{field_name} must be a number.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{field_name} must be a number.") from exc
    if not isfinite(result):
        raise ValueError(f"{field_name} must be finite.")
    return result


def _extract_events(safety_result: Mapping) -> list:
    # run_safety_graph() commonly wraps the safety result in "safety_result".
    nested = safety_result.get("safety_result")
    source = nested if isinstance(nested, Mapping) else safety_result
    events = source.get("events", [])
    if events is None:
        return []
    if not isinstance(events, list):
        raise TypeError("safety_result.events must be a list.")
    return events


def _extract_alerts(safety_result: Mapping) -> list:
    nested = safety_result.get("safety_result")
    source = nested if isinstance(nested, Mapping) else safety_result
    alerts = source.get("alerts", [])
    if alerts is None:
        return []
    if not isinstance(alerts, list):
        raise TypeError("safety_result.alerts must be a list.")
    return alerts


def run_violation_claim_documentation_agent(
    *,
    image_id: str,
    detections: list,
    compliance_result: Mapping,
    safety_result: Mapping,
    insurance_result: Mapping | None = None,
    site_risk_result: Mapping | None = None,
    incident_details: Mapping | None = None,
    reviewer_name: str | None = None,
) -> dict:
    """Build a draft report without asserting a confirmed violation or claim."""

    image_id = _safe_text(image_id, "image_id", required=True, max_length=128)
    if not isinstance(detections, list):
        raise TypeError("detections must be a list.")

    compliance = _as_mapping(compliance_result, "compliance_result")
    safety = _as_mapping(safety_result, "safety_result")
    insurance = _as_mapping(insurance_result, "insurance_result") if insurance_result is not None else {}
    site_risk = _as_mapping(site_risk_result, "site_risk_result") if site_risk_result is not None else {}
    incident = _as_mapping(incident_details, "incident_details") if incident_details is not None else {}

    for index, detection in enumerate(detections):
        if not isinstance(detection, Mapping):
            raise TypeError(f"detections[{index}] must be a mapping/dictionary.")

    possible_concerns = compliance.get("possible_concerns", [])
    checklist_results = compliance.get("checklist_results", [])
    if not isinstance(possible_concerns, list):
        raise TypeError("compliance_result.possible_concerns must be a list.")
    if not isinstance(checklist_results, list):
        raise TypeError("compliance_result.checklist_results must be a list.")

    events = _extract_events(safety)
    alerts = _extract_alerts(safety)

    normalized_detections = []
    for item in detections:
        normalized_detections.append({
            "class": item.get("class"),
            "confidence": _number(item.get("confidence"), "detection.confidence"),
            "bounding_box": item.get("bounding_box"),
            "zone_id": item.get("zone_id"),
            "zone_name": item.get("zone_name"),
        })

    risk_analysis = site_risk.get("risk_analysis", {})
    if not isinstance(risk_analysis, Mapping):
        risk_analysis = {}

    insurance_assessment = insurance.get("insurance_risk", {})
    if not isinstance(insurance_assessment, Mapping):
        insurance_assessment = {}

    exposure = insurance.get("exposure_assessment", {})
    if not isinstance(exposure, Mapping):
        exposure = {}

    report_id = uuid.uuid4().hex
    generated_at = datetime.now(timezone.utc).isoformat()

    report = {
        "report_id": report_id,
        "report_type": "Draft Violation and Claim Documentation",
        "status": "draft_pending_human_review",
        "generated_at": generated_at,
        "image_id": image_id,
        "incident": {
            "incident_type": _safe_text(incident.get("incident_type"), "incident_details.incident_type"),
            "description": _safe_text(incident.get("description"), "incident_details.description"),
            "incident_date": _safe_text(incident.get("incident_date"), "incident_details.incident_date", max_length=100),
            "location": _safe_text(incident.get("location"), "incident_details.location", max_length=500),
        },
        "evidence": {
            "detection_count": len(normalized_detections),
            "detections": normalized_detections,
            "possible_compliance_concerns": possible_concerns,
            "checklist_results": checklist_results,
            "safety_event_count": len(events),
            "safety_events": events,
            "safety_alert_count": len(alerts),
            "safety_alerts": alerts,
        },
        "risk_context": {
            "site_risk_score": risk_analysis.get("risk_score"),
            "site_risk_level": risk_analysis.get("risk_level"),
            "insurance_risk_score": insurance_assessment.get("risk_score"),
            "insurance_risk_level": insurance_assessment.get("risk_level"),
            "estimated_exposure": exposure.get("estimated_exposure"),
            "currency": exposure.get("currency"),
            "exposure_status": exposure.get("status"),
        },
        "documentation_summary": {
            "possible_issue_count": len(possible_concerns),
            "safety_event_count": len(events),
            "alert_count": len(alerts),
            "summary": (
                f"Image {image_id} produced {len(normalized_detections)} detection(s), "
                f"{len(possible_concerns)} possible compliance concern(s), "
                f"{len(events)} safety event(s), and {len(alerts)} alert(s). "
                "These are AI-generated observations and require human verification."
            ),
        },
        "review": {
            "required": True,
            "reviewer_name": _safe_text(reviewer_name, "reviewer_name", max_length=100),
            "decision": "pending",
            "remarks": None,
        },
        "limitations": [
            "This is a draft assembled from supplied system outputs, not a confirmed legal violation.",
            "AI detections and PPE events require human verification against original evidence.",
            "The report does not determine negligence, legal liability, policy coverage, or claim approval.",
            "Financial exposure is included only when supplied by the Insurance Agent; it is not independently verified.",
            "Preserve the original image and related records as evidence under the organization's retention process.",
        ],
    }

    return report
