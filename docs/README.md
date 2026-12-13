# Rika documentation

Rika is planned as a student workspace for lecture capture, contextual transcript validation, course materials, study activities, academic memory, and scheduling.

## Product direction

- [Student workspace documentation](rika/README.md)
- [Student scope, learning workflows, and academic organization](rika/student-workspace-scope-learning-workflows-and-academic-organization.md)
- [Context-aware transcript validation and correction](rika/context-aware-lecture-transcript-validation-and-correction-architecture.md)
- [Future platforms, displays, meetings, and lecture-video ingestion](rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md)

## Architecture

- [System overview](architecture/overview.md)
- [Technology candidates](architecture/technology-stack.md)
- [Workflow orchestration](architecture/orchestrator.md)
- [Tool execution](architecture/tool-execution.md)
- [Security and privacy](architecture/security.md)
- [Proposed decisions and open questions](decisions/README.md)

## Academic capabilities

- [Workflow organization](agents/README.md)
- [Academic workflows](agents/academic.md)
- [Revision-guide workflow](workflows/academic-study-guide.md)

## Data and interfaces

- [Memory](data/memory.md)
- [Document retrieval](data/knowledge-and-rag.md)
- [Storage](data/storage.md)
- [Lecture capture and desktop interface](interfaces/voice-and-desktop.md)
- [API and progress events](interfaces/api-and-events.md)

## Operations and development

- [Scheduling](operations/scheduling.md)
- [Reliability](operations/reliability.md)
- [Deployment](operations/deployment.md)
- [Approved MVP phases](development/roadmap.md)
- [Post-MVP stages for quality, course organization, study tools, and platform expansion](development/post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md)
- [Evaluation](development/evaluation.md)
- [Repository layout proposal](development/repository-structure.md)
- [Engineering goals](development/engineering-goals.md)

## Current planning boundaries

Rika targets students. Development uses local processing, with cloud services planned for deployment. Reference content comes from supplied course materials. Supported transcript corrections and memory saves are automatic. The approved MVP uses icon-controlled classroom listening, transcript validation, notes after stopping, and memory storage. Course-workspace expansion, study tools, recording/video uploads, and meetings with gap analysis follow later. Deadline detection and calendar sync remain undecided. See [confirmed decisions](decisions/README.md).

## Scope and status

The December planning sketches and subsequent clarifications define the current product direction. Earlier Rika architecture informs shared infrastructure. The documentation now focuses on student workflows. Proposed platforms and expansions are collected in the future-implementations document.

This documentation update does not establish implementation completion. Milestone order and inherited technology candidates are proposals for review.
