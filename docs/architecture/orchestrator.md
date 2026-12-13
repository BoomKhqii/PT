# Student workflow orchestration

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

The orchestrator selects workflows, retrieves context, tracks progress, coordinates tools, and verifies results.

```mermaid
flowchart TD
    A[Student request or new lecture material] --> B[Resolve subject and teaching period]
    B --> C[Retrieve relevant conversation, memories, and sources]
    C --> D{Requested workflow}
    D --> E[Transcribe and validate lecture]
    D --> F[Answer or explain with evidence]
    D --> G[Generate study material and evaluate attempts]
    D --> H[Extract and review academic commitments]
    E --> I[Tool validation and review when required]
    G --> I
    H --> I
    I --> J[Execute and verify]
    J --> K[Save state, provenance, and results]
    F --> K
    K --> L[Return response, artifact, or progress]
```

Simple navigation and record lookup can use deterministic handlers. Lecture processing, contextual correction, and study generation require multiple stages. LangGraph is a candidate for persisted workflow state and review checkpoints.

A transcript-validation workflow receives timestamped audio, raw text, surrounding speech, and relevant PDF passages. It retains uncertain spans and inspectable corrections. See the [validation architecture](../rika/context-aware-lecture-transcript-validation-and-correction-architecture.md).

Long-running work uses background jobs with cancellation, retry limits, progress, and restart recovery. Review decisions and job results must be persisted before downstream generation proceeds.
