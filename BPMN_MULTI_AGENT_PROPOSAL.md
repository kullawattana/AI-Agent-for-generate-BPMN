# Multi-Agent Approach For BPMN Flow Generation

This document summarizes a multi-agent design for turning natural-language business requirements into valid, usable BPMN 2.0 XML.

## 1) Goals

- Accept business process requirements from the user.
- Transform them into a structured BPMN flow.
- Validate BPMN correctness before returning the result.
- Reduce manual rework through automated validation and refinement loops.

## 2) Recommended Architecture

Use 4 primary roles under a Supervisor.

1. Process Analyst Agent
   - Analyzes the requirement and extracts process-level information.
   - Returns an intermediate spec such as actors, steps, decisions, and exceptions.
2. BPMN Designer Agent
   - Converts the intermediate spec into BPMN 2.0 XML.
   - Preserves essential process structure including start/end events, gateways, and sequence flows.
3. BPMN Validator Agent
   - Validates XML syntax and basic BPMN rules.
   - Returns machine-readable errors.
4. Critic/Refiner Agent
   - Fixes XML based on the reported errors.
   - Minimizes changes to already-correct sections.

## 3) Workflow

1. The user submits a requirement.
2. The Supervisor calls the Process Analyst.
3. The Supervisor sends the spec to the BPMN Designer to generate XML.
4. The Supervisor calls the BPMN Validator to check the result.
5. If validation fails, the Supervisor calls the Critic/Refiner and repeats validation.
6. If validation succeeds, the system returns BPMN XML plus assumptions and warnings.

## 4) Output Contract

Each agent should return output in a format that is easy for the next step to consume.

### 4.1 Analyst Output

```json
{
  "process_name": "Order to Cash",
  "actors": ["Customer", "Sales", "Warehouse"],
  "lanes": [
    {"name": "Customer", "nodes": ["S1"]},
    {"name": "Sales", "nodes": ["S2"]},
    {"name": "Warehouse", "nodes": ["S3"]}
  ],
  "steps": [
    {"id": "S1", "name": "Receive order"},
    {"id": "S2", "name": "Check stock"}
  ],
  "decisions": [
    {"id": "D1", "question": "Stock available?", "yes": "S3", "no": "S4"}
  ],
  "exceptions": ["Payment timeout"],
  "assumptions": ["Single warehouse"]
}
```

### 4.2 Designer Output

```json
{
  "process_name": "Order to Cash",
  "bpmn_xml": "<definitions ...>...</definitions>",
  "warnings": [],
  "assumptions": ["Gateway uses exclusive split"]
}
```

### 4.3 Validator Output

```json
{
  "is_valid": false,
  "errors": [
    {
      "code": "MISSING_END_EVENT",
      "message": "Process must contain at least one endEvent",
      "location": "process:Order to Cash"
    }
  ]
}
```

## 5) Initial Validation Rules

At minimum, the validator should enforce these rules.

- XML must be parseable.
- At least one `startEvent` must exist.
- At least one `endEvent` must exist.
- Every `sequenceFlow` must have both `sourceRef` and `targetRef`.
- Every node referenced by a flow must exist.
- A gateway should not be a dead end with only incoming or only outgoing paths.

## 6) Prompt Guidance

### Analyst Prompt

- Extract the process flow into clear, unambiguous steps.
- Identify unknowns when information is missing.
- Return JSON only, following the defined schema.

### Designer Prompt

- Accept the JSON spec and generate BPMN 2.0 XML.
- Do not include long explanations; return only the defined output contract.
- Ensure the result includes both a `startEvent` and an `endEvent`.
- When lanes are provided, generate a `laneSet` and matching BPMN DI lane shapes so the output renders as a swimlane diagram.

### Validator Prompt

- Validate both syntax and structural rules.
- Return JSON with `is_valid` and `errors`.
- Each error must include `code`, `message`, and `location`.

### Refiner Prompt

- Fix only the issues reported by validation.
- Avoid rewriting the entire file.
- Return the same output format as the Designer.

## 7) Mapping To The Current Codebase

This project already has a Supervisor and Sub-agents, so it can be extended directly.

- Add sub-agents in `src/sub_agents.py`
  - `analyst`
  - `bpmn_designer`
  - `bpmn_validator`
  - `bpmn_refiner` (or reuse the existing `critic` with a revised prompt)
- Add tools so the supervisor can call each role.
- Update the supervisor system prompt so it runs as a pipeline with a retry limit such as 3 rounds.

## 8) Production Readiness Criteria

- BPMN output should be parseable every time.
- Validation should pass for more than 90% of the prepared test prompts.
- When validation fails, the error report must be actionable.
- Maintain at least 10 golden test cases covering simple flows, decisions, and exceptions.

## 9) Example Command

```bash
python src/main.py "Design a leave approval process with a manager, HR, and an incomplete document case"
```

Expected output:

- BPMN XML
- Assumptions used by the system
- Warnings or questions that need clarification

## 10) Recommended Next Steps

1. Add a shared process spec schema in code.
2. Add a rule-based validator in Python first without relying only on the model.
3. Expand later into hybrid validation using rules plus an LLM critic.
4. Add a test set for continuous quality evaluation.
