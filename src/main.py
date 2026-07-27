from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import cast

from bpmn_pipeline import (
    BPMNComplexity,
    BPMNFallbackMode,
    build_fallback_bpmn_xml,
    is_bpmn_request,
    run_bpmn_pipeline,
)
from bpmn_renderer import FlowDirection
from bpmn_normalizer import normalize_bpmn_xml
from dotenv import load_dotenv
from llm import DEFAULT_MODELS, LLMProvider, SUPPORTED_PROVIDERS, require_provider_config
from requirement_review import generate_requirement_review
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
    parser.add_argument(
        "--bpmn-fallback",
        choices=("never", "auto", "always"),
        default="auto",
        help="Fallback behavior when the AI output is not usable BPMN XML",
    )
    parser.add_argument(
        "--flow-direction",
        choices=("left-to-right", "right-to-left"),
        default="left-to-right",
        help="Preferred BPMN visual flow direction for deterministic rendering and review.",
    )
    parser.add_argument("--quiet", action="store_true", help="Disable verbose agent logs")
    parser.add_argument(
        "--save-bpmn",
        nargs="?",
        const="flow.bpmn",
        default=None,
        help="Save BPMN XML to a .bpmn file. Optional path (default: flow.bpmn).",
    )
    parser.add_argument(
        "--debug-output",
        default=None,
        help="Write raw model output to this file when BPMN XML cannot be extracted.",
    )
    parser.add_argument(
        "--research-review",
        action="store_true",
        help="Generate requirement-aware BPMN review report (knowledge-grounded).",
    )
    parser.add_argument(
        "--save-review",
        nargs="?",
        const="review.json",
        default=None,
        help="Save requirement-aware review report to JSON (default: review.json).",
    )
    args = parser.parse_args()

    if args.provider not in SUPPORTED_PROVIDERS:
        parser.error(f"invalid provider: {args.provider}")

    provider = cast(LLMProvider, args.provider)
    require_provider_config(provider)

    user_task = " ".join(args.task)
    bpmn_request = is_bpmn_request(user_task)
    bpmn_complexity = cast(BPMNComplexity, args.bpmn_complexity)
    bpmn_fallback = cast(BPMNFallbackMode, args.bpmn_fallback)
    flow_direction = cast(FlowDirection, args.flow_direction)
    if bpmn_request:
        output = run_bpmn_pipeline(
            task=user_task,
            provider=provider,
            model=args.model,
            temperature=args.temperature,
            complexity=bpmn_complexity,
            fallback=bpmn_fallback,
            direction=flow_direction,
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

    if args.debug_output:
        debug_path = Path(args.debug_output)
        debug_path.parent.mkdir(parents=True, exist_ok=True)
        debug_path.write_text(output, encoding="utf-8")

    bpmn_xml = extract_bpmn_xml(output)
    if bpmn_xml:
        bpmn_xml = normalize_bpmn_xml(bpmn_xml)

    if bpmn_request and not bpmn_xml and bpmn_fallback == "auto":
        bpmn_xml = normalize_bpmn_xml(
            build_fallback_bpmn_xml(user_task, bpmn_complexity, flow_direction)
        )

    if args.save_bpmn and not bpmn_xml:
        debug_hint = f" Raw model output was saved to {args.debug_output}." if args.debug_output else ""
        raise RuntimeError(
            "Could not extract BPMN XML from model output; no .bpmn file was saved. "
            "Use --bpmn-fallback auto to allow a valid template fallback, or use --debug-output "
            "to inspect the agent output."
            f"{debug_hint}"
        )

    if bpmn_xml and args.save_bpmn:
        output_path = Path(args.save_bpmn)
        if output_path.suffix.lower() != ".bpmn":
            output_path = output_path.with_suffix(".bpmn")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(bpmn_xml, encoding="utf-8")
        print(f"Saved BPMN XML to {output_path}")

    review_report: dict[str, object] | None = None
    if bpmn_request and bpmn_xml and (args.research_review or args.save_review):
        review_report = generate_requirement_review(
            requirement_text=user_task,
            bpmn_xml=bpmn_xml,
            complexity=bpmn_complexity,
            expected_direction=flow_direction,
        )
        if args.save_review:
            review_path = Path(args.save_review)
            if review_path.suffix.lower() != ".json":
                review_path = review_path.with_suffix(".json")
            review_path.parent.mkdir(parents=True, exist_ok=True)
            review_path.write_text(
                json.dumps(review_report, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            print(f"Saved requirement-aware review to {review_path}")

    if args.save_bpmn:
        return

    final_output = bpmn_xml if bpmn_xml else output
    if review_report and args.research_review:
        final_output = (
            f"{final_output}\n\n"
            "Requirement-aware review report:\n"
            f"{json.dumps(review_report, indent=2, ensure_ascii=False)}"
        )

    print(final_output)


if __name__ == "__main__":
    main()
