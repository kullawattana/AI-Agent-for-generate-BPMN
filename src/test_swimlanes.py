from __future__ import annotations

import xml.etree.ElementTree as ET

from main import complete_swimlanes


SAMPLE_BPMN = """<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
             xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/BPMNDI"
             xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"
             xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
             id="Defs_1" targetNamespace="http://example.com/bpmn">
  <process id="Process_1" isExecutable="true">
    <laneSet id="LaneSet_1">
      <lane id="Lane_Employee" name="Employee" />
      <lane id="Lane_Manager" name="Manager" />
    </laneSet>
    <startEvent id="StartEvent_1" name="Start" />
    <task id="Task_1" name="Submit Request" />
    <task id="Task_2" name="Review Request" />
    <endEvent id="EndEvent_1" name="End" />
    <sequenceFlow id="Flow_1" sourceRef="StartEvent_1" targetRef="Task_1" />
    <sequenceFlow id="Flow_2" sourceRef="Task_1" targetRef="Task_2" />
    <sequenceFlow id="Flow_3" sourceRef="Task_2" targetRef="EndEvent_1" />
  </process>
</definitions>
"""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def main() -> None:
    completed_xml = complete_swimlanes(SAMPLE_BPMN)
    root = ET.fromstring(completed_xml)
    process = next(child for child in root if _local_name(child.tag) == "process")
    lane_set = next(child for child in process if _local_name(child.tag) == "laneSet")
    lanes = [child for child in lane_set if _local_name(child.tag) == "lane"]

    assert len(lanes) == 2, "Expected 2 lanes"

    lane_refs = []
    for lane in lanes:
        refs = [ref.text for ref in lane if _local_name(ref.tag) == "flowNodeRef" and ref.text]
        assert refs, f"Lane {lane.get('id')} must not be empty"
        lane_refs.extend(refs)

    assert sorted(lane_refs) == ["EndEvent_1", "StartEvent_1", "Task_1", "Task_2"]

    diagram = next(child for child in root if _local_name(child.tag) == "BPMNDiagram")
    plane = next(child for child in diagram if _local_name(child.tag) == "BPMNPlane")
    lane_shapes = [
        shape
        for shape in plane
        if _local_name(shape.tag) == "BPMNShape" and shape.get("bpmnElement", "").startswith("Lane_")
    ]

    assert len(lane_shapes) == 2, "Expected 2 lane DI shapes"
    assert all(shape.get("isHorizontal") == "true" for shape in lane_shapes), "Lane DI must be horizontal"

    print("swimlane test passed")


if __name__ == "__main__":
    main()