# AI-Agent for generate BPMN

LangChain multi-agent example built around a supervisor that can either synthesize a general response or run a BPMN generation pipeline.

## What It Does

- Routes user requests through a supervisor agent created with LangChain tool calling.
- Uses general-purpose sub-agents for planning, research, and critique.
- Uses BPMN-specific sub-agents to analyze requirements, generate BPMN 2.0 XML, validate it, and refine it when validation fails.
- Adds an optional knowledge-grounded, requirement-aware BPMN review report for research experiments.
- Can save extracted BPMN XML directly to a `.bpmn` file from the CLI.

## Architecture

### Core Roles

- `supervisor`: Chooses which sub-agent tools to call and assembles the final response.
- `planner`: Breaks an objective into practical steps.
- `researcher`: Identifies assumptions, gaps, and supporting context.
- `critic`: Reviews risks, issues, and improvement opportunities.
- `bpmn_analyst`: Converts business requirements into a structured process spec.
- `bpmn_designer`: Converts the process spec into BPMN 2.0 XML.
- `bpmn_validator`: Checks BPMN XML for basic structural and formatting issues.
- `bpmn_refiner`: Applies targeted fixes based on validator feedback.

### BPMN Flow

For BPMN-oriented prompts, the supervisor is instructed to run this sequence:

1. `bpmn_analyst`
2. `bpmn_designer`
3. `bpmn_validator`
4. `bpmn_refiner` and `bpmn_validator` again when needed, up to 3 refinement rounds

The final BPMN response should include a short summary, assumptions, warnings, and BPMN XML.

### Requirement-Aware Research Review (Optional)

For BPMN prompts, you can enable a deterministic review layer that:

- Extracts requirement signals (actors, exceptions, rejection, SLA/timer, escalation, resubmission).
- Checks BPMN structure and rule conformance with a built-in knowledge base.
- Produces a traceable JSON report with coverage, rule checks, score, and improvement actions.

See the sequence diagram in [docs/sequence-diagram.md](docs/sequence-diagram.md).

## Project Structure

```text
.
├── .env.example
├── BPMN_MULTI_AGENT_PROPOSAL.md
├── README.md
├── demo-flow.bpmn
├── docs
│   └── sequence-diagram.md
├── requirements.txt
└── src
	├── llm.py
	├── main.py
	├── sub_agents.py
	└── supervisor.py
```

## Requirements

- Python 3.10+
- An API key for hosted providers, or a local Ollama server

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

For OpenAI, set your API key in `.env` or the shell environment:

```env
OPENAI_API_KEY=your_openai_api_key_here
```

To reduce model cost, you can use Ollama locally:

```bash
ollama pull llama3.1
ollama serve
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา" --provider ollama --model llama3.1
```

Use NVIDIA NIM with a hosted NVIDIA API Catalog key:

```env
LLM_PROVIDER=nvidia-nim
NVIDIA_API_KEY=your_nvidia_api_key_here
```

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา" --provider nvidia-nim --model meta/llama-3.1-8b-instruct
```

For a self-hosted NVIDIA NIM Llama endpoint, set the local NIM base URL:

```env
LLM_PROVIDER=nvidia-nim
NVIDIA_BASE_URL=http://localhost:8000/v1
```

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา" --provider nvidia-nim --model meta/llama-3.1-8b-instruct
```

Or use an OpenAI-compatible provider such as DeepSeek, OpenRouter, or Groq:

```env
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=your_provider_api_key_here
```

## Usage

### General Prompt

```bash
python src/main.py "Help me create a plan for opening a small coffee shop and assess the risks."
```

### BPMN Prompt

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา มีหัวหน้างานและ HR และมีกรณีเอกสารไม่ครบ"
```

The default BPMN mode is `advanced`, which asks for lanes, gateways, exception paths,
resubmission loops, timers, and escalation paths. Use `standard` for a smaller diagram:

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา" --bpmn-complexity standard
```

By default, BPMN generation tries the AI agent first and falls back to a valid template only
when the AI output is not usable BPMN XML. To require the AI agent to generate the swimlane
BPMN itself, disable fallback:

```bash
python src/main.py "ออกแบบกระบวนการอนุมัติใบลา มีหัวหน้างาน HR ระบบแจ้งเตือน" --provider nvidia-nim --bpmn-fallback never --save-bpmn leave-approval.bpmn
```

For NVIDIA NIM, the pipeline asks the AI analyst for a compact process spec first, then
renders BPMN XML and swimlane DI deterministically. This avoids failures from smaller Llama
models truncating long BPMN XML.

### Choose Provider, Model, And Temperature

```bash
python src/main.py "Design a 3-month AI learning plan." --model gpt-4o-mini --temperature 0.2
```

Use a local Ollama model:

```bash
python src/main.py "Design a 3-month AI learning plan." --provider ollama --model llama3.1 --temperature 0.2
```

Use an OpenAI-compatible provider:

```bash
python src/main.py "Design a 3-month AI learning plan." --provider openai-compatible --model deepseek-chat
```

Use NVIDIA NIM Llama:

```bash
python src/main.py "Design a 3-month AI learning plan." --provider nvidia-nim --model meta/llama-3.1-8b-instruct
```

### Disable Verbose Agent Logs

```bash
python src/main.py "Summarize a practical project execution plan." --quiet
```

### Save BPMN Output To File

```bash
python src/main.py "Create a BPMN flow for employee onboarding." --save-bpmn
```

Pass a custom path if needed:

```bash
python src/main.py "Create a BPMN flow for expense approval." --save-bpmn outputs/expense-approval.bpmn
```

If the provided path has no `.bpmn` suffix, the CLI adds it automatically.

### Generate Requirement-Aware Review Report

Print BPMN XML with an inline research report:

```bash
python src/main.py "ออกแบบ BPMN กระบวนการอนุมัติใบลาพร้อมเส้นทางเอกสารไม่ครบและ SLA" --research-review
```

Save the report as JSON:

```bash
python src/main.py "ออกแบบ BPMN กระบวนการอนุมัติใบลาพร้อมเส้นทางเอกสารไม่ครบและ SLA" --save-bpmn outputs/leave-approval.bpmn --save-review outputs/leave-approval-review.json
```

Enable both terminal report and saved JSON:

```bash
python src/main.py "ออกแบบ BPMN กระบวนการอนุมัติใบลาพร้อมเส้นทางเอกสารไม่ครบและ SLA" --research-review --save-review outputs/leave-approval-review.json
```

### Control Flow Direction Policy

Set deterministic flow direction during rendering and verify it in review metrics:

```bash
python src/main.py "ออกแบบ BPMN กระบวนการอนุมัติใบลา" --flow-direction left-to-right --research-review
python src/main.py "ออกแบบ BPMN กระบวนการอนุมัติใบลา" --flow-direction right-to-left --research-review
```

The review JSON now includes `model_metrics.direction_compliance_rate` and rule check `KG-FLOW-DIRECTION`.

## Output Behavior

- Non-BPMN requests return the supervisor's synthesized text response.
- BPMN requests print the extracted BPMN XML when present.
- The supervisor prompt defaults to Thai responses unless the user asks for another language.

## Dependencies

- `langchain`
- `langchain-nvidia-ai-endpoints`
- `langchain-openai`
- `langchain-ollama`
- `python-dotenv`

## Reference Files

- `demo-flow.bpmn`: Example BPMN output.
- `BPMN_MULTI_AGENT_PROPOSAL.md`: Design notes for the BPMN multi-agent approach.
