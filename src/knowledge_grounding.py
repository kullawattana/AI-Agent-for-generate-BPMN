from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class KnowledgeRule:
    """Normative BPMN rule used for traceable review checks."""

    rule_id: str
    title: str
    description: str
    rationale: str
    check_hint: str


_RULES: tuple[KnowledgeRule, ...] = (
    KnowledgeRule(
        rule_id="KG-START-END",
        title="Process Has Start and End",
        description="A BPMN process should include at least one start event and one end event.",
        rationale="A process model is incomplete without clear entry and exit points.",
        check_hint="Check for bpmn:startEvent and bpmn:endEvent nodes.",
    ),
    KnowledgeRule(
        rule_id="KG-FLOW-REF",
        title="Sequence Flow References Resolve",
        description="Every sequenceFlow must reference existing sourceRef and targetRef elements.",
        rationale="Broken references make the model non-executable and ambiguous.",
        check_hint="Build a node ID set, then verify sourceRef and targetRef in each sequenceFlow.",
    ),
    KnowledgeRule(
        rule_id="KG-FLOW-DIRECTION",
        title="Flow Direction Compliance",
        description="Sequence-flow edges should follow the configured visual direction policy.",
        rationale="Consistent direction improves readability and reduces interpretation errors.",
        check_hint="Compare first and last waypoints of each BPMNEdge against expected direction.",
    ),
    KnowledgeRule(
        rule_id="KG-SWIMLANE",
        title="Swimlane Collaboration Structure",
        description="Requirement-level collaborative processes should include collaboration, participant, and lanes.",
        rationale="Role handoffs and ownership are core semantics for reviewable BPMN.",
        check_hint="Check for bpmn:collaboration, bpmn:participant, bpmn:laneSet, and bpmn:lane.",
    ),
    KnowledgeRule(
        rule_id="KG-DECISION-LABEL",
        title="Decision Branches Are Named",
        description="Conditional sequence flows from gateways should be named clearly.",
        rationale="Named branches improve auditability and process comprehension.",
        check_hint="Find outgoing sequenceFlow from gateway nodes and ensure non-empty names.",
    ),
    KnowledgeRule(
        rule_id="KG-EXCEPTION",
        title="Exception Path Presence",
        description="If requirements mention incomplete or invalid input, BPMN should model exception handling path(s).",
        rationale="Requirement-aware quality depends on explicit handling of failure cases.",
        check_hint="Search for exception-related labels such as missing/incomplete/rework/resubmit.",
    ),
    KnowledgeRule(
        rule_id="KG-TIMER-SLA",
        title="Timer/SLA Handling",
        description="If requirements mention SLA or delay limits, BPMN should contain timer handling.",
        rationale="Service-level constraints must be represented explicitly to be verifiable.",
        check_hint="Check for timerEventDefinition or timer-related event/task labels.",
    ),
    KnowledgeRule(
        rule_id="KG-ESCALATION",
        title="Escalation Path Handling",
        description="If requirements mention escalation, BPMN should show the escalation path and outcome.",
        rationale="Escalation is often a governance requirement with compliance impact.",
        check_hint="Search for escalate/escalation labels in tasks, flows, and end events.",
    ),
)


def get_bpmn_review_knowledge() -> list[dict[str, str]]:
    """Return serializable BPMN review rules for reports and experiment logs."""

    return [asdict(rule) for rule in _RULES]
