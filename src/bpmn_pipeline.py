from __future__ import annotations

import re
from xml.sax.saxutils import escape
from typing import Literal

from llm import LLMProvider
from sub_agents import build_sub_agents
from supervisor import extract_bpmn_xml

BPMNComplexity = Literal["standard", "advanced"]


def is_bpmn_request(task: str) -> bool:
    """Detect prompts that should use the deterministic BPMN workflow."""

    task_lower = task.lower()
    return any(keyword in task_lower for keyword in ("bpmn", "process", "กระบวนการ", "ใบลา"))


def run_bpmn_pipeline(
    task: str,
    provider: LLMProvider = "openai",
    model: str | None = None,
    temperature: float = 0.2,
    complexity: BPMNComplexity = "advanced",
    refinement_rounds: int = 3,
) -> str:
    """Run the BPMN sub-agents in the intended order without supervisor tool-calling."""

    sub_agents = build_sub_agents(provider=provider, model=model, temperature=temperature)
    enriched_task = (
        f"{task}\n\n"
        "BPMN complexity requirements:\n"
        f"{_complexity_requirements(complexity)}"
    )

    process_spec = sub_agents["bpmn_analyst"].run(enriched_task)
    design = sub_agents["bpmn_designer"].run(
        "Original business requirement:\n"
        f"{task}\n\n"
        "Process specification:\n"
        f"{process_spec}\n\n"
        "Generate BPMN XML that satisfies all complexity requirements."
    )
    current = design

    for _ in range(refinement_rounds):
        bpmn_xml = extract_bpmn_xml(current) or current
        validation = sub_agents["bpmn_validator"].run(bpmn_xml)
        if '"is_valid": true' in validation.lower() or '"is_valid":true' in validation.lower():
            break

        current = sub_agents["bpmn_refiner"].run(
            "BPMN XML or design output:\n"
            f"{current}\n\n"
            "Validator feedback:\n"
            f"{validation}"
        )

    return extract_bpmn_xml(current) or build_fallback_bpmn_xml(task, complexity)


def build_fallback_bpmn_xml(task: str, complexity: BPMNComplexity = "advanced") -> str:
    """Create a valid BPMN fallback when the model output is not extractable XML."""

    process_name = "Leave Approval Process" if "ใบลา" in task else "Generated BPMN Process"
    process_id = _xml_id(process_name)

    if complexity == "standard":
        return _with_bpmn_prefix(_standard_fallback_xml(process_id, process_name))

    return _with_bpmn_prefix(_advanced_fallback_xml(process_id, process_name))


def _complexity_requirements(complexity: BPMNComplexity) -> str:
    if complexity == "standard":
        return (
            "- Include at least 2 actors or lanes.\n"
            "- Include one exclusive gateway for approval/rejection.\n"
            "- Include one exception path when required data is missing.\n"
            "- Include one start event, one or more end events, and valid sequence flows."
        )

    return (
        "- Include at least 3 lanes when the domain allows it, such as requester, manager, HR, "
        "system, or backup approver.\n"
        "- Include explicit happy path, rejection path, missing-document path, resubmission loop, "
        "and escalation path.\n"
        "- Include at least 2 exclusive gateways and at least 1 intermediate event or timer event.\n"
        "- Include user tasks/service tasks where appropriate, named with business-specific labels.\n"
        "- Include clear sequenceFlow names on conditional branches.\n"
        "- Include multiple end events where outcomes differ, such as approved, rejected, "
        "cancelled, or escalated.\n"
        "- Keep the XML BPMN 2.0 compatible and avoid vendor-specific extension elements."
    )


def _standard_fallback_xml(process_id: str, process_name: str) -> str:
    process_name = escape(process_name)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
             xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
             xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"
             xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
             id="defs_{process_id}"
             targetNamespace="http://example.com/bpmn">
  <process id="{process_id}" name="{process_name}" isExecutable="false">
    <laneSet id="laneSet_{process_id}">
      <lane id="lane_requester" name="Requester">
        <flowNodeRef>start_submit_leave</flowNodeRef>
        <flowNodeRef>task_submit_leave</flowNodeRef>
        <flowNodeRef>task_resubmit_documents</flowNodeRef>
      </lane>
      <lane id="lane_hr" name="HR">
        <flowNodeRef>task_check_documents</flowNodeRef>
        <flowNodeRef>gateway_documents_complete</flowNodeRef>
      </lane>
      <lane id="lane_manager" name="Manager">
        <flowNodeRef>task_manager_review</flowNodeRef>
        <flowNodeRef>gateway_manager_decision</flowNodeRef>
        <flowNodeRef>end_approved</flowNodeRef>
        <flowNodeRef>end_rejected</flowNodeRef>
      </lane>
    </laneSet>
    <startEvent id="start_submit_leave" name="Start leave request">
      <outgoing>flow_start_to_submit</outgoing>
    </startEvent>
    <userTask id="task_submit_leave" name="Submit leave request">
      <incoming>flow_start_to_submit</incoming>
      <outgoing>flow_submit_to_hr_check</outgoing>
    </userTask>
    <userTask id="task_check_documents" name="Check leave documents">
      <incoming>flow_submit_to_hr_check</incoming>
      <outgoing>flow_hr_check_to_doc_gateway</outgoing>
    </userTask>
    <exclusiveGateway id="gateway_documents_complete" name="Documents complete?">
      <incoming>flow_hr_check_to_doc_gateway</incoming>
      <outgoing>flow_documents_missing</outgoing>
      <outgoing>flow_documents_complete</outgoing>
    </exclusiveGateway>
    <userTask id="task_resubmit_documents" name="Resubmit missing documents">
      <incoming>flow_documents_missing</incoming>
      <outgoing>flow_resubmit_to_hr_check</outgoing>
    </userTask>
    <userTask id="task_manager_review" name="Manager reviews leave request">
      <incoming>flow_documents_complete</incoming>
      <outgoing>flow_review_to_decision</outgoing>
    </userTask>
    <exclusiveGateway id="gateway_manager_decision" name="Approve leave?">
      <incoming>flow_review_to_decision</incoming>
      <outgoing>flow_approved</outgoing>
      <outgoing>flow_rejected</outgoing>
    </exclusiveGateway>
    <endEvent id="end_approved" name="Leave approved">
      <incoming>flow_approved</incoming>
    </endEvent>
    <endEvent id="end_rejected" name="Leave rejected">
      <incoming>flow_rejected</incoming>
    </endEvent>
    <sequenceFlow id="flow_start_to_submit" sourceRef="start_submit_leave" targetRef="task_submit_leave"/>
    <sequenceFlow id="flow_submit_to_hr_check" sourceRef="task_submit_leave" targetRef="task_check_documents"/>
    <sequenceFlow id="flow_hr_check_to_doc_gateway" sourceRef="task_check_documents" targetRef="gateway_documents_complete"/>
    <sequenceFlow id="flow_documents_missing" name="Missing documents" sourceRef="gateway_documents_complete" targetRef="task_resubmit_documents"/>
    <sequenceFlow id="flow_resubmit_to_hr_check" name="Resubmitted" sourceRef="task_resubmit_documents" targetRef="task_check_documents"/>
    <sequenceFlow id="flow_documents_complete" name="Complete documents" sourceRef="gateway_documents_complete" targetRef="task_manager_review"/>
    <sequenceFlow id="flow_review_to_decision" sourceRef="task_manager_review" targetRef="gateway_manager_decision"/>
    <sequenceFlow id="flow_approved" name="Approved" sourceRef="gateway_manager_decision" targetRef="end_approved"/>
    <sequenceFlow id="flow_rejected" name="Rejected" sourceRef="gateway_manager_decision" targetRef="end_rejected"/>
  </process>
{_standard_di(process_id)}
</definitions>"""


def _advanced_fallback_xml(process_id: str, process_name: str) -> str:
    process_name = escape(process_name)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
             xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI"
             xmlns:dc="http://www.omg.org/spec/DD/20100524/DC"
             xmlns:di="http://www.omg.org/spec/DD/20100524/DI"
             id="defs_{process_id}"
             targetNamespace="http://example.com/bpmn">
  <process id="{process_id}" name="{process_name}" isExecutable="false">
    <laneSet id="laneSet_{process_id}">
      <lane id="lane_employee" name="Employee">
        <flowNodeRef>start_leave_request</flowNodeRef>
        <flowNodeRef>task_prepare_leave_request</flowNodeRef>
        <flowNodeRef>task_resubmit_missing_documents</flowNodeRef>
        <flowNodeRef>end_cancelled</flowNodeRef>
      </lane>
      <lane id="lane_hr" name="HR">
        <flowNodeRef>task_register_request</flowNodeRef>
        <flowNodeRef>task_check_documents</flowNodeRef>
        <flowNodeRef>gateway_documents_complete</flowNodeRef>
        <flowNodeRef>task_notify_missing_documents</flowNodeRef>
      </lane>
      <lane id="lane_manager" name="Manager">
        <flowNodeRef>task_manager_review</flowNodeRef>
        <flowNodeRef>gateway_manager_decision</flowNodeRef>
        <flowNodeRef>task_request_more_information</flowNodeRef>
      </lane>
      <lane id="lane_system" name="System">
        <flowNodeRef>event_wait_for_manager</flowNodeRef>
        <flowNodeRef>gateway_manager_available</flowNodeRef>
        <flowNodeRef>task_escalate_to_backup_approver</flowNodeRef>
        <flowNodeRef>task_record_decision</flowNodeRef>
        <flowNodeRef>task_notify_employee</flowNodeRef>
        <flowNodeRef>end_approved</flowNodeRef>
        <flowNodeRef>end_rejected</flowNodeRef>
        <flowNodeRef>end_escalated</flowNodeRef>
      </lane>
    </laneSet>
    <startEvent id="start_leave_request" name="Leave request initiated">
      <outgoing>flow_start_to_prepare</outgoing>
    </startEvent>
    <userTask id="task_prepare_leave_request" name="Prepare leave request and documents">
      <incoming>flow_start_to_prepare</incoming>
      <outgoing>flow_prepare_to_register</outgoing>
    </userTask>
    <serviceTask id="task_register_request" name="Register leave request">
      <incoming>flow_prepare_to_register</incoming>
      <outgoing>flow_register_to_check_docs</outgoing>
    </serviceTask>
    <userTask id="task_check_documents" name="HR checks leave documents">
      <incoming>flow_register_to_check_docs</incoming>
      <incoming>flow_resubmit_to_check_docs</incoming>
      <outgoing>flow_check_docs_to_gateway</outgoing>
    </userTask>
    <exclusiveGateway id="gateway_documents_complete" name="Documents complete?">
      <incoming>flow_check_docs_to_gateway</incoming>
      <outgoing>flow_docs_missing</outgoing>
      <outgoing>flow_docs_complete</outgoing>
    </exclusiveGateway>
    <userTask id="task_notify_missing_documents" name="Notify missing documents">
      <incoming>flow_docs_missing</incoming>
      <outgoing>flow_notify_to_resubmit</outgoing>
    </userTask>
    <userTask id="task_resubmit_missing_documents" name="Resubmit missing documents">
      <incoming>flow_notify_to_resubmit</incoming>
      <outgoing>flow_resubmit_to_check_docs</outgoing>
      <outgoing>flow_cancelled</outgoing>
    </userTask>
    <intermediateCatchEvent id="event_wait_for_manager" name="Wait for manager availability">
      <incoming>flow_docs_complete</incoming>
      <outgoing>flow_wait_to_available_gateway</outgoing>
      <timerEventDefinition/>
    </intermediateCatchEvent>
    <exclusiveGateway id="gateway_manager_available" name="Manager available within SLA?">
      <incoming>flow_wait_to_available_gateway</incoming>
      <outgoing>flow_manager_available</outgoing>
      <outgoing>flow_manager_unavailable</outgoing>
    </exclusiveGateway>
    <userTask id="task_manager_review" name="Manager reviews leave request">
      <incoming>flow_manager_available</incoming>
      <incoming>flow_more_info_to_review</incoming>
      <outgoing>flow_review_to_decision</outgoing>
    </userTask>
    <exclusiveGateway id="gateway_manager_decision" name="Manager decision">
      <incoming>flow_review_to_decision</incoming>
      <outgoing>flow_decision_approved</outgoing>
      <outgoing>flow_decision_rejected</outgoing>
      <outgoing>flow_decision_more_info</outgoing>
    </exclusiveGateway>
    <userTask id="task_request_more_information" name="Request more information">
      <incoming>flow_decision_more_info</incoming>
      <outgoing>flow_more_info_to_review</outgoing>
    </userTask>
    <serviceTask id="task_escalate_to_backup_approver" name="Escalate to backup approver">
      <incoming>flow_manager_unavailable</incoming>
      <outgoing>flow_escalated_to_end</outgoing>
    </serviceTask>
    <serviceTask id="task_record_decision" name="Record leave decision">
      <incoming>flow_decision_approved</incoming>
      <outgoing>flow_record_to_notify</outgoing>
    </serviceTask>
    <sendTask id="task_notify_employee" name="Notify employee of result">
      <incoming>flow_record_to_notify</incoming>
      <outgoing>flow_notify_to_approved</outgoing>
    </sendTask>
    <endEvent id="end_approved" name="Leave approved">
      <incoming>flow_notify_to_approved</incoming>
    </endEvent>
    <endEvent id="end_rejected" name="Leave rejected">
      <incoming>flow_decision_rejected</incoming>
    </endEvent>
    <endEvent id="end_escalated" name="Escalated to backup approver">
      <incoming>flow_escalated_to_end</incoming>
    </endEvent>
    <endEvent id="end_cancelled" name="Request cancelled">
      <incoming>flow_cancelled</incoming>
    </endEvent>
    <sequenceFlow id="flow_start_to_prepare" sourceRef="start_leave_request" targetRef="task_prepare_leave_request"/>
    <sequenceFlow id="flow_prepare_to_register" sourceRef="task_prepare_leave_request" targetRef="task_register_request"/>
    <sequenceFlow id="flow_register_to_check_docs" sourceRef="task_register_request" targetRef="task_check_documents"/>
    <sequenceFlow id="flow_check_docs_to_gateway" sourceRef="task_check_documents" targetRef="gateway_documents_complete"/>
    <sequenceFlow id="flow_docs_missing" name="Documents missing" sourceRef="gateway_documents_complete" targetRef="task_notify_missing_documents"/>
    <sequenceFlow id="flow_notify_to_resubmit" sourceRef="task_notify_missing_documents" targetRef="task_resubmit_missing_documents"/>
    <sequenceFlow id="flow_resubmit_to_check_docs" name="Documents resubmitted" sourceRef="task_resubmit_missing_documents" targetRef="task_check_documents"/>
    <sequenceFlow id="flow_docs_complete" name="Documents complete" sourceRef="gateway_documents_complete" targetRef="event_wait_for_manager"/>
    <sequenceFlow id="flow_wait_to_available_gateway" sourceRef="event_wait_for_manager" targetRef="gateway_manager_available"/>
    <sequenceFlow id="flow_manager_available" name="Manager available" sourceRef="gateway_manager_available" targetRef="task_manager_review"/>
    <sequenceFlow id="flow_manager_unavailable" name="Manager unavailable after SLA" sourceRef="gateway_manager_available" targetRef="task_escalate_to_backup_approver"/>
    <sequenceFlow id="flow_review_to_decision" sourceRef="task_manager_review" targetRef="gateway_manager_decision"/>
    <sequenceFlow id="flow_decision_approved" name="Approved" sourceRef="gateway_manager_decision" targetRef="task_record_decision"/>
    <sequenceFlow id="flow_decision_rejected" name="Rejected" sourceRef="gateway_manager_decision" targetRef="end_rejected"/>
    <sequenceFlow id="flow_decision_more_info" name="More information required" sourceRef="gateway_manager_decision" targetRef="task_request_more_information"/>
    <sequenceFlow id="flow_more_info_to_review" sourceRef="task_request_more_information" targetRef="task_manager_review"/>
    <sequenceFlow id="flow_escalated_to_end" sourceRef="task_escalate_to_backup_approver" targetRef="end_escalated"/>
    <sequenceFlow id="flow_record_to_notify" name="Approved decision recorded" sourceRef="task_record_decision" targetRef="task_notify_employee"/>
    <sequenceFlow id="flow_notify_to_approved" sourceRef="task_notify_employee" targetRef="end_approved"/>
    <sequenceFlow id="flow_cancelled" name="Requester cancels" sourceRef="task_resubmit_missing_documents" targetRef="end_cancelled"/>
  </process>
{_advanced_di(process_id)}
</definitions>"""


def _xml_id(text: str) -> str:
    return "".join(char.lower() if char.isalnum() else "_" for char in text).strip("_")


def _with_bpmn_prefix(xml: str) -> str:
    """Use explicit bpmn: tags for modelers that reject default BPMN namespaces."""

    xml = xml.replace(
        '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"',
        '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL"',
    )
    bpmn_tags = (
        "definitions",
        "process",
        "laneSet",
        "lane",
        "flowNodeRef",
        "startEvent",
        "userTask",
        "serviceTask",
        "sendTask",
        "exclusiveGateway",
        "intermediateCatchEvent",
        "timerEventDefinition",
        "endEvent",
        "sequenceFlow",
        "incoming",
        "outgoing",
    )
    for tag in bpmn_tags:
        xml = re.sub(rf"<{tag}(\s|>|/)", rf"<bpmn:{tag}\1", xml)
        xml = xml.replace(f"</{tag}>", f"</bpmn:{tag}>")
    return xml


def _standard_di(process_id: str) -> str:
    return f"""  <bpmndi:BPMNDiagram id="diagram_{process_id}">
    <bpmndi:BPMNPlane id="plane_{process_id}" bpmnElement="{process_id}">
      <bpmndi:BPMNShape id="shape_start_submit_leave" bpmnElement="start_submit_leave"><dc:Bounds x="120" y="120" width="36" height="36"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_task_submit_leave" bpmnElement="task_submit_leave"><dc:Bounds x="210" y="98" width="130" height="80"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_task_check_documents" bpmnElement="task_check_documents"><dc:Bounds x="400" y="98" width="140" height="80"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_gateway_documents_complete" bpmnElement="gateway_documents_complete" isMarkerVisible="true"><dc:Bounds x="600" y="113" width="50" height="50"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_task_resubmit_documents" bpmnElement="task_resubmit_documents"><dc:Bounds x="560" y="230" width="150" height="80"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_task_manager_review" bpmnElement="task_manager_review"><dc:Bounds x="720" y="98" width="150" height="80"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_gateway_manager_decision" bpmnElement="gateway_manager_decision" isMarkerVisible="true"><dc:Bounds x="930" y="113" width="50" height="50"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_end_approved" bpmnElement="end_approved"><dc:Bounds x="1060" y="80" width="36" height="36"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_end_rejected" bpmnElement="end_rejected"><dc:Bounds x="1060" y="170" width="36" height="36"/></bpmndi:BPMNShape>
      <bpmndi:BPMNEdge id="edge_flow_start_to_submit" bpmnElement="flow_start_to_submit"><di:waypoint x="156" y="138"/><di:waypoint x="210" y="138"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_submit_to_hr_check" bpmnElement="flow_submit_to_hr_check"><di:waypoint x="340" y="138"/><di:waypoint x="400" y="138"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_hr_check_to_doc_gateway" bpmnElement="flow_hr_check_to_doc_gateway"><di:waypoint x="540" y="138"/><di:waypoint x="600" y="138"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_documents_missing" bpmnElement="flow_documents_missing"><di:waypoint x="625" y="163"/><di:waypoint x="625" y="230"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_resubmit_to_hr_check" bpmnElement="flow_resubmit_to_hr_check"><di:waypoint x="560" y="270"/><di:waypoint x="470" y="270"/><di:waypoint x="470" y="178"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_documents_complete" bpmnElement="flow_documents_complete"><di:waypoint x="650" y="138"/><di:waypoint x="720" y="138"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_review_to_decision" bpmnElement="flow_review_to_decision"><di:waypoint x="870" y="138"/><di:waypoint x="930" y="138"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_approved" bpmnElement="flow_approved"><di:waypoint x="980" y="138"/><di:waypoint x="1020" y="138"/><di:waypoint x="1020" y="98"/><di:waypoint x="1060" y="98"/></bpmndi:BPMNEdge>
      <bpmndi:BPMNEdge id="edge_flow_rejected" bpmnElement="flow_rejected"><di:waypoint x="980" y="138"/><di:waypoint x="1020" y="138"/><di:waypoint x="1020" y="188"/><di:waypoint x="1060" y="188"/></bpmndi:BPMNEdge>
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>"""


def _advanced_di(process_id: str) -> str:
    shapes = {
        "start_leave_request": (120, 170, 36, 36),
        "task_prepare_leave_request": (210, 148, 150, 80),
        "task_register_request": (420, 148, 140, 80),
        "task_check_documents": (620, 148, 150, 80),
        "gateway_documents_complete": (830, 163, 50, 50),
        "task_notify_missing_documents": (780, 300, 150, 80),
        "task_resubmit_missing_documents": (540, 300, 170, 80),
        "event_wait_for_manager": (960, 170, 36, 36),
        "gateway_manager_available": (1080, 163, 50, 50),
        "task_manager_review": (1210, 148, 160, 80),
        "gateway_manager_decision": (1450, 163, 50, 50),
        "task_request_more_information": (1220, 300, 170, 80),
        "task_escalate_to_backup_approver": (1200, 20, 190, 80),
        "task_record_decision": (1580, 148, 150, 80),
        "task_notify_employee": (1790, 148, 150, 80),
        "end_approved": (2020, 170, 36, 36),
        "end_rejected": (1588, 300, 36, 36),
        "end_escalated": (1460, 42, 36, 36),
        "end_cancelled": (540, 430, 36, 36),
    }
    edges = {
        "flow_start_to_prepare": [(156, 188), (210, 188)],
        "flow_prepare_to_register": [(360, 188), (420, 188)],
        "flow_register_to_check_docs": [(560, 188), (620, 188)],
        "flow_check_docs_to_gateway": [(770, 188), (830, 188)],
        "flow_docs_missing": [(855, 213), (855, 300)],
        "flow_notify_to_resubmit": [(780, 340), (710, 340)],
        "flow_resubmit_to_check_docs": [(625, 300), (625, 250), (695, 250), (695, 228)],
        "flow_docs_complete": [(880, 188), (960, 188)],
        "flow_wait_to_available_gateway": [(996, 188), (1080, 188)],
        "flow_manager_available": [(1130, 188), (1210, 188)],
        "flow_manager_unavailable": [(1105, 163), (1105, 60), (1200, 60)],
        "flow_review_to_decision": [(1370, 188), (1450, 188)],
        "flow_decision_approved": [(1500, 188), (1580, 188)],
        "flow_decision_rejected": [(1475, 213), (1475, 318), (1588, 318)],
        "flow_decision_more_info": [(1475, 213), (1475, 340), (1390, 340)],
        "flow_more_info_to_review": [(1220, 340), (1170, 340), (1170, 228), (1210, 228)],
        "flow_escalated_to_end": [(1390, 60), (1460, 60)],
        "flow_record_to_notify": [(1730, 188), (1790, 188)],
        "flow_notify_to_approved": [(1940, 188), (2020, 188)],
        "flow_cancelled": [(625, 380), (625, 448), (576, 448)],
    }
    shape_xml = "\n".join(
        f'      <bpmndi:BPMNShape id="shape_{element_id}" bpmnElement="{element_id}">'
        f'<dc:Bounds x="{x}" y="{y}" width="{width}" height="{height}"/>'
        f"</bpmndi:BPMNShape>"
        for element_id, (x, y, width, height) in shapes.items()
    )
    edge_xml = "\n".join(
        f'      <bpmndi:BPMNEdge id="edge_{flow_id}" bpmnElement="{flow_id}">'
        + "".join(f'<di:waypoint x="{x}" y="{y}"/>' for x, y in waypoints)
        + "</bpmndi:BPMNEdge>"
        for flow_id, waypoints in edges.items()
    )
    return f"""  <bpmndi:BPMNDiagram id="diagram_{process_id}">
    <bpmndi:BPMNPlane id="plane_{process_id}" bpmnElement="{process_id}">
{shape_xml}
{edge_xml}
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>"""
