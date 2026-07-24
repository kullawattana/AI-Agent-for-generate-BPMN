from __future__ import annotations

from dataclasses import dataclass

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI


@dataclass
class SubAgent:
    """A lightweight LangChain sub-agent wrapper with a dedicated role prompt."""

    name: str
    system_prompt: str
    llm: ChatOpenAI

    def run(self, task: str) -> str:
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", self.system_prompt),
                ("human", "Task:\n{task}"),
            ]
        )
        chain = prompt | self.llm | StrOutputParser()
        return chain.invoke({"task": task})


def build_sub_agents(model: str = "gpt-4o-mini", temperature: float = 0.2) -> dict[str, SubAgent]:
    """Create role-specific sub-agents used by the supervisor agent."""

    planner_llm = ChatOpenAI(model=model, temperature=temperature)
    researcher_llm = ChatOpenAI(model=model, temperature=temperature)
    critic_llm = ChatOpenAI(model=model, temperature=temperature)
    bpmn_analyst_llm = ChatOpenAI(model=model, temperature=temperature)
    bpmn_designer_llm = ChatOpenAI(model=model, temperature=temperature)
    bpmn_validator_llm = ChatOpenAI(model=model, temperature=temperature)
    bpmn_refiner_llm = ChatOpenAI(model=model, temperature=temperature)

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
            "spec with unambiguous steps, actors, decisions, exceptions, and swimlane mapping. "
            "Return JSON only with keys: process_name, actors, lanes, steps, decisions, "
            "exceptions, assumptions, unknowns. The lanes field must assign every flow node "
            "to exactly one lane, and every lane must contain at least one node. Include the "
            "lane owner or role group plus the node ids that belong in that lane. For approval "
            "workflows, include an explicit decision with approved/rejected (or yes/no) outcomes "
            "mapped to different next steps."
        ),
        llm=bpmn_analyst_llm,
    )

    bpmn_designer = SubAgent(
        name="bpmn_designer",
        system_prompt=(
            "You are a BPMN 2.0 designer. Convert the provided process spec into BPMN 2.0 XML. "
            "Return JSON only with keys: process_name, bpmn_xml, assumptions, warnings. "
            "The XML must include at least one startEvent, one endEvent, and valid sequenceFlow "
            "sourceRef/targetRef attributes. If the spec includes lanes, generate a laneSet and "
            "matching BPMN DI lane shapes using horizontal swimlanes. Keep every BPMN flow node "
            "inside a lane, do not leave lanes empty, and preserve the lane layout in the diagram. "
            "If the lane mapping is incomplete, infer the most likely lane from the actor or role "
            "names and make the assignment explicit in the XML. For approval workflows, generate "
            "an exclusiveGateway with two outgoing paths (approved and denied/rejected), set a "
            "default flow, and add a conditionExpression for the approved path."
        ),
        llm=bpmn_designer_llm,
    )

    bpmn_validator = SubAgent(
        name="bpmn_validator",
        system_prompt=(
            "You are a BPMN validator. Validate BPMN XML for well-formed XML and structural BPMN "
            "rules. Return JSON only with keys: is_valid, errors. Each error item must contain "
            "code, message, location."
        ),
        llm=bpmn_validator_llm,
    )

    bpmn_refiner = SubAgent(
        name="bpmn_refiner",
        system_prompt=(
            "You are a BPMN refiner. Fix the BPMN XML using validator errors. Do minimal, targeted "
            "changes and preserve correct sections, including any laneSet or lane DI that already "
            "exists. If lane errors are reported, ensure every flow node is assigned to a lane and "
            "that no lane remains empty. Return JSON only with keys: process_name, bpmn_xml, "
            "assumptions, warnings."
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
