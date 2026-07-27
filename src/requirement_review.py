from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re
from typing import Any
import xml.etree.ElementTree as ET

from knowledge_grounding import get_bpmn_review_knowledge


BPMN_NS = {"bpmn": "http://www.omg.org/spec/BPMN/20100524/MODEL"}
DI_NS = {
    "bpmndi": "http://www.omg.org/spec/BPMN/20100524/DI",
    "di": "http://www.omg.org/spec/DD/20100524/DI",
}


@dataclass(frozen=True)
class RequirementSignal:
    key: str
    description: str
    trigger_patterns: tuple[str, ...]


SIGNALS: tuple[RequirementSignal, ...] = (
    RequirementSignal(
        key="exception_missing_data",
        description="Requirement includes missing or incomplete data handling",
        trigger_patterns=("ไม่ครบ", "missing", "incomplete", "invalid data"),
    ),
    RequirementSignal(
        key="rejection_path",
        description="Requirement includes reject or decline outcome",
        trigger_patterns=("ปฏิเสธ", "reject", "decline", "ไม่อนุมัติ"),
    ),
    RequirementSignal(
        key="timer_sla",
        description="Requirement includes SLA/timer/deadline constraints",
        trigger_patterns=("sla", "timer", "deadline", "ภายใน", "ล่าช้า", "เกินเวลา"),
    ),
    RequirementSignal(
        key="escalation",
        description="Requirement includes escalation handling",
        trigger_patterns=("escalate", "escalation", "ยกระดับ", "ส่งต่อระดับสูง"),
    ),
    RequirementSignal(
        key="resubmission",
        description="Requirement includes rework or resubmission loop",
        trigger_patterns=("resubmit", "rework", "ส่งใหม่", "แก้ไขแล้วส่ง"),
    ),
)


KEYWORD_GROUPS = {
    "exception": ("missing", "incomplete", "ไม่ครบ", "ผิด", "error"),
    "reject": ("reject", "rejected", "ปฏิเสธ", "ไม่อนุมัติ"),
    "timer": ("sla", "timer", "deadline", "timeout", "ล่าช้า", "เกินเวลา"),
    "escalation": ("escalate", "escalation", "ยกระดับ", "backup approver"),
    "resubmit": ("resubmit", "rework", "resub", "ส่งใหม่", "แก้ไข"),
}


def generate_requirement_review(
    requirement_text: str,
    bpmn_xml: str,
    complexity: str,
    expected_direction: str = "left-to-right",
) -> dict[str, Any]:
    """Create a requirement-aware BPMN review report for research and quality tracking."""

    parsed = _parse_bpmn(bpmn_xml)
    if not parsed["parse_ok"]:
        return {
            "parse_ok": False,
            "overall_score": 0.0,
            "summary": "BPMN XML is not parseable; requirement-aware review could not run.",
            "requirement_items": [],
            "rule_checks": [],
            "improvement_actions": [
                "Fix XML syntax errors before running requirement-aware review.",
            ],
            "knowledge_base": get_bpmn_review_knowledge(),
        }

    requirement_items = _requirement_items(requirement_text)
    signal_hits = _signal_hits(requirement_items)

    rule_checks = [
        _check_start_end(parsed),
        _check_flow_references(parsed),
        _check_direction_compliance(parsed, expected_direction),
        _check_swimlane_structure(parsed, complexity),
        _check_gateway_branch_names(parsed),
        _check_optional_signal("KG-EXCEPTION", signal_hits, "exception_missing_data", _detect_exception_path(parsed)),
        _check_optional_signal("KG-TIMER-SLA", signal_hits, "timer_sla", _detect_timer_path(parsed)),
        _check_optional_signal("KG-ESCALATION", signal_hits, "escalation", _detect_escalation_path(parsed)),
    ]

    requirement_eval = _evaluate_requirement_items(requirement_items, parsed)
    all_items = len(requirement_eval)
    passed_items = sum(1 for item in requirement_eval if item["status"] == "covered")

    must_pass_checks = [check for check in rule_checks if check["required"]]
    passed_checks = sum(1 for check in must_pass_checks if check["passed"])
    score = 0.0
    if must_pass_checks:
        score += (passed_checks / len(must_pass_checks)) * 70.0
    if all_items:
        score += (passed_items / all_items) * 30.0

    improvements = _build_improvements(rule_checks, requirement_eval, complexity)

    return {
        "parse_ok": True,
        "overall_score": round(score, 2),
        "summary": _summary_text(score, passed_checks, len(must_pass_checks), passed_items, all_items),
        "model_metrics": {
            "lanes": parsed["lane_count"],
            "events": parsed["event_count"],
            "tasks": parsed["task_count"],
            "gateways": parsed["gateway_count"],
            "sequence_flows": parsed["flow_count"],
            "direction_compliance_rate": parsed["direction_compliance_rate"],
        },
        "requirement_items": requirement_eval,
        "rule_checks": rule_checks,
        "improvement_actions": improvements,
        "knowledge_base": get_bpmn_review_knowledge(),
    }


def _parse_bpmn(xml_text: str) -> dict[str, Any]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return {"parse_ok": False, "error": str(exc)}

    nodes = []
    node_ids: set[str] = set()
    for tag in (
        "startEvent",
        "endEvent",
        "task",
        "userTask",
        "serviceTask",
        "manualTask",
        "sendTask",
        "businessRuleTask",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "intermediateCatchEvent",
        "intermediateThrowEvent",
    ):
        for element in root.findall(f".//bpmn:{tag}", BPMN_NS):
            node_id = (element.get("id") or "").strip()
            if node_id:
                node_ids.add(node_id)
            nodes.append(
                {
                    "tag": tag,
                    "id": node_id,
                    "name": (element.get("name") or "").strip().lower(),
                }
            )

    flows = []
    for flow in root.findall(".//bpmn:sequenceFlow", BPMN_NS):
        flows.append(
            {
                "id": (flow.get("id") or "").strip(),
                "name": (flow.get("name") or "").strip().lower(),
                "source": (flow.get("sourceRef") or "").strip(),
                "target": (flow.get("targetRef") or "").strip(),
            }
        )

    lanes = root.findall(".//bpmn:lane", BPMN_NS)
    lane_names = [((lane.get("name") or "").strip().lower()) for lane in lanes]
    edge_vectors = _extract_edge_vectors(root)

    return {
        "parse_ok": True,
        "root": root,
        "nodes": nodes,
        "node_ids": node_ids,
        "flows": flows,
        "lane_count": len(lanes),
        "event_count": sum(1 for node in nodes if "Event" in node["tag"]),
        "task_count": sum(1 for node in nodes if "Task" in node["tag"] or node["tag"] == "task"),
        "gateway_count": sum(1 for node in nodes if "Gateway" in node["tag"]),
        "flow_count": len(flows),
        "lane_names": lane_names,
        "has_collaboration": root.find(".//bpmn:collaboration", BPMN_NS) is not None,
        "has_participant": root.find(".//bpmn:participant", BPMN_NS) is not None,
        "has_lane_set": root.find(".//bpmn:laneSet", BPMN_NS) is not None,
        "timer_count": len(root.findall(".//bpmn:timerEventDefinition", BPMN_NS)),
        "edge_vectors": edge_vectors,
        "direction_compliance_rate": 0.0,
    }


def _extract_edge_vectors(root: ET.Element) -> list[dict[str, Any]]:
    vectors: list[dict[str, Any]] = []
    for edge in root.findall(".//bpmndi:BPMNEdge", DI_NS):
        flow_id = (edge.get("bpmnElement") or "").strip()
        waypoints = edge.findall("di:waypoint", DI_NS)
        if len(waypoints) < 2:
            continue
        first = waypoints[0]
        last = waypoints[-1]
        try:
            x1 = float(first.get("x", "0"))
            y1 = float(first.get("y", "0"))
            x2 = float(last.get("x", "0"))
            y2 = float(last.get("y", "0"))
        except ValueError:
            continue
        vectors.append(
            {
                "flow_id": flow_id,
                "dx": x2 - x1,
                "dy": y2 - y1,
            }
        )
    return vectors


def _requirement_items(text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    cleaned = re.sub(r"\s+", " ", text.strip())

    actor_phrase = _extract_actor_phrase(cleaned)
    if actor_phrase:
        items.append({"id": "R-ACTOR", "type": "role", "text": actor_phrase})

    for signal in SIGNALS:
        if _contains_any(cleaned.lower(), signal.trigger_patterns):
            items.append({"id": f"R-{signal.key.upper()}", "type": "behavior", "text": signal.description})

    if not items:
        items.append({"id": "R-GENERAL", "type": "general", "text": "General process should preserve requirement intent"})

    return items


def _extract_actor_phrase(text: str) -> str:
    thai_match = re.search(r"มี([^\n\.]+)", text)
    if thai_match:
        phrase = thai_match.group(1)
        phrase = re.split(r"ครอบคลุม|โดย|และการ", phrase)[0]
        if len(phrase.strip()) > 3:
            return f"Actors include: {phrase.strip()}"

    en_match = re.search(r"(?:with|including) ([^\n\.]+)", text, flags=re.IGNORECASE)
    if en_match:
        phrase = en_match.group(1)
        if len(phrase.strip()) > 3:
            return f"Actors include: {phrase.strip()}"

    return ""


def _signal_hits(items: list[dict[str, str]]) -> set[str]:
    hits: set[str] = set()
    for item in items:
        for signal in SIGNALS:
            if signal.description == item["text"]:
                hits.add(signal.key)
    return hits


def _check_start_end(parsed: dict[str, Any]) -> dict[str, Any]:
    starts = sum(1 for node in parsed["nodes"] if node["tag"] == "startEvent")
    ends = sum(1 for node in parsed["nodes"] if node["tag"] == "endEvent")
    passed = starts >= 1 and ends >= 1
    return {
        "rule_id": "KG-START-END",
        "required": True,
        "passed": passed,
        "evidence": f"startEvent={starts}, endEvent={ends}",
        "notes": "" if passed else "Add at least one startEvent and one endEvent.",
    }


def _check_flow_references(parsed: dict[str, Any]) -> dict[str, Any]:
    unresolved = []
    node_ids = parsed["node_ids"]
    for flow in parsed["flows"]:
        if not flow["source"] or not flow["target"]:
            unresolved.append(flow["id"] or "(missing-id)")
            continue
        if flow["source"] not in node_ids or flow["target"] not in node_ids:
            unresolved.append(flow["id"] or "(missing-id)")

    passed = len(unresolved) == 0
    return {
        "rule_id": "KG-FLOW-REF",
        "required": True,
        "passed": passed,
        "evidence": "all sequenceFlow references resolve" if passed else f"unresolved flows: {', '.join(unresolved)}",
        "notes": "" if passed else "Fix sourceRef/targetRef to point to existing node IDs.",
    }


def _check_direction_compliance(parsed: dict[str, Any], expected_direction: str) -> dict[str, Any]:
    vectors: list[dict[str, Any]] = parsed.get("edge_vectors", [])
    if not vectors:
        parsed["direction_compliance_rate"] = 0.0
        return {
            "rule_id": "KG-FLOW-DIRECTION",
            "required": True,
            "passed": False,
            "evidence": "No BPMN DI edge waypoints found",
            "notes": "Add BPMNEdge waypoints so direction policy can be verified.",
        }

    tolerance = 1.0
    loop_pattern = re.compile(r"resubmit|rework|loop|back|more_info", flags=re.IGNORECASE)
    directional_vectors = [
        edge
        for edge in vectors
        if abs(float(edge["dx"])) > tolerance and not loop_pattern.search(str(edge.get("flow_id", "")))
    ]

    if not directional_vectors:
        parsed["direction_compliance_rate"] = 0.0
        return {
            "rule_id": "KG-FLOW-DIRECTION",
            "required": True,
            "passed": False,
            "evidence": "No directional edges available for policy check",
            "notes": "Ensure BPMN DI edges contain horizontal movement for main process flow.",
        }

    if expected_direction == "right-to-left":
        compliant = [float(edge["dx"]) < -tolerance for edge in directional_vectors]
    else:
        compliant = [float(edge["dx"]) > tolerance for edge in directional_vectors]

    hit = sum(1 for ok in compliant if ok)
    total = len(compliant)
    rate = hit / total if total else 0.0
    parsed["direction_compliance_rate"] = round(rate, 4)
    passed = rate >= 0.9
    return {
        "rule_id": "KG-FLOW-DIRECTION",
        "required": True,
        "passed": passed,
        "evidence": f"expected={expected_direction}, compliant_edges={hit}/{total}, rate={rate:.2f}",
        "notes": "" if passed else "Re-route BPMNEdge waypoints to follow the configured direction policy.",
    }


def _check_swimlane_structure(parsed: dict[str, Any], complexity: str) -> dict[str, Any]:
    min_lanes = 3 if complexity == "advanced" else 2
    passed = (
        parsed["has_collaboration"]
        and parsed["has_participant"]
        and parsed["has_lane_set"]
        and parsed["lane_count"] >= min_lanes
    )
    return {
        "rule_id": "KG-SWIMLANE",
        "required": True,
        "passed": passed,
        "evidence": (
            f"collaboration={parsed['has_collaboration']}, participant={parsed['has_participant']}, "
            f"laneSet={parsed['has_lane_set']}, lanes={parsed['lane_count']}"
        ),
        "notes": "" if passed else f"Ensure collaboration/participant/laneSet and at least {min_lanes} lanes.",
    }


def _check_gateway_branch_names(parsed: dict[str, Any]) -> dict[str, Any]:
    gateway_ids = {node["id"] for node in parsed["nodes"] if "Gateway" in node["tag"]}
    if not gateway_ids:
        return {
            "rule_id": "KG-DECISION-LABEL",
            "required": False,
            "passed": True,
            "evidence": "No gateway found.",
            "notes": "Not applicable.",
        }

    outgoing_by_source: dict[str, list[dict[str, str]]] = defaultdict(list)
    for flow in parsed["flows"]:
        outgoing_by_source[flow["source"]].append(flow)

    missing_names = []
    for gateway_id in gateway_ids:
        for flow in outgoing_by_source.get(gateway_id, []):
            if not flow["name"]:
                missing_names.append(flow["id"] or "(missing-id)")

    passed = len(missing_names) == 0
    return {
        "rule_id": "KG-DECISION-LABEL",
        "required": True,
        "passed": passed,
        "evidence": "all conditional branches are named" if passed else f"unnamed branch flows: {', '.join(missing_names)}",
        "notes": "" if passed else "Name each outgoing branch from gateway nodes.",
    }


def _check_optional_signal(
    rule_id: str,
    signal_hits: set[str],
    signal_key: str,
    detector_result: tuple[bool, str],
) -> dict[str, Any]:
    if signal_key not in signal_hits:
        return {
            "rule_id": rule_id,
            "required": False,
            "passed": True,
            "evidence": "Not required by detected requirements.",
            "notes": "Not applicable.",
        }

    passed, evidence = detector_result
    return {
        "rule_id": rule_id,
        "required": True,
        "passed": passed,
        "evidence": evidence,
        "notes": "" if passed else "Required behavior not found in BPMN labels/structure.",
    }


def _detect_exception_path(parsed: dict[str, Any]) -> tuple[bool, str]:
    labels = _all_labels(parsed)
    matched = _contains_any(labels, KEYWORD_GROUPS["exception"]) or _contains_any(labels, KEYWORD_GROUPS["resubmit"])
    return matched, "exception/rework labels detected" if matched else "No exception/rework labels detected"


def _detect_timer_path(parsed: dict[str, Any]) -> tuple[bool, str]:
    labels = _all_labels(parsed)
    matched = parsed["timer_count"] > 0 or _contains_any(labels, KEYWORD_GROUPS["timer"])
    return matched, f"timerEventDefinition={parsed['timer_count']}" if matched else "No timer/SLA evidence found"


def _detect_escalation_path(parsed: dict[str, Any]) -> tuple[bool, str]:
    labels = _all_labels(parsed)
    matched = _contains_any(labels, KEYWORD_GROUPS["escalation"])
    return matched, "escalation labels detected" if matched else "No escalation labels detected"


def _evaluate_requirement_items(items: list[dict[str, str]], parsed: dict[str, Any]) -> list[dict[str, str]]:
    evaluated: list[dict[str, str]] = []
    labels = _all_labels(parsed)

    for item in items:
        item_id = item["id"]
        text = item["text"]
        if item_id == "R-ACTOR":
            status = "covered" if parsed["lane_count"] >= 2 else "missing"
            evidence = f"lane_count={parsed['lane_count']}"
        elif "EXCEPTION" in item_id:
            matched = _contains_any(labels, KEYWORD_GROUPS["exception"]) or _contains_any(labels, KEYWORD_GROUPS["resubmit"])
            status = "covered" if matched else "missing"
            evidence = "exception/resubmit labels found" if matched else "missing exception labels"
        elif "REJECTION" in item_id:
            matched = _contains_any(labels, KEYWORD_GROUPS["reject"])
            status = "covered" if matched else "missing"
            evidence = "rejection labels found" if matched else "missing rejection labels"
        elif "TIMER_SLA" in item_id:
            matched = parsed["timer_count"] > 0 or _contains_any(labels, KEYWORD_GROUPS["timer"])
            status = "covered" if matched else "missing"
            evidence = "timer/SLA evidence found" if matched else "missing timer/SLA evidence"
        elif "ESCALATION" in item_id:
            matched = _contains_any(labels, KEYWORD_GROUPS["escalation"])
            status = "covered" if matched else "missing"
            evidence = "escalation labels found" if matched else "missing escalation labels"
        elif "RESUBMISSION" in item_id:
            matched = _contains_any(labels, KEYWORD_GROUPS["resubmit"])
            status = "covered" if matched else "missing"
            evidence = "resubmission labels found" if matched else "missing rework loop labels"
        else:
            status = "covered"
            evidence = "generic requirement cannot be measured directly"

        evaluated.append(
            {
                "id": item_id,
                "type": item["type"],
                "text": text,
                "status": status,
                "evidence": evidence,
            }
        )

    return evaluated


def _build_improvements(rule_checks: list[dict[str, Any]], requirements: list[dict[str, str]], complexity: str) -> list[str]:
    actions = [check["notes"] for check in rule_checks if check["required"] and not check["passed"] and check["notes"]]
    for item in requirements:
        if item["status"] != "missing":
            continue
        actions.append(f"Add BPMN elements to satisfy requirement item {item['id']}: {item['text']}.")

    if complexity == "advanced" and actions:
        actions.append(
            "For advanced mode, ensure at least one timer/SLA path, one exception path, and multiple end outcomes where applicable."
        )

    if not actions:
        actions.append("No mandatory gaps detected. Validate with human reviewer for semantic quality.")

    deduped = []
    seen = set()
    for action in actions:
        if action not in seen:
            seen.add(action)
            deduped.append(action)
    return deduped


def _summary_text(score: float, passed_checks: int, total_checks: int, passed_items: int, total_items: int) -> str:
    return (
        f"Requirement-aware review score {score:.2f}/100, "
        f"mandatory rule checks passed {passed_checks}/{total_checks}, "
        f"requirement items covered {passed_items}/{total_items}."
    )


def _all_labels(parsed: dict[str, Any]) -> str:
    names = [node["name"] for node in parsed["nodes"] if node["name"]]
    names.extend(flow["name"] for flow in parsed["flows"] if flow["name"])
    names.extend(name for name in parsed["lane_names"] if name)
    return " ".join(names).lower()


def _contains_any(text: str, patterns: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(pattern.lower() in lowered for pattern in patterns)
