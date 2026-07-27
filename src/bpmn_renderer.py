from __future__ import annotations

import json
import re
from typing import Any, Literal
from xml.sax.saxutils import escape

from bpmn_normalizer import normalize_bpmn_xml

FlowDirection = Literal["left-to-right", "right-to-left"]


def render_bpmn_from_spec(
    spec_text: str,
    fallback_task: str,
    direction: FlowDirection = "left-to-right",
) -> str | None:
    """Render valid BPMN swimlane XML from an AI-generated process spec."""

    spec = _extract_json_object(spec_text)
    if not spec:
        return None

    process_name = _as_text(spec.get("process_name")) or _derive_process_name(fallback_task)
    lanes = _extract_lanes(spec)
    if not lanes:
        lanes = ["Requester", "Approver", "Operations"]

    nodes = _build_nodes(spec, lanes)
    if len(nodes) < 3:
        return None

    process_id = _id(process_name)
    flow_ids = [f"flow_{index:02d}" for index in range(1, len(nodes))]
    lane_refs = {lane: [] for lane in lanes}
    for node in nodes:
        lane_refs.setdefault(node["lane"], []).append(node["id"])

    xml = _render_xml(process_id, process_name, lanes, lane_refs, nodes, flow_ids, direction)
    return normalize_bpmn_xml(xml)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    candidates = [
        match.strip()
        for match in re.findall(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    ]
    candidates.append(text.strip())

    for candidate in candidates:
        parsed = _loads_json(candidate)
        if isinstance(parsed, dict):
            return parsed

        start = candidate.find("{")
        end = candidate.rfind("}")
        if start >= 0 and end > start:
            parsed = _loads_json(candidate[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
    return None


def _loads_json(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _extract_lanes(spec: dict[str, Any]) -> list[str]:
    lanes = _names_from_items(spec.get("lanes"))
    if lanes:
        return lanes
    return _names_from_items(spec.get("actors"))


def _names_from_items(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    names: list[str] = []
    for item in items:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = _as_text(item.get("name") or item.get("actor") or item.get("role"))
        else:
            name = ""
        if name and name not in names:
            names.append(name)
    return names


def _build_nodes(spec: dict[str, Any], lanes: list[str]) -> list[dict[str, str]]:
    nodes: list[dict[str, str]] = [
        {"id": "start_event", "type": "startEvent", "name": "Start", "lane": lanes[0]},
    ]

    step_items = spec.get("steps")
    if isinstance(step_items, list):
        for index, step in enumerate(step_items, start=1):
            name = _item_name(step) or f"Step {index}"
            lane = _item_lane(step, lanes, index)
            nodes.append(
                {
                    "id": _unique_id(_id(name), {node["id"] for node in nodes}),
                    "type": "userTask",
                    "name": name,
                    "lane": lane,
                }
            )

    for collection_name in ("decisions", "exceptions", "escalations"):
        items = spec.get(collection_name)
        if not isinstance(items, list):
            continue
        for index, item in enumerate(items, start=1):
            name = _item_name(item) or f"{collection_name.title()} {index}"
            lane = _item_lane(item, lanes, len(nodes))
            node_type = "exclusiveGateway" if collection_name == "decisions" else "userTask"
            nodes.append(
                {
                    "id": _unique_id(_id(name), {node["id"] for node in nodes}),
                    "type": node_type,
                    "name": name,
                    "lane": lane,
                }
            )

    nodes.append({"id": "end_event", "type": "endEvent", "name": "End", "lane": lanes[-1]})
    return nodes


def _render_xml(
    process_id: str,
    process_name: str,
    lanes: list[str],
    lane_refs: dict[str, list[str]],
    nodes: list[dict[str, str]],
    flow_ids: list[str],
    direction: FlowDirection,
) -> str:
    lane_xml = "\n".join(_render_lane(index, lane, lane_refs.get(lane, [])) for index, lane in enumerate(lanes))
    node_xml = "\n".join(_render_node(index, node, nodes, flow_ids) for index, node in enumerate(nodes))
    flow_xml = "\n".join(
        f'    <bpmn:sequenceFlow id="{flow_id}" sourceRef="{nodes[index]["id"]}" targetRef="{nodes[index + 1]["id"]}"/>'
        for index, flow_id in enumerate(flow_ids)
    )
    di_xml = _render_di(process_id, lanes, nodes, flow_ids, direction)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"
                  xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
                  xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"
                  xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
                  id="defs_{process_id}"
                  targetNamespace="http://example.com/bpmn">
  <bpmn:collaboration id="collaboration_{process_id}">
    <bpmn:participant id="participant_{process_id}" name="{escape(process_name)}" processRef="{process_id}"/>
  </bpmn:collaboration>
  <bpmn:process id="{process_id}" name="{escape(process_name)}" isExecutable="false">
    <bpmn:laneSet id="laneSet_{process_id}">
{lane_xml}
    </bpmn:laneSet>
{node_xml}
{flow_xml}
  </bpmn:process>
{di_xml}
</bpmn:definitions>"""


def _render_lane(index: int, lane: str, refs: list[str]) -> str:
    ref_xml = "\n".join(f"        <bpmn:flowNodeRef>{ref}</bpmn:flowNodeRef>" for ref in refs)
    return f"""      <bpmn:lane id="lane_{index + 1}" name="{escape(lane)}">
{ref_xml}
      </bpmn:lane>"""


def _render_node(index: int, node: dict[str, str], nodes: list[dict[str, str]], flow_ids: list[str]) -> str:
    incoming = f"\n      <bpmn:incoming>{flow_ids[index - 1]}</bpmn:incoming>" if index > 0 else ""
    outgoing = f"\n      <bpmn:outgoing>{flow_ids[index]}</bpmn:outgoing>" if index < len(nodes) - 1 else ""
    tag = node["type"]
    marker = ' gatewayDirection="Diverging"' if tag == "exclusiveGateway" else ""
    return f"""    <bpmn:{tag} id="{node["id"]}" name="{escape(node["name"])}"{marker}>{incoming}{outgoing}
    </bpmn:{tag}>"""


def _render_di(
    process_id: str,
    lanes: list[str],
    nodes: list[dict[str, str]],
    flow_ids: list[str],
    direction: FlowDirection,
) -> str:
    lane_height = 150
    top = 60
    left = 100
    width = max(1200, 220 + len(nodes) * 180)
    lane_index = {lane: index for index, lane in enumerate(lanes)}
    positions: dict[str, tuple[int, int, int, int]] = {}
    for index, node in enumerate(nodes):
        lane_y = top + lane_index.get(node["lane"], 0) * lane_height
        if direction == "right-to-left":
            x = left + width - 180 - index * 180
        else:
            x = left + 120 + index * 180
        if node["type"] in ("startEvent", "endEvent"):
            positions[node["id"]] = (x, lane_y + 57, 36, 36)
        elif node["type"] == "exclusiveGateway":
            positions[node["id"]] = (x, lane_y + 50, 50, 50)
        else:
            positions[node["id"]] = (x, lane_y + 35, 135, 80)

    lane_shapes = "\n".join(
        f'      <bpmndi:BPMNShape id="shape_lane_{index + 1}" bpmnElement="lane_{index + 1}" isHorizontal="true">'
        f'<dc:Bounds x="{left}" y="{top + index * lane_height}" width="{width}" height="{lane_height}"/>'
        f"</bpmndi:BPMNShape>"
        for index, _ in enumerate(lanes)
    )
    node_shapes = "\n".join(
        f'      <bpmndi:BPMNShape id="shape_{node_id}" bpmnElement="{node_id}">'
        f'<dc:Bounds x="{x}" y="{y}" width="{w}" height="{h}"/>'
        f"</bpmndi:BPMNShape>"
        for node_id, (x, y, w, h) in positions.items()
    )
    edge_shapes = "\n".join(
        _render_edge(flow_id, nodes[index]["id"], nodes[index + 1]["id"], positions, direction)
        for index, flow_id in enumerate(flow_ids)
    )
    height = len(lanes) * lane_height
    return f"""  <bpmndi:BPMNDiagram id="diagram_{process_id}">
    <bpmndi:BPMNPlane id="plane_{process_id}" bpmnElement="collaboration_{process_id}">
      <bpmndi:BPMNShape id="shape_participant_{process_id}" bpmnElement="participant_{process_id}" isHorizontal="true"><dc:Bounds x="70" y="{top}" width="{width + 30}" height="{height}"/></bpmndi:BPMNShape>
{lane_shapes}
{node_shapes}
{edge_shapes}
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>"""


def _render_edge(
    flow_id: str,
    source_id: str,
    target_id: str,
    positions: dict[str, tuple[int, int, int, int]],
    direction: FlowDirection,
) -> str:
    sx, sy, sw, sh = positions[source_id]
    tx, ty, _tw, th = positions[target_id]
    if direction == "right-to-left":
        start = (sx, sy + sh // 2)
        end = (tx + _tw, ty + th // 2)
    else:
        start = (sx + sw, sy + sh // 2)
        end = (tx, ty + th // 2)
    mid_x = (start[0] + end[0]) // 2
    return (
        f'      <bpmndi:BPMNEdge id="edge_{flow_id}" bpmnElement="{flow_id}">'
        f'<di:waypoint x="{start[0]}" y="{start[1]}"/>'
        f'<di:waypoint x="{mid_x}" y="{start[1]}"/>'
        f'<di:waypoint x="{mid_x}" y="{end[1]}"/>'
        f'<di:waypoint x="{end[0]}" y="{end[1]}"/>'
        f"</bpmndi:BPMNEdge>"
    )


def _item_name(item: Any) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        return _as_text(item.get("name") or item.get("step") or item.get("description"))
    return ""


def _item_lane(item: Any, lanes: list[str], index: int) -> str:
    if isinstance(item, dict):
        actor = _as_text(item.get("actor") or item.get("lane") or item.get("role"))
        if actor:
            for lane in lanes:
                if actor == lane or actor in lane or lane in actor:
                    return lane
    return lanes[index % len(lanes)]


def _derive_process_name(task: str) -> str:
    return "Generated BPMN Process" if len(task) > 80 else task


def _as_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _id(text: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]+", "_", text.lower()).strip("_")
    return value or "node"


def _unique_id(base: str, existing: set[str]) -> str:
    candidate = base
    counter = 2
    while candidate in existing:
        candidate = f"{base}_{counter}"
        counter += 1
    return candidate
