
from collections.abc import Mapping
from math import isfinite


def _validate_score(value, field_name):
    """Validate a risk score between 0 and 100."""

    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a number.")

    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a number.")

    if not isfinite(value) or not 0 <= value <= 100:
        raise ValueError(f"{field_name} must be between 0 and 100.")

    return value


def _validate_amount(value, field_name):
    """Validate an optional financial amount."""

    if value is None:
        return None

    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a valid amount.")

    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid amount.")

    if not isfinite(value) or value < 0:
        raise ValueError(
            f"{field_name} must be a finite, non-negative amount."
        )

    return value


def _get_risk_level(score):
    """Convert a numeric score into a risk level."""

    if score >= 75:
        return "Critical"
    elif score >= 50:
        return "High"
    elif score >= 25:
        return "Medium"

    return "Low"


def run_insurance_agent(
    site_risk_result,
    compliance_result,
    safety_result,
    incident_details=None,
    financial_data=None,
):
    """
    Insurance Intelligence Agent.

    Uses existing site-risk, compliance and safety evidence
    to generate an explainable prototype insurance-risk score.

    Financial exposure is calculated only from supplied
    financial amounts. It is not a claim approval or premium.
    """

    # Validate main inputs
    if not isinstance(site_risk_result, Mapping):
        raise ValueError("site_risk_result must be a dictionary.")

    if not isinstance(compliance_result, Mapping):
        raise ValueError("compliance_result must be a dictionary.")

    if not isinstance(safety_result, Mapping):
        raise ValueError("safety_result must be a dictionary.")

    if incident_details is not None and not isinstance(
        incident_details, Mapping
    ):
        raise ValueError("incident_details must be a dictionary.")

    if financial_data is not None and not isinstance(
        financial_data, Mapping
    ):
        raise ValueError("financial_data must be a dictionary.")

    incident_details = incident_details or {}
    financial_data = financial_data or {}

    # --------------------------------
    # 1. Site risk assessment
    # --------------------------------

    combined_risk = site_risk_result.get("combined_risk", {})
    risk_analysis = site_risk_result.get("risk_analysis", {})

    if not isinstance(combined_risk, Mapping):
        raise ValueError("combined_risk must be a dictionary.")

    if not isinstance(risk_analysis, Mapping):
        raise ValueError("risk_analysis must be a dictionary.")

    site_score = combined_risk.get(
        "risk_score",
        risk_analysis.get("risk_score", 0),
    )

    site_score = _validate_score(site_score, "site risk score")

    score = site_score
    risk_factors = []

    if site_score > 0:
        risk_factors.append({
            "factor": "Site risk",
            "score_contribution": round(site_score, 2),
            "evidence": "Existing Site Risk Agent assessment.",
        })

    # --------------------------------
    # 2. Compliance assessment
    # --------------------------------

    concerns = compliance_result.get("possible_concerns", [])
    checklist = compliance_result.get("checklist_results", [])

    if not isinstance(concerns, list):
        raise ValueError("Compliance concerns must be a list.")

    if not isinstance(checklist, list):
        raise ValueError("Compliance checklist must be a list.")

    if concerns:
        score += 10

        risk_factors.append({
            "factor": "Possible compliance concerns",
            "score_contribution": 10,
            "evidence": (
                f"{len(concerns)} possible concern(s) "
                "reported by Compliance Agent."
            ),
        })

    review_required_checks = [
        item for item in checklist
        if isinstance(item, Mapping)
        and item.get("status") == "Review Required"
    ]

    if review_required_checks and not concerns:
        score += 5

        risk_factors.append({
            "factor": "Checklist review required",
            "score_contribution": 5,
            "evidence": (
                f"{len(review_required_checks)} checklist item(s) "
                "require human review."
            ),
        })

    # --------------------------------
    # 3. Safety incident assessment
    # --------------------------------

    if "safety_result" in safety_result:
        safety_result = safety_result.get("safety_result", {})

        if not isinstance(safety_result, Mapping):
            raise ValueError("Nested safety_result must be a dictionary.")

    events = safety_result.get("events", [])
    alerts = safety_result.get("alerts", [])

    if not isinstance(events, list):
        raise ValueError("Safety events must be a list.")

    if not isinstance(alerts, list):
        raise ValueError("Safety alerts must be a list.")

    if events:
        score += 15

        risk_factors.append({
            "factor": "Possible PPE incidents",
            "score_contribution": 15,
            "evidence": (
                f"{len(events)} PPE event(s) reported "
                "by Safety Agent."
            ),
        })

    elif alerts:
        score += 5

        risk_factors.append({
            "factor": "Safety alerts",
            "score_contribution": 5,
            "evidence": f"{len(alerts)} safety alert(s) reported.",
        })

    # --------------------------------
    # 4. Incident information
    # --------------------------------

    incident_type = incident_details.get("incident_type")
    incident_description = incident_details.get("description")

    if incident_type is not None and not isinstance(
        incident_type, str
    ):
        raise ValueError("incident_type must be a string.")

    if incident_description is not None and not isinstance(
        incident_description, str
    ):
        raise ValueError("description must be a string.")

    if incident_type and incident_type.strip():
        risk_factors.append({
            "factor": "Incident information supplied",
            "score_contribution": 0,
            "evidence": incident_type.strip(),
        })

    # --------------------------------
    # 5. Final risk score
    # --------------------------------

    score = round(min(score, 100), 2)
    severity = _get_risk_level(score)

    # --------------------------------
    # 6. Financial exposure assessment
    # --------------------------------

    financial_fields = {
        "property_damage": "Property damage",
        "medical_expenses": "Medical expenses",
        "business_interruption": "Business interruption",
        "third_party_liability": "Third-party liability",
    }

    financial_components = {}
    supplied_amounts = []

    for field, label in financial_fields.items():
        amount = _validate_amount(
            financial_data.get(field),
            field,
        )

        if amount is not None:
            financial_components[field] = {
                "label": label,
                "amount": amount,
            }
            supplied_amounts.append(amount)

    currency = financial_data.get("currency")

    if currency is not None:
        if not isinstance(currency, str) or not currency.strip():
            raise ValueError("currency must be a non-empty string.")

        currency = currency.strip().upper()

    if supplied_amounts:
        estimated_exposure = round(sum(supplied_amounts), 2)

        exposure_status = (
            "estimated_from_supplied_components"
            if len(supplied_amounts) == len(financial_fields)
            else "partial_estimate"
        )
    else:
        estimated_exposure = None
        exposure_status = "insufficient_data"

    # --------------------------------
    # 7. Final response
    # --------------------------------

    return {
        "agent": "Insurance Agent",
        "status": "completed",

        "incident_assessment": {
            "incident_type": incident_type,
            "description": incident_description,
            "severity": severity,
        },

        "insurance_risk": {
            "risk_score": score,
            "risk_level": severity,
            "risk_factors": risk_factors,
        },

        "exposure_assessment": {
            "status": exposure_status,
            "estimated_exposure": estimated_exposure,
            "currency": currency,
            "components": financial_components,
            "assumptions": [
                "Only supplied financial amounts are included.",
                "Missing financial components are not assumed to be zero.",
                "The estimate is not an insurance claim approval.",
                "Policy limits, deductibles and exclusions are not assessed.",
            ],
        },

        "evidence_summary": {
            "site_risk_score": site_score,
            "compliance_concern_count": len(concerns),
            "checklist_review_count": len(review_required_checks),
            "safety_event_count": len(events),
            "safety_alert_count": len(alerts),
        },

        "requires_human_review": True,

        "limitations": [
            "This is a rule-based prototype, not an actuarial model.",
            "PPE observations do not prove an actual accident.",
            "A risk score does not represent claim probability.",
            "Financial exposure depends on supplied financial data.",
            "Policy coverage and legal liability are not determined.",
            "Final insurance decisions require qualified human review.",
        ],
    }
