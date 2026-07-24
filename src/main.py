from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from supervisor import build_supervisor, extract_bpmn_xml, extract_final_output


def main() -> None:
    load_dotenv()

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not set. Add it to your environment or .env file.")

    parser = argparse.ArgumentParser(description="LangChain Supervisor Agent with BPMN multi-agent support")
    parser.add_argument("task", nargs="+", help="Task prompt for the agent")
    parser.add_argument("--model", default="gpt-4o-mini", help="OpenAI model name")
    parser.add_argument("--temperature", type=float, default=0.2, help="Model temperature")
    parser.add_argument("--quiet", action="store_true", help="Disable verbose agent logs")
    parser.add_argument(
        "--save-bpmn",
        nargs="?",
        const="flow.bpmn",
        default=None,
        help="Save BPMN XML to a .bpmn file. Optional path (default: flow.bpmn).",
    )
    args = parser.parse_args()

    supervisor = build_supervisor(model=args.model, temperature=args.temperature, verbose=not args.quiet)
    user_task = " ".join(args.task)
    result = supervisor.invoke({"messages": [{"role": "user", "content": user_task}]})
    output = extract_final_output(result)
    bpmn_xml = extract_bpmn_xml(output)

    if bpmn_xml and args.save_bpmn:
        output_path = Path(args.save_bpmn)
        if output_path.suffix.lower() != ".bpmn":
            output_path = output_path.with_suffix(".bpmn")
        output_path.write_text(bpmn_xml, encoding="utf-8")

    print(bpmn_xml if bpmn_xml else output)


if __name__ == "__main__":
    main()
