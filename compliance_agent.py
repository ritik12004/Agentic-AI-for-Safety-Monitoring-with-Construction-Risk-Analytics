
from collections.abc import Mapping
from math import isfinite


CONFIDENCE_THRESHOLD = 0.25

MISSING_PPE_CLASSES = {
    "NO-Hardhat": "Hardhat may be missing",
    "NO-Safety Vest": "Safety vest may be missing",
    "NO-Mask": "Mask may be missing",
}

REQUIRED_PPE_CLASSES = {
    "Hardhat",
    "Safety Vest",
    "Gloves",
    "Mask",
}

# Generic checklist: configurable for different clients and countries.
# These are screening checks, not legal compliance certifications.
DEFAULT_POLICY_CHECKLIST = [
    {
        "check_id": "PPE-001",
        "title": "Hardhat safety check",
        "evidence_classes": ["NO-Hardhat"],
    },
    {
        "check_id": "PPE-002",
        "title": "Safety vest check",
        "evidence_classes": ["NO-Safety Vest"],
    },
    {
        "check_id": "PPE-003",
        "title": "Face mask check",
        "evidence_classes": ["NO-Mask"],
    },
]


def run_compliance_agent(detections, policy_checklist=None):
    """
    Review detected PPE labels and configurable policy checks.

    This is a prototype screening tool.
    Final compliance decisions require human review.
    """

    if not isinstance(detections, list):
        raise ValueError("detections must be a list")

    if policy_checklist is None:
        policy_checklist = DEFAULT_POLICY_CHECKLIST

    if not isinstance(policy_checklist, list):
        raise ValueError("policy_checklist must be a list")

    concerns = []
    detected_ppe = set()
    valid_detections = []

    for item in detections:
        if not isinstance(item, Mapping):
            raise ValueError("Each detection must be a dictionary")

        label = item.get("class")
        confidence = item.get("confidence", 0)

        if not isinstance(label, str) or not label.strip():
            raise ValueError("Each detection must include a valid class name")

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError(
                "Detection confidence must be a finite number between 0 and 1"
            )

        if confidence < CONFIDENCE_THRESHOLD:
            continue

        detection = {
            "class": label,
            "confidence": round(float(confidence), 3),
        }
        valid_detections.append(detection)

        if label in MISSING_PPE_CLASSES:
            concerns.append({
                "type": "possible_missing_ppe",
                "class": label,
                "message": MISSING_PPE_CLASSES[label],
                "confidence": round(float(confidence), 3),
                "requires_human_review": True,
            })

        elif label in REQUIRED_PPE_CLASSES:
            detected_ppe.add(label)

    checklist_results = []

    for check in policy_checklist:
        if not isinstance(check, Mapping):
            raise ValueError("Each policy check must be a dictionary")

        check_id = check.get("check_id")
        title = check.get("title")
        evidence_classes = check.get("evidence_classes")

        if (
            not isinstance(check_id, str)
            or not check_id.strip()
            or not isinstance(title, str)
            or not title.strip()
            or not isinstance(evidence_classes, list)
            or not all(
                isinstance(label, str) and label.strip()
                for label in evidence_classes
            )
        ):
            raise ValueError("Invalid policy checklist entry")

        matched_evidence = [
            detection
            for detection in valid_detections
            if detection["class"] in evidence_classes
        ]

        checklist_results.append({
            "check_id": check_id,
            "title": title,
            "status": (
                "Review Required"
                if matched_evidence
                else "Not Assessed"
            ),
            "evidence": matched_evidence,
            "requires_human_review": True,
        })

    return {
        "agent": "Compliance Agent",
        "status": (
            "Review Required"
            if concerns
            else "No Issues Detected"
        ),
        "possible_concerns": concerns,
        "detected_ppe_classes": sorted(detected_ppe),
        "checklist_results": checklist_results,
        "note": (
            "This prototype reviews detected labels and configurable "
            "screening checks only. Absence of a detected violation does "
            "not establish compliance. Final decisions require human review."
        ),
    }
