from __future__ import annotations

import argparse
import os
from typing import Any

from dotenv import load_dotenv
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

    tools = [planning_sub_agent, research_sub_agent, critic_sub_agent]

    supervisor_llm = ChatOpenAI(model=model, temperature=temperature)

    return create_agent(
        model=supervisor_llm,
        tools=tools,
        system_prompt=(
            "You are a supervisor agent. You can delegate work to three sub-agents: "
            "planner, researcher, and critic. Decide which tool(s) to call, then "
            "synthesize a final answer in Thai unless user asks otherwise."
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


def main() -> None:
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to your environment or .env file.")

    parser = argparse.ArgumentParser(description="LangChain Supervisor Agent with 3 sub-agents")
    parser.add_argument("task", nargs="+", help="Task prompt for the agent")
    parser.add_argument("--model", default="gpt-4o-mini", help="OpenAI model name")
    parser.add_argument("--temperature", type=float, default=0.2, help="Model temperature")
    parser.add_argument("--quiet", action="store_true", help="Disable verbose agent logs")
    args = parser.parse_args()

    supervisor = build_supervisor(model=args.model, temperature=args.temperature, verbose=not args.quiet)
    user_task = " ".join(args.task)
    result = supervisor.invoke({"messages": [{"role": "user", "content": user_task}]})
    print(extract_final_output(result))


if __name__ == "__main__":
    main()
