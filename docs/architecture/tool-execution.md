# Tool execution architecture

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Rika requires a tool registry: a collection of predefined actions the assistant may request.

The LLM should only produce a structured proposal. A separate tool executor validates permissions, inputs, environment, and expected effects.

### Example tool contract

```
{
  "name": "academic.generate_revision_pdf",
  "version": "1.0",
  "description": "Generate a PDF revision guide",
  "input_schema": {
    "unit": "string",
    "topics": ["string"],
    "output_name": "string"
  },
  "permissions": [
    "academic.read",
    "documents.create"
  ],
  "risk_level": "low",
  "requires_confirmation": false
}
```

An execution request would pass through these controls:

```
LLM proposes a tool call
    |
    v
Tool exists in registry?
    |
    v
Arguments match validated schema?
    |
    v
Is the action permitted?
    |
    v
Does it need user confirmation?
    |
    v
Execute via trusted code
    |
    v
Verify output and record audit event
    |
    v
Return structured result to orchestrator
```

A tool result should contain at least `status`, `output`, `error_code`, `artifacts`, and `execution_id`.

### Permission model

| Risk level       | Examples                                     | Default treatment                     |
| ---------------- | -------------------------------------------- | ------------------------------------- |
| Read-only        | Search lecture, read task                    | Allow within approved scope           |
| Low-impact write | Create new revision PDF                      | Allow in designated workspace         |
| Moderate write   | Edit a document, create a reminder           | Validate and confirm when appropriate |
| High-impact      | Delete files, send messages, change settings | Explicit confirmation                 |

Each academic workflow receives access only to its required tools and sources.

Permissions must be enforced by code, not solely through the model's system prompt.
