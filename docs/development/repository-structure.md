# Proposed student-workspace module layout

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

This is a logical organization proposal. It does not describe or move the current codebase.

```text
apps/
  desktop/             Student interface and optional orb
  dashboard/           Course navigation and review UI
backend/
  api/                 Requests, uploads, and progress events
  core/                Workflow state, planning, and verification
  inference/           Model adapters and prompts
  capture/             Audio sources, recording, and timestamps
  transcription/       Recognition and segment alignment
  transcript_review/   Context validation, corrections, and review states
  knowledge/           Extraction, chunking, retrieval, and citations
  academic/            Notes, quizzes, and saved study feedback
  memory/              Student context and long-term recall
  documents/           Export and rendering
  tools/               Validated operations and permissions
  integrations/        Calendar and supplied course-file adapters
  scheduling/          Tasks and reminders
  storage/             Academic records and managed file references
  jobs/                Background processing and recovery
  security/            Authorization and credentials
  telemetry/           Execution tracing and evaluation data
migrations/
tests/
docs/
```

Package names, repository root naming, and future native-client locations remain open for review. See [future implementations](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md).
