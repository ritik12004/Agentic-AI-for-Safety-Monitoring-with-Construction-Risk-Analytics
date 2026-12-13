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
    value = item.get(key)

    if isinstance(value, str) and value.strip():
        return value.strip()

    return None


def run_safety_agent(detections):
    """
    Analyze YOLO detections and generate possible PPE events and alerts.
    These observations require human review.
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
                "Detection confidence must be between 0 and 1."
            )

        confidence = float(confidence)

        if confidence < CONFIDENCE_THRESHOLD:
            continue

        if label not in MISSING_PPE_CLASSES:
            continue

        event_id = str(uuid4())
        alert_id = str(uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()

        message = MISSING_PPE_CLASSES[label]

        zone_id = _optional_text(item, "zone_id")
        zone_name = _optional_text(item, "zone_name")
        worker_id = _optional_text(item, "worker_id")

        event = {
            "event_id": event_id,
            "event_type": "ppe_violation",
            "class": label,
            "ppe_class": label,
            "message": message,
            "confidence": round(confidence, 3),
            "timestamp": timestamp,
            "requires_human_review": True,
            "zone_id": zone_id,
            "zone_name": zone_name,
            "worker_id": worker_id,
        }

        alert = {
            "alert_id": alert_id,
            "event_id": event_id,
            "event_type": "ppe_violation",
            "class": label,
            "message": message,
            "confidence": round(confidence, 3),
            "status": "Open",
            "timestamp": timestamp,
            "requires_human_review": True,
            "zone_id": zone_id,
            "zone_name": zone_name,
            "worker_id": worker_id,
        }

        events.append(event)
        alerts.append(alert)

    affected_zones = sorted({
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
            "affected_zone_ids": affected_zones,
        },
        "note": (
            "These are AI-generated PPE observations based on detected "
            "labels. They do not confirm actual safety violations or "
            "identify individual workers. Human review is required."
        ),
    }


def run_safety_workflow(detections):
    """Backward-compatible workflow interface."""

    result = run_safety_agent(detections)
    alert_required = result["total_alerts"] > 0

    return {
        "safety_result": result,
        "findings": result["events"],
        "events": result["events"],
        "alerts": result["alerts"],
        "alert_required": alert_required,
        "decision": (
            "alert_required" if alert_required else "no_alert"
        ),
    }