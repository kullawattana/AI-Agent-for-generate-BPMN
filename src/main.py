from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import cast

from bpmn_pipeline import (
    BPMNComplexity,
    build_fallback_bpmn_xml,
    is_bpmn_request,
    run_bpmn_pipeline,
)
from dotenv import load_dotenv
from llm import DEFAULT_MODELS, LLMProvider, SUPPORTED_PROVIDERS, require_provider_config
from supervisor import build_supervisor, extract_bpmn_xml, extract_final_output


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="LangChain Supervisor Agent with BPMN multi-agent support")
    parser.add_argument("task", nargs="+", help="Task prompt for the agent")
    parser.add_argument(
        "--provider",
        choices=SUPPORTED_PROVIDERS,
        default=os.getenv("LLM_PROVIDER", "openai"),
        help="LLM provider: openai, ollama, openai-compatible, or nvidia-nim",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Model name. Defaults by provider: "
        + ", ".join(f"{provider}={model}" for provider, model in DEFAULT_MODELS.items()),
    )
    parser.add_argument("--temperature", type=float, default=0.2, help="Model temperature")
    parser.add_argument(
        "--bpmn-complexity",
        choices=("standard", "advanced"),
        default="advanced",
        help="BPMN generation depth for BPMN prompts",
    )
    parser.add_argument("--quiet", action="store_true", help="Disable verbose agent logs")
    parser.add_argument(
        "--save-bpmn",
        nargs="?",
        const="flow.bpmn",
        default=None,
        help="Save BPMN XML to a .bpmn file. Optional path (default: flow.bpmn).",
    )
    args = parser.parse_args()

    if args.provider not in SUPPORTED_PROVIDERS:
        parser.error(f"invalid provider: {args.provider}")

    provider = cast(LLMProvider, args.provider)
    require_provider_config(provider)

    user_task = " ".join(args.task)
    bpmn_request = is_bpmn_request(user_task)
    bpmn_complexity = cast(BPMNComplexity, args.bpmn_complexity)
    if bpmn_request:
        output = run_bpmn_pipeline(
            task=user_task,
            provider=provider,
            model=args.model,
            temperature=args.temperature,
            complexity=bpmn_complexity,
        )
    else:
        supervisor = build_supervisor(
            provider=provider,
            model=args.model,
            temperature=args.temperature,
            verbose=not args.quiet,
        )
        result = supervisor.invoke({"messages": [{"role": "user", "content": user_task}]})
        output = extract_final_output(result)

    bpmn_xml = extract_bpmn_xml(output)
    if bpmn_request and not bpmn_xml:
        bpmn_xml = build_fallback_bpmn_xml(user_task, bpmn_complexity)

    if args.save_bpmn and not bpmn_xml:
        raise RuntimeError("Could not extract BPMN XML from model output; no .bpmn file was saved.")

    if bpmn_xml and args.save_bpmn:
        output_path = Path(args.save_bpmn)
        if output_path.suffix.lower() != ".bpmn":
            output_path = output_path.with_suffix(".bpmn")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(bpmn_xml, encoding="utf-8")
        print(f"Saved BPMN XML to {output_path}")
        return

    print(bpmn_xml if bpmn_xml else output)


if __name__ == "__main__":
    main()
