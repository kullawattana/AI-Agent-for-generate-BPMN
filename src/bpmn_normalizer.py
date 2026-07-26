from __future__ import annotations

import re
import xml.etree.ElementTree as ET

BPMN_MODEL_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
BPMN_DI_NS = "http://www.omg.org/spec/BPMN/20100524/DI"
DC_NS = "http://www.omg.org/spec/DD/20100524/DC"
DI_NS = "http://www.omg.org/spec/DD/20100524/DI"

BPMN_TAGS = (
    "definitions",
    "collaboration",
    "participant",
    "process",
    "laneSet",
    "lane",
    "flowNodeRef",
    "startEvent",
    "endEvent",
    "task",
    "userTask",
    "serviceTask",
    "sendTask",
    "manualTask",
    "businessRuleTask",
    "exclusiveGateway",
    "parallelGateway",
    "inclusiveGateway",
    "intermediateCatchEvent",
    "timerEventDefinition",
    "messageEventDefinition",
    "sequenceFlow",
    "incoming",
    "outgoing",
    "extensionElements",
)


def normalize_bpmn_xml(xml: str) -> str | None:
    """Normalize agent-created BPMN XML into a modeler-friendly BPMN file."""

    normalized = _unescape_ai_xml(xml).strip()
    normalized = _fix_namespaces(normalized)
    normalized = _with_bpmn_prefix(normalized)

    if not _is_parseable_xml(normalized):
        return None
    if "<bpmn:definitions" not in normalized:
        return None
    return normalized


def _unescape_ai_xml(xml: str) -> str:
    if '\\"' in xml:
        xml = xml.replace('\\"', '"')
    if "\\n" in xml:
        xml = xml.replace("\\n", "\n")
    xml = re.sub(r"\\\s*$", "", xml, flags=re.MULTILINE)
    return xml


def _fix_namespaces(xml: str) -> str:
    xml = re.sub(
        r'xmlns(?::bpmn)?="http://www\.omg\.org/spec/BPMN/20100524/MODEL[^"]*"',
        f'xmlns:bpmn="{BPMN_MODEL_NS}"',
        xml,
        count=1,
    )
    xml = re.sub(
        r'xmlns:bpmndi="[^"]*"',
        f'xmlns:bpmndi="{BPMN_DI_NS}"',
        xml,
    )
    xml = re.sub(r'xmlns:(?:omgdc|dc)="[^"]*"', f'xmlns:dc="{DC_NS}"', xml)
    xml = re.sub(r'xmlns:(?:omgdi|di)="[^"]*"', f'xmlns:di="{DI_NS}"', xml)
    xml = xml.replace("omgdc:", "dc:")
    xml = xml.replace("omgdi:", "di:")
    xml = re.sub(r'\s+xmlns:tns="[^"]*"', "", xml)
    xml = re.sub(r'\s+export="[^"]*"', "", xml)
    return xml


def _with_bpmn_prefix(xml: str) -> str:
    if "xmlns:bpmn=" in xml:
        xml = re.sub(r"<definitions\b", "<bpmn:definitions", xml, count=1)
    else:
        xml = re.sub(
            r"<definitions\b",
            f'<bpmn:definitions xmlns:bpmn="{BPMN_MODEL_NS}"',
            xml,
            count=1,
        )
    xml = xml.replace("</definitions>", "</bpmn:definitions>")

    for tag in BPMN_TAGS:
        xml = re.sub(rf"(?<![:\w])<{tag}(\s|>|/)", rf"<bpmn:{tag}\1", xml)
        xml = xml.replace(f"</{tag}>", f"</bpmn:{tag}>")

    xml = re.sub(
        r'(<bpmn:definitions\b[^>]*?)\s+xmlns="[^"]*"',
        r"\1",
        xml,
        count=1,
    )
    xml = re.sub(r'\s+xmlns:bpmn="([^"]+)"(?=.*\s+xmlns:bpmn=)', "", xml, count=1)
    return xml


def _is_parseable_xml(xml: str) -> bool:
    try:
        ET.fromstring(xml)
    except ET.ParseError:
        return False
    return True
