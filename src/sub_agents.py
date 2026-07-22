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
    """Create three role-specific sub-agents used by the supervisor agent."""

    planner_llm = ChatOpenAI(model=model, temperature=temperature)
    researcher_llm = ChatOpenAI(model=model, temperature=temperature)
    critic_llm = ChatOpenAI(model=model, temperature=temperature)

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

    return {
        "planner": planner,
        "researcher": researcher,
        "critic": critic,
    }
