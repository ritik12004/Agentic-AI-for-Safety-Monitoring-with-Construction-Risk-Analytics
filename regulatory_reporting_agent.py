"""Configurable regulatory reporting for BuildSure AI.

This creates an evidence-linked draft status report from configured checklist
results. It does not select laws, interpret legislation, or certify compliance.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
import uuid


def _mapping(value: Any, name: str) -> Mapping:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping/dictionary.")
    return value


def _text(value: Any, name: str, max_length: int = 200) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string.")
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"{name} must be at most {max_length} characters.")
    return value or None


def run_regulatory_reporting_agent(
    *,
    image_id: str,
    compliance_result: Mapping,
    compliance_audits: list | None = None,
    jurisdiction: str | None = None,
    industry: str = "construction",
    organization_policy: str | None = None,
) -> dict:
    """Generate a draft regulatory/policy report from configured checks."""

    image_id = _text(image_id, "image_id", 128)
    if not image_id:
        raise ValueError("image_id is required.")

    compliance = _mapping(compliance_result, "compliance_result")
    if compliance_audits is None:
        compliance_audits = []
    if not isinstance(compliance_audits, list):
        raise TypeError("compliance_audits must be a list.")

    checklist = compliance.get("checklist_results", [])
    concerns = compliance.get("possible_concerns", [])
    if not isinstance(checklist, list):
        raise TypeError("compliance_result.checklist_results must be a list.")
    if not isinstance(concerns, list):
        raise TypeError("compliance_result.possible_concerns must be a list.")

    normalized_checks = []
    for index, item in enumerate(checklist):
        check = _mapping(item, f"checklist_results[{index}]")
        normalized_checks.append({
            "check_id": _text(check.get("check_id"), f"checklist_results[{index}].check_id"),
            "title": _text(check.get("title"), f"checklist_results[{index}].title"),
            "status": _text(check.get("status"), f"checklist_results[{index}].status"),
            "evidence": check.get("evidence", []),
            "requires_human_review": bool(check.get("requires_human_review", True)),
        })

    normalized_audits = []
    for index, item in enumerate(compliance_audits):
        audit = _mapping(item, f"compliance_audits[{index}]")
        normalized_audits.append({
            "audit_id": _text(audit.get("audit_id"), f"compliance_audits[{index}].audit_id"),
            "check_id": _text(audit.get("check_id"), f"compliance_audits[{index}].check_id"),
            "status": _text(audit.get("status"), f"compliance_audits[{index}].status"),
            "reviewer_decision": _text(audit.get("reviewer_decision"), f"compliance_audits[{index}].reviewer_decision"),
            "created_at": _text(audit.get("created_at"), f"compliance_audits[{index}].created_at"),
            "reviewed_at": _text(audit.get("reviewed_at"), f"compliance_audits[{index}].reviewed_at"),
        })

    confirmed = sum(1 for item in normalized_audits
                    if item["reviewer_decision"] == "confirmed_violation")
    dismissed = sum(1 for item in normalized_audits
                    if item["reviewer_decision"] == "not_a_violation")
    pending = len(normalized_audits) - confirmed - dismissed

    return {
        "report_id": uuid.uuid4().hex,
        "report_type": "Draft Regulatory and Policy Evidence Report",
        "status": "draft_pending_human_review",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "image_id": image_id,
        "scope": {
            "jurisdiction": _text(jurisdiction, "jurisdiction"),
            "industry": _text(industry, "industry") or "construction",
            "organization_policy": _text(organization_policy, "organization_policy", 300),
            "basis": "Only the checklist configured in the Compliance Agent is evaluated.",
        },
        "compliance_overview": {
            "agent_status": _text(compliance.get("status"), "compliance_result.status"),
            "check_count": len(normalized_checks),
            "possible_concern_count": len(concerns),
            "checklist_results": normalized_checks,
            "possible_concerns": concerns,
        },
        "evidence_audit_trail": {
            "audit_record_count": len(normalized_audits),
            "records": normalized_audits,
            "confirmed_by_reviewer": confirmed,
            "marked_not_a_violation": dismissed,
            "awaiting_review": pending,
        },
        "human_review": {
            "required": True,
            "decision": "pending",
            "note": "An authorized reviewer must verify evidence and applicable requirements.",
        },
        "limitations": [
            "This report does not identify or interpret country/state legislation.",
            "A checklist result is not proof of a legal or regulatory violation.",
            "Applicable laws and company policies must be configured from verified sources.",
            "No compliance certification or legal opinion is produced.",
            "Keep original images and audit records according to the organization's retention policy.",
        ],
    }
