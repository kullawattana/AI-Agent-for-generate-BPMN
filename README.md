# AI-Agent

An example project demonstrating a LangChain `Supervisor Agent` with 3 `Sub-agents`.

## Architecture

- Supervisor Agent: Decides which sub-agent should handle each task.
- Sub-agent 1 (`planner`): Creates plans and breaks work into clear steps.
- Sub-agent 2 (`researcher`): Analyzes context, assumptions, and information gaps.
- Sub-agent 3 (`critic`): Reviews risks, weaknesses, and improvement opportunities.

The Supervisor calls sub-agents through LangChain `tool calling` and then synthesizes a single final response.

## Project Structure

```text
.
├── .env.example
├── requirements.txt
└── src
	├── main.py
	└── sub_agents.py
```

## Setup

1. Create a virtual environment
2. Install dependencies
3. Configure `OPENAI_API_KEY`

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Update your `.env` file:

```env
OPENAI_API_KEY=your_openai_api_key_here
```

## Run

```bash
python src/main.py "Help me create a plan for opening a small coffee shop and assess the risks."
```

You can choose model and temperature:

```bash
python src/main.py "Design a 3-month AI learning plan." --model gpt-4o-mini --temperature 0.2
```

Disable internal agent logs:

```bash
python src/main.py "Summarize a practical project execution plan." --quiet
```
