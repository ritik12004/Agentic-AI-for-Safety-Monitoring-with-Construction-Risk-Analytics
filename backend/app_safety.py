from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from safety_file import run_safety_agent


class SafetyState(TypedDict, total=False):
    detections: list
    findings: list
    alerts: list
    safety_result: dict
    decision: str


def analyze_safety(state: SafetyState):
    """Analyze YOLO detections using the Safety Agent."""

    detections = state.get("detections", [])

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    result = run_safety_agent(detections)

    events = result.get("events", [])
    alerts = result.get("alerts", [])

    if not isinstance(events, list):
        raise ValueError("Safety Agent events must be a list.")

    if not isinstance(alerts, list):
        raise ValueError("Safety Agent alerts must be a list.")

    return {
        "safety_result": result,
        "findings": events,
        "alerts": alerts,
    }


def decide_route(state: SafetyState):
    """Choose the next workflow node."""

    if state.get("findings"):
        return "alert"

    return "no_finding"


def create_review_state(state: SafetyState):
    """Mark PPE findings for human review."""

    return {
        "decision": "pending_safety_review"
    }


def record_no_finding(state: SafetyState):
    """Record that no PPE violation was detected."""

    return {
        "decision": "no_violation_detected"
    }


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


def run_safety_graph(detections: list):
    """Execute the conditional Safety Agent graph."""

    if not isinstance(detections, list):
        raise ValueError("Detections must be provided as a list.")

    return safety_graph.invoke({
        "detections": detections
    })