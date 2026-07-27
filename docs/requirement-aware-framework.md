# Knowledge-Grounded Multi-Agent Framework for Requirement-Aware BPMN Review and Improvement

This document maps the repository implementation to the research topic:

**A Knowledge-Grounded Multi-Agent Framework for Requirement-Aware BPMN Review and Improvement**

## 1. Framework Overview

The framework contains two layers:

1. Generation layer (multi-agent)
- Analyst agent extracts a structured process specification.
- Designer agent generates BPMN XML from the specification.
- Validator/refiner loop improves XML quality.

2. Review layer (knowledge-grounded)
- A deterministic reviewer parses BPMN XML.
- Requirement signals are extracted from the user requirement text.
- Rule checks are evaluated against an explicit BPMN knowledge base.
- A traceable report is generated with scores and targeted improvement actions.

## 2. Knowledge Grounding Design

Knowledge grounding is implemented through explicit review rules in `src/knowledge_grounding.py`.
Each rule includes:
- `rule_id`
- `title`
- `description`
- `rationale`
- `check_hint`

Current rules:
- `KG-START-END`
- `KG-FLOW-REF`
- `KG-SWIMLANE`
- `KG-DECISION-LABEL`
- `KG-EXCEPTION`
- `KG-TIMER-SLA`
- `KG-ESCALATION`

This provides transparent and reproducible evaluation criteria.

## 3. Requirement-Aware Review

The reviewer in `src/requirement_review.py`:
- Detects requirement signals (actors, missing data, rejection, timer/SLA, escalation, resubmission).
- Parses BPMN model structure and labels.
- Evaluates rule checks and requirement coverage.
- Outputs:
  - `overall_score`
  - `model_metrics`
  - `requirement_items`
  - `rule_checks`
  - `improvement_actions`
  - `knowledge_base`

## 4. CLI Usage for Experiments

Generate BPMN and review report in one run:

```bash
python src/main.py "<your requirement>" --save-bpmn outputs/case.bpmn --save-review outputs/case-review.json
```

Show inline report in terminal:

```bash
python src/main.py "<your requirement>" --research-review
```

## 5. Suggested Research Evaluation Protocol

1. Prepare a benchmark set (at least 10-20 prompts).
2. Run generation + review for each prompt.
3. Collect metrics:
- average `overall_score`
- percentage of prompts with all mandatory rules passed
- requirement coverage ratio
4. Analyze failure modes from `improvement_actions`.
5. Compare variants:
- with/without refinement loop
- `standard` vs `advanced` complexity
- different LLM providers/models

## 6. Reproducibility Notes

- Keep prompt set fixed across runs.
- Log provider/model/temperature.
- Version control generated BPMN and review JSON artifacts.
- If possible, include human expert review for external validity.
