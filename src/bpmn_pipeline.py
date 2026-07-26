from __future__ import annotations

import re
from xml.sax.saxutils import escape
from typing import Literal

from llm import LLMProvider
from bpmn_renderer import render_bpmn_from_spec
from sub_agents import build_sub_agents
from supervisor import extract_bpmn_xml
from bpmn_normalizer import normalize_bpmn_xml

BPMNComplexity = Literal["standard", "advanced"]
BPMNFallbackMode = Literal["never", "auto", "always"]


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
    fallback: BPMNFallbackMode = "auto",
    refinement_rounds: int = 3,
) -> str:
    """Run the BPMN sub-agents in the intended order without supervisor tool-calling."""

    if fallback == "always":
        return build_fallback_bpmn_xml(task, complexity)

    sub_agents = build_sub_agents(provider=provider, model=model, temperature=temperature)
    enriched_task = (
        f"{task}\n\n"
        "BPMN complexity requirements:\n"
        f"{_complexity_requirements(complexity)}"
    )

    process_spec = sub_agents["bpmn_analyst"].run(enriched_task)
    rendered_from_spec = render_bpmn_from_spec(process_spec, task)
    if rendered_from_spec:
        return rendered_from_spec
    if provider == "nvidia-nim" and fallback == "auto":
        return build_fallback_bpmn_xml(task, complexity)

    output_format_instruction = (
        "Return only one fenced ```xml code block containing complete BPMN XML. "
        "Do not wrap it in JSON. "
        if provider == "nvidia-nim"
        else "Return JSON only with keys: process_name, bpmn_xml, assumptions, warnings. "
    )
    design = sub_agents["bpmn_designer"].run(
        "Original business requirement:\n"
        f"{task}\n\n"
        "Process specification:\n"
        f"{process_spec}\n\n"
        "Generate BPMN XML that satisfies all complexity requirements.\n"
        f"{output_format_instruction}"
    )
    initial_bpmn_xml = _extract_normalized_bpmn_xml(design)
    if not initial_bpmn_xml:
        if fallback == "auto":
            return build_fallback_bpmn_xml(task, complexity)
        return design

    if provider == "nvidia-nim":
        return initial_bpmn_xml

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

    bpmn_xml = _extract_normalized_bpmn_xml(current)
    if bpmn_xml:
        return bpmn_xml
    if fallback == "auto":
        return build_fallback_bpmn_xml(task, complexity)
    return current


def _extract_normalized_bpmn_xml(text: str) -> str | None:
    bpmn_xml = extract_bpmn_xml(text)
    if not bpmn_xml:
        return None
    return normalize_bpmn_xml(bpmn_xml)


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
        "- Generate swimlanes from the actors. The output must include collaboration, "
        "participant, laneSet, lane, and BPMN DI shapes for participant and each lane.\n"
        "- Use explicit bpmn: prefixes for BPMN model elements, including bpmn:definitions.\n"
        "- Include one exclusive gateway for approval/rejection.\n"
            "- Include one exception path when required data is missing.\n"
            "- Include one start event, one or more end events, and valid sequence flows."
        )

    return (
        "- Include at least 3 lanes when the domain allows it, such as requester, manager, HR, "
        "system, or backup approver.\n"
        "- Generate a real swimlane diagram, not only tasks assigned by name. The XML must include "
        "bpmn:collaboration, bpmn:participant processRef, bpmn:laneSet, bpmn:lane, "
        "bpmndi:BPMNShape for the participant pool, and bpmndi:BPMNShape for every lane.\n"
        "- The BPMNDiagram plane should reference the collaboration id so the pool and lanes render.\n"
        "- Use explicit bpmn: prefixes for BPMN model elements, including bpmn:definitions.\n"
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
  <collaboration id="collaboration_{process_id}">
    <participant id="participant_{process_id}" name="{process_name}" processRef="{process_id}"/>
  </collaboration>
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
  <collaboration id="collaboration_{process_id}">
    <participant id="participant_{process_id}" name="{process_name}" processRef="{process_id}"/>
  </collaboration>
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
        "collaboration",
        "participant",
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
    <bpmndi:BPMNPlane id="plane_{process_id}" bpmnElement="collaboration_{process_id}">
      <bpmndi:BPMNShape id="shape_participant_{process_id}" bpmnElement="participant_{process_id}" isHorizontal="true"><dc:Bounds x="70" y="60" width="1080" height="330"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_requester" bpmnElement="lane_requester" isHorizontal="true"><dc:Bounds x="100" y="60" width="1050" height="120"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_hr" bpmnElement="lane_hr" isHorizontal="true"><dc:Bounds x="100" y="180" width="1050" height="110"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_manager" bpmnElement="lane_manager" isHorizontal="true"><dc:Bounds x="100" y="290" width="1050" height="100"/></bpmndi:BPMNShape>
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
        "start_leave_request": (130, 87, 36, 36),
        "task_prepare_leave_request": (220, 65, 150, 80),
        "task_resubmit_missing_documents": (1020, 65, 170, 80),
        "end_cancelled": (1260, 87, 36, 36),
        "task_register_request": (430, 205, 140, 80),
        "task_check_documents": (630, 205, 150, 80),
        "gateway_documents_complete": (840, 220, 50, 50),
        "task_notify_missing_documents": (960, 205, 150, 80),
        "task_manager_review": (1160, 335, 160, 80),
        "gateway_manager_decision": (1400, 350, 50, 50),
        "task_request_more_information": (1160, 385, 170, 80),
        "event_wait_for_manager": (1020, 542, 36, 36),
        "gateway_manager_available": (1120, 535, 50, 50),
        "task_escalate_to_backup_approver": (1240, 515, 190, 80),
        "task_record_decision": (1550, 515, 150, 80),
        "task_notify_employee": (1760, 515, 150, 80),
        "end_approved": (1990, 537, 36, 36),
        "end_rejected": (1555, 615, 36, 36),
        "end_escalated": (1465, 537, 36, 36),
    }
    edges = {
        "flow_start_to_prepare": [(166, 105), (220, 105)],
        "flow_prepare_to_register": [(370, 105), (430, 105), (430, 245)],
        "flow_register_to_check_docs": [(570, 245), (630, 245)],
        "flow_check_docs_to_gateway": [(780, 245), (840, 245)],
        "flow_docs_missing": [(865, 220), (865, 245), (960, 245)],
        "flow_notify_to_resubmit": [(1110, 245), (1110, 145)],
        "flow_resubmit_to_check_docs": [(1020, 105), (705, 105), (705, 205)],
        "flow_docs_complete": [(890, 245), (1020, 245), (1020, 560)],
        "flow_wait_to_available_gateway": [(1056, 560), (1120, 560)],
        "flow_manager_available": [(1145, 535), (1145, 375), (1160, 375)],
        "flow_manager_unavailable": [(1170, 560), (1240, 560)],
        "flow_review_to_decision": [(1320, 375), (1400, 375)],
        "flow_decision_approved": [(1450, 375), (1550, 375), (1550, 555)],
        "flow_decision_rejected": [(1425, 400), (1425, 633), (1555, 633)],
        "flow_decision_more_info": [(1425, 400), (1425, 425), (1330, 425)],
        "flow_more_info_to_review": [(1160, 425), (1130, 425), (1130, 375), (1160, 375)],
        "flow_escalated_to_end": [(1430, 555), (1465, 555)],
        "flow_record_to_notify": [(1700, 555), (1760, 555)],
        "flow_notify_to_approved": [(1910, 555), (1990, 555)],
        "flow_cancelled": [(1190, 105), (1260, 105)],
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
    <bpmndi:BPMNPlane id="plane_{process_id}" bpmnElement="collaboration_{process_id}">
      <bpmndi:BPMNShape id="shape_participant_{process_id}" bpmnElement="participant_{process_id}" isHorizontal="true"><dc:Bounds x="70" y="40" width="2050" height="630"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_employee" bpmnElement="lane_employee" isHorizontal="true"><dc:Bounds x="100" y="40" width="2020" height="130"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_hr" bpmnElement="lane_hr" isHorizontal="true"><dc:Bounds x="100" y="170" width="2020" height="150"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_manager" bpmnElement="lane_manager" isHorizontal="true"><dc:Bounds x="100" y="320" width="2020" height="150"/></bpmndi:BPMNShape>
      <bpmndi:BPMNShape id="shape_lane_system" bpmnElement="lane_system" isHorizontal="true"><dc:Bounds x="100" y="470" width="2020" height="200"/></bpmndi:BPMNShape>
{shape_xml}
{edge_xml}
    </bpmndi:BPMNPlane>
  </bpmndi:BPMNDiagram>"""
