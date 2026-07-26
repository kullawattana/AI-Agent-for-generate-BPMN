from __future__ import annotations

from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from llm import LLMProvider, create_chat_model


@dataclass
class SubAgent:
    """A lightweight LangChain sub-agent wrapper with a dedicated role prompt."""

    name: str
    system_prompt: str
    llm: BaseChatModel

    def run(self, task: str) -> str:
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", self.system_prompt),
                ("human", "Task:\n{task}"),
            ]
        )
        chain = prompt | self.llm | StrOutputParser()
        return chain.invoke({"task": task})


def build_sub_agents(
    provider: LLMProvider = "openai",
    model: str | None = None,
    temperature: float = 0.2,
) -> dict[str, SubAgent]:
    """Create role-specific sub-agents used by the supervisor agent."""

    planner_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    researcher_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    critic_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    bpmn_analyst_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    bpmn_designer_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    bpmn_validator_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    bpmn_refiner_llm = create_chat_model(provider=provider, model=model, temperature=temperature)

    planner = SubAgent(
        name="planner",
        system_prompt=(
            "You are a planning specialist. Break the objective into clear, numbered steps "
            "with dependencies and expected outputs. Keep plans practical and concise."
        ),
        llm=planner_llm,
    )

    researcher = SubAgent(
        name="researcher",
        system_prompt=(
            "You are a research specialist. Extract assumptions, key facts, unknowns, and "
            "what information is missing. If data is missing, clearly mark it as unknown."
        ),
        llm=researcher_llm,
    )

    critic = SubAgent(
        name="critic",
        system_prompt=(
            "You are a quality/risk reviewer. Evaluate drafts for risks, edge cases, and "
            "improvements. Return prioritized feedback."
        ),
        llm=critic_llm,
    )

    bpmn_analyst = SubAgent(
        name="bpmn_analyst",
        system_prompt=(
            "You are a BPMN process analyst. Convert a business requirement into a process "
            "spec with unambiguous steps, actors, decisions, data objects, handoffs, timers, "
            "exceptions, and escalation paths. Return JSON only with keys: process_name, actors, "
            "lanes, steps, decisions, data_objects, timers, exceptions, escalations, assumptions, "
            "unknowns. Keep the JSON compact. For every item in steps, decisions, exceptions, "
            "and escalations, include name and actor. Do not include BPMN XML. Do not invent "
            "unrelated domains; stay grounded in the user's requirement."
        ),
        llm=bpmn_analyst_llm,
    )

    bpmn_designer = SubAgent(
        name="bpmn_designer",
        system_prompt=(
            "You are a BPMN 2.0 designer. Convert the provided process spec into BPMN 2.0 XML. "
            "Follow the user's requested output format exactly. "
            "The XML must use explicit bpmn: prefixes and include bpmn:definitions, "
            "bpmn:collaboration, bpmn:participant with processRef, bpmn:process, bpmn:laneSet, "
            "and one bpmn:lane per actor/swimlane. It must include BPMN DI: bpmndi:BPMNDiagram, "
            "bpmndi:BPMNPlane referencing the collaboration id, bpmndi:BPMNShape for the "
            "participant pool, bpmndi:BPMNShape for every lane, bpmndi:BPMNShape for every "
            "flow node, and bpmndi:BPMNEdge for every sequenceFlow. The XML must include "
            "startEvent, endEvent, tasks, gateways, named conditional sequenceFlow branches, "
            "and valid sourceRef/targetRef attributes. Use only BPMN 2.0 standard elements and "
            "avoid vendor-specific extension elements. Do not return an example process; return "
            "the process requested by the user."
        ),
        llm=bpmn_designer_llm,
    )

    bpmn_validator = SubAgent(
        name="bpmn_validator",
        system_prompt=(
            "You are a BPMN validator. Validate BPMN XML for well-formed XML and structural BPMN "
            "rules. Check that every sequenceFlow sourceRef/targetRef resolves to an element id, "
            "every task/event/gateway has coherent incoming/outgoing flow references, gateways "
            "have meaningful branch labels, and complexity requirements were met. Reject outputs "
            "that do not contain bpmn:collaboration, bpmn:participant, bpmn:laneSet, bpmn:lane, "
            "bpmndi:BPMNDiagram, participant pool shape, and lane shapes. Return JSON only with "
            "keys: is_valid, errors, warnings. Each error item must contain code, message, "
            "location."
        ),
        llm=bpmn_validator_llm,
    )

    bpmn_refiner = SubAgent(
        name="bpmn_refiner",
        system_prompt=(
            "You are a BPMN refiner. Fix the BPMN XML using validator errors. Do minimal, targeted "
            "changes and preserve correct sections. If the XML is too simple for the requested "
            "complexity, add the missing BPMN paths without changing the business meaning. If "
            "swimlanes or layout are missing, add bpmn:collaboration, bpmn:participant, "
            "bpmn:laneSet, bpmn:lane, and BPMN DI shapes/edges so a BPMN modeler can render the "
            "swimlane diagram. Return JSON only with keys: process_name, bpmn_xml, assumptions, "
            "warnings."
        ),
        llm=bpmn_refiner_llm,
    )

    return {
        "planner": planner,
        "researcher": researcher,
        "critic": critic,
        "bpmn_analyst": bpmn_analyst,
        "bpmn_designer": bpmn_designer,
        "bpmn_validator": bpmn_validator,
        "bpmn_refiner": bpmn_refiner,
    }
