import pytest

from compliance_agent import run_compliance_agent
from insurance_agent import run_insurance_agent
from regulatory_reporting_agent import run_regulatory_reporting_agent
from site_risk_agent import run_site_risk_agent
from violation_claim_agent import run_violation_claim_documentation_agent
from safety_file import run_safety_agent


def sample_outputs():
    detections = [{"class": "NO-Hardhat", "confidence": 0.91}]
    site = run_site_risk_agent(detections)
    compliance = run_compliance_agent(detections)
    safety = run_safety_agent(detections)
    insurance = run_insurance_agent(
        site_risk_result=site,
        compliance_result=compliance,
        safety_result=safety,
        incident_details={"incident_type": "PPE-related concern"},
        financial_data={"medical_expenses": 12000, "currency": "INR"},
    )
    return detections, site, compliance, safety, insurance


def test_insurance_agent_uses_supplied_financial_values_only():
    detections, site, compliance, safety, insurance = sample_outputs()
    exposure = insurance["exposure_assessment"]
    assert exposure["estimated_exposure"] == 12000
    assert exposure["status"] == "partial_estimate"
    assert insurance["requires_human_review"] is True


def test_violation_claim_report_is_draft_and_evidence_linked():
    detections, site, compliance, safety, insurance = sample_outputs()
    report = run_violation_claim_documentation_agent(
        image_id="assessment123",
        detections=detections,
        compliance_result=compliance,
        safety_result=safety,
        insurance_result=insurance,
        site_risk_result=site,
    )
    assert report["status"] == "draft_pending_human_review"
    assert report["evidence"]["detection_count"] == 1
    assert report["evidence"]["possible_compliance_concerns"]
    assert report["review"]["decision"] == "pending"


def test_regulatory_report_counts_review_and_audit_states():
    _, _, compliance, _, _ = sample_outputs()
    audits = [
        {
            "audit_id": "a1",
            "check_id": "PPE-001",
            "status": "Review Required",
            "reviewer_decision": "confirmed_violation",
            "created_at": "2026-12-13T00:00:00+00:00",
            "reviewed_at": "2026-12-13T00:01:00+00:00",
        },
        {
            "audit_id": "a2",
            "check_id": "PPE-002",
            "status": "Not Assessed",
            "reviewer_decision": None,
            "created_at": "2026-12-13T00:00:00+00:00",
            "reviewed_at": None,
        },
    ]
    report = run_regulatory_reporting_agent(
        image_id="assessment123",
        compliance_result=compliance,
        compliance_audits=audits,
        jurisdiction="India",
    )
    trail = report["evidence_audit_trail"]
    assert report["status"] == "draft_pending_human_review"
    assert trail["confirmed_by_reviewer"] == 1
    assert trail["awaiting_review"] == 1


def test_regulatory_report_rejects_non_list_concerns():
    with pytest.raises(TypeError):
        run_regulatory_reporting_agent(
            image_id="assessment123",
            compliance_result={
                "checklist_results": [],
                "possible_concerns": {},
            },
        )
