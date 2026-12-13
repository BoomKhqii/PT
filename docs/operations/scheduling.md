# Scheduling and proactive intelligence

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Rika should eventually do more than respond to commands. It should also manage explicitly authorised reminders and scheduled tasks.

```mermaid
flowchart TD
    A[User creates task] --> B[Task store]
    B --> C[Scheduler]
    C --> D{Trigger reached?}
    D -->|No| C
    D -->|Yes| E[Check state and permissions]
    E --> F[Enqueue background job]
    F --> G[Execute action]
    G --> H[Verify result]
    H --> I[Notification]
    I --> J[Update schedule and history]
```

Example:

"Rika, remind me three days before my Data Science assessment."

The scheduler saves the event, calculates the trigger using the configured timezone, and dispatches a notification when due.

It must account for Windows sleep, restarts, missed executions, duplicate triggers, daylight-saving changes, and tasks that become invalid because an assessment date changes.

The initial scheduler uses deterministic execution. Agent-based review of scheduled tasks is a possible later extension.

Dates detected in lectures or uploaded materials are candidates until reviewed. Retain the source passage or audio timestamp, resolved date, timezone, and confirmation state. Updated assessment dates must reconcile linked tasks and calendar entries.
