# Reliability and observability

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

### Error-handling policy

| Failure                          | Expected behavior                           |
| -------------------------------- | ------------------------------------------- |
| Recording source unavailable | Show capture failure and preserve existing lecture data |
| Speech transcription fails | Preserve the recording and expose retry controls |
| Local model unavailable          | Report unavailable service; preserve task   |
| Retrieval finds no evidence      | State that source evidence was not found    |
| Malformed tool arguments         | Reject before execution                     |
| Calendar service offline         | Queue only when explicitly appropriate      |
| PDF rendering fails              | Preserve structured draft and error         |
| Windows restarts during workflow | Restore from persisted checkpoint           |
| Duplicate scheduled event        | Idempotency check prevents duplicate action |
| Unauthorized request             | Deny operation and log reason               |

Observability should include latency, memory usage, model performance, retrieval effectiveness, tool failures, and workflow completion rates.

Keep an `execution_id` across the orchestrator, tool calls, and logs so you can trace one user request through the entire system.

Track raw and corrected transcript versions. Failed or rejected corrections must not overwrite source text. If PDF evidence is missing or audio is ambiguous, retain uncertainty. Report partial lecture coverage and processing gaps explicitly.
