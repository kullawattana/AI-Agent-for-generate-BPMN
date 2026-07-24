# Sequence Diagram

This diagram shows the main runtime interaction for BPMN-oriented requests.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI as src/main.py
    participant Supervisor as Supervisor Agent
    participant Analyst as bpmn_analyst
    participant Designer as bpmn_designer
    participant Validator as bpmn_validator
    participant Refiner as bpmn_refiner

    User->>CLI: Run task prompt
    CLI->>Supervisor: invoke(messages=[user task])
    Supervisor->>Analyst: Extract process spec
    Analyst-->>Supervisor: JSON process spec
    Supervisor->>Designer: Generate BPMN XML
    Designer-->>Supervisor: JSON with bpmn_xml
    Supervisor->>Validator: Validate BPMN XML
    Validator-->>Supervisor: Validation result

    alt Validation failed
        loop Up to 3 refinement rounds
            Supervisor->>Refiner: Fix XML using validator errors
            Refiner-->>Supervisor: Refined BPMN XML
            Supervisor->>Validator: Re-validate BPMN XML
            Validator-->>Supervisor: Validation result
        end
    end

    Supervisor-->>CLI: Summary + assumptions + warnings + BPMN XML
    CLI->>CLI: Extract BPMN XML from response

    alt --save-bpmn enabled
        CLI->>CLI: Write BPMN XML to .bpmn file
    end

    CLI-->>User: Print BPMN XML or final text
```

For non-BPMN prompts, the supervisor can call the `planner`, `researcher`, and `critic` tools instead of the BPMN pipeline and then return a synthesized response.