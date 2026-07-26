from __future__ import annotations

import re
import json
from typing import Any

from langchain.agents import create_agent
from langchain_core.tools import tool

from llm import LLMProvider, create_chat_model
from middleware import disable_parallel_tool_calls
from sub_agents import build_sub_agents


def build_supervisor(
    provider: LLMProvider = "openai",
    model: str | None = None,
    temperature: float = 0.2,
    verbose: bool = True,
) -> Any:
    sub_agents = build_sub_agents(provider=provider, model=model, temperature=temperature)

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

    supervisor_llm = create_chat_model(provider=provider, model=model, temperature=temperature)
    middleware = [disable_parallel_tool_calls] if provider == "nvidia-nim" else []
    tool_call_instruction = (
        "Call at most one sub-agent tool per assistant turn. Wait for that tool result before "
        "calling the next sub-agent. "
        if provider == "nvidia-nim"
        else ""
    )

    return create_agent(
        model=supervisor_llm,
        tools=tools,
        system_prompt=(
            "You are a supervisor agent. You can delegate work to these sub-agents: "
            "planner, researcher, critic, bpmn_analyst, bpmn_designer, bpmn_validator, "
            "and bpmn_refiner. "
            f"{tool_call_instruction}"
            "For BPMN-generation requests, run this workflow: "
            "(1) bpmn_analyst -> (2) bpmn_designer -> (3) bpmn_validator. "
            "If validator reports errors, call bpmn_refiner and bpmn_validator again, up to "
            "3 refinement rounds. "
            "For BPMN tasks, final output must include: a short summary, assumptions, warnings, "
            "and the final BPMN XML. "
            "For non-BPMN tasks, use the most relevant sub-agents and synthesize a concise answer. "
            "Respond in Thai unless the user asks for another language."
        ),
        middleware=middleware,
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

    raw_match = re.search(
        r"((?:<\?xml[^>]*>\s*)?<(?:\w+:)?definitions\b.*?</(?:\w+:)?definitions>)",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if raw_match:
        return raw_match.group(1).strip()

    for candidate in _json_candidates(text):
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        bpmn_xml = data.get("bpmn_xml")
        if isinstance(bpmn_xml, str) and bpmn_xml.strip():
            return bpmn_xml.strip()

    return None


def _json_candidates(text: str) -> list[str]:
    candidates: list[str] = [text.strip()]
    candidates.extend(
        match.strip()
        for match in re.findall(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    )
    return [candidate for candidate in candidates if candidate.startswith("{")]
