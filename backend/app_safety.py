
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from safety_file import run_safety_agent


# ---------------- Safety Graph State ----------------

class SafetyState(TypedDict, total=False):
    detections: list
    findings: list
    safety_result: dict
    decision: str


# ---------------- Analyze Safety ----------------

def analyze_safety(state: SafetyState):
    """
    Analyze YOLO detections using the existing Safety Agent.
    """

    detections = state.get("detections", [])

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    result = run_safety_agent(detections)

    if not isinstance(result, dict):
        raise ValueError("Safety Agent must return a dictionary.")

    events = result.get("events", [])
    alerts = result.get("alerts", [])

    if not isinstance(events, list):
        raise ValueError("Safety Agent events must be a list.")

    if not isinstance(alerts, list):
        raise ValueError("Safety Agent alerts must be a list.")

    # Preserve the existing result structure for app.py
    result["events"] = events
    result["alerts"] = alerts

    return {
        "safety_result": result,
        "findings": events,
    }


# ---------------- Conditional Router ----------------

def decide_route(state: SafetyState):
    """
    Route workflow according to PPE findings.
    """

    if state.get("findings"):
        return "alert"

    return "no_finding"


# ---------------- Review Action ----------------

def create_review_state(state: SafetyState):
    """
    Mark generated PPE findings for human review.
    """

    return {
        "decision": "pending_safety_review"
    }


# ---------------- No Finding Action ----------------

def record_no_finding(state: SafetyState):
    """
    Record that no PPE violation was detected.
    """

    return {
        "decision": "no_violation_detected"
    }


# ---------------- Build Safety Graph ----------------

workflow = StateGraph(SafetyState)

workflow.add_node("analyze_safety", analyze_safety)
workflow.add_node("create_review_state", create_review_state)
workflow.add_node("record_no_finding", record_no_finding)

workflow.add_edge(START, "analyze_safety")

workflow.add_conditional_edges(
    "analyze_safety",
    decide_route,
    {
        "alert": "create_review_state",
        "no_finding": "record_no_finding",
    },
)

workflow.add_edge("create_review_state", END)
workflow.add_edge("record_no_finding", END)

safety_graph = workflow.compile()


# ---------------- Run Workflow ----------------

def run_safety_graph(detections: list):
    """
    Run detections through the conditional Safety Agent graph.
    """

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    return safety_graph.invoke({
        "detections": detections
    })
