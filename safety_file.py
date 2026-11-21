
from collections.abc import Mapping
from datetime import datetime, timezone
from math import isfinite
from uuid import uuid4


MISSING_PPE_CLASSES = {
    "NO-Hardhat": "Possible missing hardhat",
    "NO-Safety Vest": "Possible missing safety vest",
    "NO-Mask": "Possible missing mask",
}

CONFIDENCE_THRESHOLD = 0.25


def _optional_text(item, key):
    """Return optional metadata only when a non-empty string is supplied."""
    value = item.get(key)

    if isinstance(value, str) and value.strip():
        return value.strip()

    return None


# ---------------- Safety Agent ----------------

def run_safety_agent(detections):
    """
    Analyze YOLO detections and generate possible PPE events and alerts.

    Worker and zone metadata are used only when supplied by an
    upstream component. No worker identity or site zone is guessed.
    """

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    events = []
    alerts = []

    for item in detections:

        if not isinstance(item, Mapping):
            raise ValueError("Each detection must be a dictionary.")

        label = item.get("class")
        confidence = item.get("confidence", 0)

        if not isinstance(label, str):
            raise ValueError("Each detection must include a class name.")

        label = label.strip()

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not isfinite(float(confidence))
            or not 0 <= confidence <= 1
        ):
            raise ValueError(
                "Detection confidence must be a finite number between 0 and 1."
            )

        if confidence < CONFIDENCE_THRESHOLD:
            continue

        if label not in MISSING_PPE_CLASSES:
            continue

        event_id = str(uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()
        confidence_score = round(float(confidence), 3)

        zone_id = _optional_text(item, "zone_id")
        zone_name = _optional_text(item, "zone_name")
        worker_id = _optional_text(item, "worker_id")

        message = MISSING_PPE_CLASSES[label]

        event = {
            "event_id": event_id,
            "event_type": "ppe_violation",
            "class": label,
            "ppe_class": label,
            "message": message,
            "confidence": confidence_score,
            "timestamp": timestamp,
            "requires_human_review": True,
            "zone_id": zone_id,
            "zone_name": zone_name,
            "worker_id": worker_id,
        }

        alert = {
            "alert_id": str(uuid4()),
            "event_id": event_id,
            "message": message,
            "confidence": confidence_score,
            "status": "Open",
            "timestamp": timestamp,
            "requires_human_review": True,
            "zone_id": zone_id,
            "zone_name": zone_name,
            "worker_id": worker_id,
        }

        events.append(event)
        alerts.append(alert)

    zones_with_events = sorted({
        event["zone_id"]
        for event in events
        if event["zone_id"] is not None
    })

    return {
        "agent": "Safety Agent",
        "status": "completed",
        "total_events": len(events),
        "total_alerts": len(alerts),
        "events": events,
        "alerts": alerts,
        "analytics": {
            "ppe_violations": len(events),
            "open_alerts": len(alerts),
            "events_with_zone": sum(
                event["zone_id"] is not None
                for event in events
            ),
            "events_with_worker": sum(
                event["worker_id"] is not None
                for event in events
            ),
            "affected_zone_ids": zones_with_events,
        },
        "note": (
            "These are AI-generated PPE observations based on detected "
            "labels. They do not confirm an actual safety violation or "
            "identify individual workers. Zone and worker metadata are "
            "included only when supplied by an upstream component. "
            "Human review is required."
        ),
    }


# ---------------- Backward Compatibility ----------------

def run_safety_workflow(detections):
    """
    Compatibility wrapper for code using the previous function name.
    The LangGraph workflow is handled by backend/app_safety.py.
    """

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    result = run_safety_agent(detections)

    return {
        "safety_result": result,
        "findings": result["events"],
        "decision": (
            "pending_safety_review"
            if result["total_events"] > 0
            else "no_violation_detected"
        ),
    }
