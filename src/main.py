from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from dotenv import load_dotenv
from supervisor import build_supervisor, extract_bpmn_xml, extract_final_output


BPMN_MODEL_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
BPMNDI_NS = "http://www.omg.org/spec/BPMN/20100524/DI"
LEGACY_BPMNDI_NS = "http://www.omg.org/spec/BPMN/20100524/BPMNDI"
DC_NS = "http://www.omg.org/spec/DD/20100524/DC"
DI_NS = "http://www.omg.org/spec/DD/20100524/DI"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"


def _q(namespace: str, tag: str) -> str:
    return f"{{{namespace}}}{tag}"


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _namespace_uri(tag: str) -> str | None:
    if tag.startswith("{") and "}" in tag:
        return tag[1:].split("}", 1)[0]
    return None


def normalize_bpmn_xml_namespaces(bpmn_xml: str) -> str:
    """Best-effort fix for undeclared BPMN-related prefixes from model output."""

    # Convert the common but invalid legacy BPMNDI URI to the standard BPMN DI URI.
    bpmn_xml = bpmn_xml.replace(LEGACY_BPMNDI_NS, BPMNDI_NS)

    definitions_match = re.search(r"<[^\s:>]*:?definitions\b[^>]*>", bpmn_xml, flags=re.IGNORECASE)
    if not definitions_match:
        return bpmn_xml

    opening_tag = definitions_match.group(0)
    additions: list[str] = []

    def maybe_add(prefix: str, uri: str, marker: str) -> None:
        if marker in bpmn_xml and f"xmlns:{prefix}=" not in opening_tag:
            additions.append(f' xmlns:{prefix}="{uri}"')

    maybe_add("bpmndi", BPMNDI_NS, "bpmndi:")
    maybe_add("dc", DC_NS, "dc:")
    maybe_add("di", DI_NS, "di:")
    maybe_add("bpmn", BPMN_MODEL_NS, "bpmn:")
    maybe_add("xsi", XSI_NS, "xsi:")

    if not additions:
        return bpmn_xml

    fixed_opening_tag = opening_tag[:-1] + "".join(additions) + ">"
    return bpmn_xml.replace(opening_tag, fixed_opening_tag, 1)


def _flow_node_children(process: ET.Element) -> list[ET.Element]:
    flow_node_types = {
        "startEvent",
        "endEvent",
        "task",
        "userTask",
        "serviceTask",
        "manualTask",
        "scriptTask",
        "businessRuleTask",
        "receiveTask",
        "sendTask",
        "callActivity",
        "subProcess",
        "exclusiveGateway",
        "parallelGateway",
        "inclusiveGateway",
        "eventBasedGateway",
        "complexGateway",
        "intermediateCatchEvent",
        "intermediateThrowEvent",
    }
    return [child for child in list(process) if _local_name(child.tag) in flow_node_types]


def _flow_node_ids(lane: ET.Element) -> list[str]:
    refs = []
    for ref in lane.findall(_q(BPMN_MODEL_NS, "flowNodeRef")):
        if ref.text:
            refs.append(ref.text)
    return refs


def _sequence_flows(process: ET.Element) -> list[ET.Element]:
    return [child for child in list(process) if _local_name(child.tag) == "sequenceFlow"]


def _remove_duplicate_sequence_flows(process: ET.Element) -> None:
    """Remove exact duplicate sequence flows that can produce overlapping edges."""
    seen: set[tuple[str, str, str]] = set()
    for flow in _sequence_flows(process):
        source_ref = flow.get("sourceRef", "")
        target_ref = flow.get("targetRef", "")
        name = flow.get("name", "")
        key = (source_ref, target_ref, name)
        if key in seen:
            process.remove(flow)
            continue
        seen.add(key)


def _find_flow_node_by_id(process: ET.Element, node_id: str) -> ET.Element | None:
    for node in _flow_node_children(process):
        if node.get("id") == node_id:
            return node
    return None


def _next_id(process: ET.Element, prefix: str) -> str:
    used_ids = {child.get("id") for child in list(process) if child.get("id")}
    index = 1
    while f"{prefix}_{index}" in used_ids:
        index += 1
    return f"{prefix}_{index}"


def _cleanup_process_extensions(process: ET.Element) -> None:
    """Remove noisy/non-standard fields that break clean rendering in modelers."""
    for lane_set in [child for child in process if _local_name(child.tag) == "laneSet"]:
        for lane in [child for child in lane_set if _local_name(child.tag) == "lane"]:
            for lane_child in list(lane):
                if _local_name(lane_child.tag) in {"childLaneSet", "partitionElement"}:
                    lane.remove(lane_child)

    for node in _flow_node_children(process):
        if "lane" in node.attrib:
            del node.attrib["lane"]


def _promote_tasks_to_user_tasks(process: ET.Element, lane_by_node: dict[str, int]) -> None:
    """Map generic task to userTask when lane-assigned human work is detected."""
    human_hints = ["request", "review", "approve", "hr", "employee", "manager", "พนักงาน", "อนุมัติ", "หัวหน้างาน", "ลา"]
    for node in list(process):
        if _local_name(node.tag) != "task":
            continue

        node_id = node.get("id", "")
        node_name = _normalize_text(node.get("name"))
        is_human = node_id in lane_by_node or any(hint in node_name for hint in human_hints)
        if not is_human:
            continue

        node.tag = _q(BPMN_MODEL_NS, "userTask")


def _enrich_gateway_decisions(process: ET.Element) -> None:
    """Add default and simple condition labels for binary exclusive decisions."""
    for gateway in [node for node in _flow_node_children(process) if _local_name(node.tag) == "exclusiveGateway"]:
        outgoing_flows = [
            flow
            for flow in _sequence_flows(process)
            if flow.get("sourceRef") == gateway.get("id")
        ]
        if len(outgoing_flows) != 2:
            continue

        flow_a, flow_b = outgoing_flows
        target_a = _find_flow_node_by_id(process, flow_a.get("targetRef", ""))
        target_b = _find_flow_node_by_id(process, flow_b.get("targetRef", ""))

        target_a_is_end = target_a is not None and _local_name(target_a.tag) == "endEvent"
        target_b_is_end = target_b is not None and _local_name(target_b.tag) == "endEvent"
        if not (target_a_is_end or target_b_is_end):
            continue

        approved_flow = flow_a
        denied_flow = flow_b
        if target_a_is_end and target_b_is_end:
            name_a = _normalize_text(target_a.get("name")) if target_a is not None else ""
            name_b = _normalize_text(target_b.get("name")) if target_b is not None else ""
            if "den" in name_a or "reject" in name_a or "ไม่" in name_a:
                approved_flow = flow_b
                denied_flow = flow_a

        if not approved_flow.get("name"):
            approved_flow.set("name", "Approved")
        if not denied_flow.get("name"):
            denied_flow.set("name", "Denied")

        if not gateway.get("default"):
            gateway.set("default", denied_flow.get("id", ""))

        has_condition = any(_local_name(child.tag) == "conditionExpression" for child in list(approved_flow))
        if not has_condition:
            condition = ET.SubElement(
                approved_flow,
                _q(BPMN_MODEL_NS, "conditionExpression"),
                {_q(XSI_NS, "type"): "tFormalExpression"},
            )
            condition.text = "= approved = true"


def _ensure_approval_gateway(
    process: ET.Element,
    lane_node_ids: list[list[str]],
    lane_by_node: dict[str, int],
) -> None:
    """Create a gateway split for approval workflows when the model returns a linear flow."""

    if any(_local_name(node.tag) == "exclusiveGateway" for node in _flow_node_children(process)):
        return

    candidate_task = None
    for node in _flow_node_children(process):
        if _local_name(node.tag) not in {"task", "userTask"}:
            continue
        node_name = _normalize_text(node.get("name"))
        if any(token in node_name for token in ["approve", "review", "อนุมัติ", "พิจารณา"]):
            candidate_task = node
            break

    if candidate_task is None or not candidate_task.get("id"):
        return

    outgoing_from_candidate = [
        flow for flow in _sequence_flows(process) if flow.get("sourceRef") == candidate_task.get("id")
    ]
    if len(outgoing_from_candidate) != 1:
        return

    incoming_to_candidate = [
        flow for flow in _sequence_flows(process) if flow.get("targetRef") == candidate_task.get("id")
    ]
    if not incoming_to_candidate:
        return

    original_flow = outgoing_from_candidate[0]
    approved_target_id = original_flow.get("targetRef")
    if not approved_target_id:
        return

    gateway_id = _next_id(process, "Gateway")
    denied_end_id = _next_id(process, "EndEvent")
    approved_flow_id = _next_id(process, "Flow")
    denied_flow_id = _next_id(process, "Flow")

    gateway = ET.Element(_q(BPMN_MODEL_NS, "exclusiveGateway"), {"id": gateway_id, "name": "Is Request Approved?"})
    gateway.set("default", denied_flow_id)

    children = list(process)
    insert_at = children.index(candidate_task) + 1
    process.insert(insert_at, gateway)

    original_flow.set("targetRef", gateway_id)

    approved_flow = ET.SubElement(
        process,
        _q(BPMN_MODEL_NS, "sequenceFlow"),
        {
            "id": approved_flow_id,
            "name": "Approved",
            "sourceRef": gateway_id,
            "targetRef": approved_target_id,
        },
    )
    condition = ET.SubElement(
        approved_flow,
        _q(BPMN_MODEL_NS, "conditionExpression"),
        {_q(XSI_NS, "type"): "tFormalExpression"},
    )
    condition.text = "= approved = true"

    denied_end = ET.SubElement(
        process,
        _q(BPMN_MODEL_NS, "endEvent"),
        {"id": denied_end_id, "name": "Leave Denied"},
    )

    ET.SubElement(
        process,
        _q(BPMN_MODEL_NS, "sequenceFlow"),
        {
            "id": denied_flow_id,
            "name": "Denied",
            "sourceRef": gateway_id,
            "targetRef": denied_end_id,
        },
    )

    lane_index = lane_by_node.get(candidate_task.get("id", ""), 0)
    for node_id in [gateway_id, denied_end_id]:
        lane_by_node[node_id] = lane_index
        if node_id not in lane_node_ids[lane_index]:
            lane_node_ids[lane_index].append(node_id)


def _normalize_text(value: str | None) -> str:
    return (value or "").strip().lower()


def _find_lane_by_name_match(node: ET.Element, lane_names: list[str]) -> int | None:
    text = f"{_normalize_text(node.get('id'))} {_normalize_text(node.get('name'))}"
    if not text.strip():
        return None

    for lane_index, lane_name in enumerate(lane_names):
        lane_text = lane_name.strip()
        if lane_text and lane_text in text:
            return lane_index

    role_hints = {
        "employee": ["employee", "submit", "fill", "request", "พนักงาน", "ยื่น"],
        "manager": ["manager", "supervisor", "review", "approve", "หัวหน้างาน", "อนุมัติ"],
        "hr": ["hr", "human resource", "personnel", "บุคคล", "ทรัพยากรบุคคล"],
    }
    for lane_index, lane_name in enumerate(lane_names):
        for role, hints in role_hints.items():
            if role in lane_name and any(hint in text for hint in hints):
                return lane_index

    return None


def _shape_bounds(shape: ET.Element) -> tuple[float, float, float, float] | None:
    bounds = shape.find(_q(DC_NS, "Bounds"))
    if bounds is None:
        return None
    try:
        return (
            float(bounds.get("x", "0")),
            float(bounds.get("y", "0")),
            float(bounds.get("width", "0")),
            float(bounds.get("height", "0")),
        )
    except ValueError:
        return None


def complete_swimlanes(bpmn_xml: str) -> str:
    """Fill missing lane ownership and BPMN DI so swimlanes render completely."""

    try:
        root = ET.fromstring(bpmn_xml)
    except ET.ParseError:
        return bpmn_xml

    ET.register_namespace("", BPMN_MODEL_NS)
    ET.register_namespace("bpmndi", BPMNDI_NS)
    ET.register_namespace("dc", DC_NS)
    ET.register_namespace("di", DI_NS)
    ET.register_namespace("xsi", XSI_NS)

    process = next((child for child in root if _local_name(child.tag) == "process"), None)
    if process is None:
        return bpmn_xml

    lane_set = next((child for child in process if _local_name(child.tag) == "laneSet"), None)
    if lane_set is None:
        return bpmn_xml

    lanes = [child for child in lane_set if _local_name(child.tag) == "lane"]
    if not lanes:
        return bpmn_xml

    flow_nodes = _flow_node_children(process)
    if not flow_nodes:
        return bpmn_xml

    _remove_duplicate_sequence_flows(process)
    flows = _sequence_flows(process)

    predecessors: dict[str, list[str]] = {}
    for flow in flows:
        source_ref = flow.get("sourceRef")
        target_ref = flow.get("targetRef")
        if not source_ref or not target_ref:
            continue
        predecessors.setdefault(target_ref, []).append(source_ref)

    lane_node_ids: list[list[str]] = [_flow_node_ids(lane)[:] for lane in lanes]
    assigned_ids = {node_id for ids in lane_node_ids for node_id in ids}
    missing_nodes = [node for node in flow_nodes if node.get("id") and node.get("id") not in assigned_ids]
    lane_names = [_normalize_text(lane.get("name")) for lane in lanes]

    lane_by_node: dict[str, int] = {}
    for lane_index, node_ids in enumerate(lane_node_ids):
        for node_id in node_ids:
            lane_by_node[node_id] = lane_index

    for node in missing_nodes:
        node_id = node.get("id")
        if node_id:
            name_match_lane = _find_lane_by_name_match(node, lane_names)
            if name_match_lane is not None:
                lane_index = name_match_lane
            else:
                pred_lanes = [lane_by_node[pred] for pred in predecessors.get(node_id, []) if pred in lane_by_node]
                if pred_lanes:
                    lane_index = max(set(pred_lanes), key=pred_lanes.count)
                else:
                    lane_index = min(range(len(lanes)), key=lambda idx: len(lane_node_ids[idx]))
            lane_node_ids[lane_index].append(node_id)
            lane_by_node[node_id] = lane_index

    empty_lane_indexes = [idx for idx, ids in enumerate(lane_node_ids) if not ids]
    for empty_index in empty_lane_indexes:
        donor_index = max(range(len(lane_node_ids)), key=lambda idx: len(lane_node_ids[idx]))
        donor_ids = lane_node_ids[donor_index]
        if len(donor_ids) <= 1:
            continue

        movable_id = next((nid for nid in reversed(donor_ids) if not nid.lower().startswith("startevent")), donor_ids[-1])
        donor_ids.remove(movable_id)
        lane_node_ids[empty_index].append(movable_id)
        lane_by_node[movable_id] = empty_index

    _cleanup_process_extensions(process)
    _promote_tasks_to_user_tasks(process, lane_by_node)
    _ensure_approval_gateway(process, lane_node_ids, lane_by_node)
    _enrich_gateway_decisions(process)

    for lane, node_ids in zip(lanes, lane_node_ids):
        existing_refs = set(_flow_node_ids(lane))
        for node_id in node_ids:
            if node_id in existing_refs:
                continue
            ref = ET.SubElement(lane, _q(BPMN_MODEL_NS, "flowNodeRef"))
            ref.text = node_id

    # Hoist misplaced BPMNDiagram elements (some model outputs put them under process).
    nested_diagrams = [child for child in list(process) if _local_name(child.tag) == "BPMNDiagram"]
    for nested_diagram in nested_diagrams:
        process.remove(nested_diagram)
        root.append(nested_diagram)

    root_diagrams = [child for child in root if _local_name(child.tag) == "BPMNDiagram"]
    diagram = next((child for child in root_diagrams if _namespace_uri(child.tag) == BPMNDI_NS), None)
    if diagram is None:
        diagram = root_diagrams[0] if root_diagrams else None
    if diagram is None:
        diagram = ET.SubElement(root, _q(BPMNDI_NS, "BPMNDiagram"), {"id": "BPMNDiagram_1"})

    plane = next(
        (
            child
            for child in diagram
            if _local_name(child.tag) == "BPMNPlane"
            and child.get("bpmnElement") == process.get("id", "Process_1")
        ),
        None,
    )
    if plane is None:
        plane = next((child for child in diagram if _local_name(child.tag) == "BPMNPlane"), None)
    if plane is None:
        plane = ET.SubElement(
            diagram,
            _q(BPMNDI_NS, "BPMNPlane"),
            {"id": "BPMNPlane_1", "bpmnElement": process.get("id", "Process_1")},
        )

    # Rebuild diagram content for stable rendering.
    for child in list(plane):
        if _local_name(child.tag) in {"BPMNShape", "BPMNEdge", "BPMNLabel"}:
            plane.remove(child)

    lane_left = 80
    lane_top = 80
    lane_height = 160
    node_x_start = 140
    node_x_step = 170
    task_width = 140
    task_height = 80
    event_size = 36
    gateway_size = 50

    ordered_nodes = [node for node in flow_nodes if node.get("id")]
    lane_width = max(900, 220 + max(0, len(ordered_nodes) - 1) * node_x_step + 220)

    for lane_index, lane in enumerate(lanes):
        lane_id = lane.get("id")
        if not lane_id:
            continue
        lane_shape = ET.SubElement(
            plane,
            _q(BPMNDI_NS, "BPMNShape"),
            {"id": f"{lane_id}_di", "bpmnElement": lane_id, "isHorizontal": "true"},
        )
        ET.SubElement(
            lane_shape,
            _q(DC_NS, "Bounds"),
            {
                "x": str(lane_left),
                "y": str(lane_top + lane_index * lane_height),
                "width": str(lane_width),
                "height": str(lane_height),
            },
        )

    node_bounds: dict[str, tuple[float, float, float, float]] = {}
    for index, node in enumerate(ordered_nodes):
        node_id = node.get("id")
        if not node_id:
            continue
        lane_index = lane_by_node.get(node_id, 0)
        tag_name = _local_name(node.tag)

        if tag_name in {"startEvent", "endEvent"}:
            width = event_size
            height = event_size
        elif tag_name.endswith("Gateway"):
            width = gateway_size
            height = gateway_size
        else:
            width = task_width
            height = task_height

        x = node_x_start + index * node_x_step
        y = lane_top + lane_index * lane_height + (lane_height - height) / 2

        shape_attrs = {"id": f"{node_id}_di", "bpmnElement": node_id}
        if tag_name.endswith("Gateway"):
            shape_attrs["isMarkerVisible"] = "true"
        shape = ET.SubElement(plane, _q(BPMNDI_NS, "BPMNShape"), shape_attrs)
        ET.SubElement(
            shape,
            _q(DC_NS, "Bounds"),
            {"x": str(int(x)), "y": str(int(y)), "width": str(width), "height": str(height)},
        )
        node_bounds[node_id] = (x, y, width, height)

    for flow in flows:
        flow_id = flow.get("id")
        source_id = flow.get("sourceRef")
        target_id = flow.get("targetRef")
        if not flow_id or not source_id or not target_id:
            continue
        source_bounds = node_bounds.get(source_id)
        target_bounds = node_bounds.get(target_id)
        if source_bounds is None or target_bounds is None:
            continue

        source_x, source_y, source_w, source_h = source_bounds
        target_x, target_y, target_w, target_h = target_bounds
        source_right_x = source_x + source_w
        source_mid_y = source_y + source_h / 2
        target_left_x = target_x
        target_mid_y = target_y + target_h / 2

        edge = ET.SubElement(
            plane,
            _q(BPMNDI_NS, "BPMNEdge"),
            {"id": f"{flow_id}_di", "bpmnElement": flow_id},
        )

        same_lane = abs(source_mid_y - target_mid_y) < 1
        if same_lane:
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(source_right_x)), "y": str(int(source_mid_y))})
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(target_left_x)), "y": str(int(target_mid_y))})
        else:
            bend_x = source_right_x + 40
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(source_right_x)), "y": str(int(source_mid_y))})
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(bend_x)), "y": str(int(source_mid_y))})
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(bend_x)), "y": str(int(target_mid_y))})
            ET.SubElement(edge, _q(DI_NS, "waypoint"), {"x": str(int(target_left_x)), "y": str(int(target_mid_y))})

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def main() -> None:
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to your environment or .env file.")

    parser = argparse.ArgumentParser(description="LangChain Supervisor Agent with BPMN multi-agent support")
    parser.add_argument("task", nargs="+", help="Task prompt for the agent")
    parser.add_argument("--model", default="gpt-4o-mini", help="OpenAI model name")
    parser.add_argument("--temperature", type=float, default=0.2, help="Model temperature")
    parser.add_argument("--quiet", action="store_true", help="Disable verbose agent logs")
    parser.add_argument(
        "--save-bpmn",
        nargs="?",
        const="flow.bpmn",
        default=None,
        help="Save BPMN XML to a .bpmn file. Optional path (default: flow.bpmn).",
    )
    args = parser.parse_args()

    supervisor = build_supervisor(model=args.model, temperature=args.temperature, verbose=not args.quiet)
    user_task = " ".join(args.task)
    result = supervisor.invoke({"messages": [{"role": "user", "content": user_task}]})
    output = extract_final_output(result)
    bpmn_xml = extract_bpmn_xml(output)
    if bpmn_xml:
        bpmn_xml = normalize_bpmn_xml_namespaces(bpmn_xml)
        bpmn_xml = complete_swimlanes(bpmn_xml)

    if bpmn_xml and args.save_bpmn:
        output_path = Path(args.save_bpmn)
        if output_path.suffix.lower() != ".bpmn":
            output_path = output_path.with_suffix(".bpmn")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(bpmn_xml, encoding="utf-8")

    print(bpmn_xml if bpmn_xml else output)


if __name__ == "__main__":
    main()
