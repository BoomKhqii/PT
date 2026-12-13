# Academic workflow organization

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

The revised plan groups capabilities around student activities.

- Lecture ingestion, transcription, and contextual validation.
- Academic retrieval and source-grounded explanations.
- Notes, practice questions, and saved study feedback. Meeting gap analysis is grouped with future online-meeting support.
- Academic tasks, deadlines, and calendar synchronization.

These can share one orchestrator, inference service, and storage layer. Independent model agents for each capability remain an implementation choice.

See [academic workflows](academic.md), [orchestration](../architecture/orchestrator.md), and [student scope](../rika/student-workspace-scope-learning-workflows-and-academic-organization.md).
