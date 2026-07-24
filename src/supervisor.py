from __future__ import annotations

import re
from typing import Any

from langchain.agents import create_agent
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from sub_agents import build_sub_agents


def build_supervisor(model: str = "gpt-4o-mini", temperature: float = 0.2, verbose: bool = True) -> Any:
    sub_agents = build_sub_agents(model=model, temperature=temperature)

    @tool
    def planning_sub_agent(task: str) -> str:
        """Use for creating project plans, task breakdowns, or execution steps."""
        return sub_agents["planner"].run(task)

    @tool
    def research_sub_agent(task: str) -> str:
        """Use for analyzing context, assumptions, missing information, and key facts."""
        return sub_agents["researcher"].run(task)

    @tool
    def critic_sub_agent(task: str) -> str:
        """Use for reviewing a draft/plan and finding issues, risks, and improvements."""
        return sub_agents["critic"].run(task)

    @tool
    def bpmn_analyst_sub_agent(task: str) -> str:
        """Use for extracting BPMN-ready process spec from business requirements."""
        return sub_agents["bpmn_analyst"].run(task)

    @tool
    def bpmn_designer_sub_agent(task: str) -> str:
        """Use for generating BPMN 2.0 XML from structured process spec."""
        return sub_agents["bpmn_designer"].run(task)

    @tool
    def bpmn_validator_sub_agent(task: str) -> str:
        """Use for validating BPMN XML and returning machine-readable errors."""
        return sub_agents["bpmn_validator"].run(task)

    @tool
    def bpmn_refiner_sub_agent(task: str) -> str:
        """Use for fixing BPMN XML based on validator feedback."""
        return sub_agents["bpmn_refiner"].run(task)

    tools = [
        planning_sub_agent,
        research_sub_agent,
        critic_sub_agent,
        bpmn_analyst_sub_agent,
        bpmn_designer_sub_agent,
        bpmn_validator_sub_agent,
        bpmn_refiner_sub_agent,
    ]

    supervisor_llm = ChatOpenAI(model=model, temperature=temperature)

    return create_agent(
        model=supervisor_llm,
        tools=tools,
        system_prompt=(
            "You are a supervisor agent. You can delegate work to these sub-agents: "
            "planner, researcher, critic, bpmn_analyst, bpmn_designer, bpmn_validator, "
            "and bpmn_refiner. "
            "For BPMN-generation requests, run this workflow: "
            "(1) bpmn_analyst -> (2) bpmn_designer -> (3) bpmn_validator. "
            "If validator reports errors, call bpmn_refiner and bpmn_validator again, up to "
            "3 refinement rounds. "
            "For BPMN tasks, final output must include: a short summary, assumptions, warnings, "
            "and the final BPMN XML. Swimlane diagrams must assign every flow node to exactly one "
            "non-empty lane and include lane DI shapes that match the XML laneSet. "
            "For non-BPMN tasks, use the most relevant sub-agents and synthesize a concise answer. "
            "Respond in Thai unless the user asks for another language."
        ),
        debug=verbose,
    )


def extract_final_output(result: dict[str, Any]) -> str:
    messages = result.get("messages", [])
    for message in reversed(messages):
        message_type = getattr(message, "type", None)
        if message_type != "ai":
            continue

        content = getattr(message, "content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            text_parts: list[str] = []
            for item in content:
                if isinstance(item, str):
                    text_parts.append(item)
                elif isinstance(item, dict) and item.get("type") == "text":
                    text = item.get("text")
                    if isinstance(text, str):
                        text_parts.append(text)
            if text_parts:
                return "\n".join(text_parts)

    return ""


def extract_bpmn_xml(text: str) -> str | None:
    """Extract BPMN XML script from mixed response text when available."""
    fenced_match = re.search(r"```xml\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced_match:
        return fenced_match.group(1).strip()

    raw_match = re.search(r"(<\?xml.*?</definitions>)", text, flags=re.DOTALL | re.IGNORECASE)
    if raw_match:
        return raw_match.group(1).strip()

    return None