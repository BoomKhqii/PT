# Rika system architecture

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

Rika is aimed at students and brings transcripts, supplied course materials, and student interaction into a subject-organized workspace. The approved MVP provides live classroom listening through the Rika icon, contextual transcription validation, notes generated after stopping, and automatic memory storage. A full course workspace, quizzes, and uploaded recordings or videos are post-MVP capabilities.

```mermaid
flowchart TD
    A[Live classroom audio and supplied course PDFs] --> B[Application gateway]
    C[Student chat and study interface] --> B
    B --> D[Workflow orchestrator]
    D --> E[Transcription and contextual validation]
    D --> F[Academic retrieval and study generation]
    D --> G[Learning history and scheduling]
    H[Relevant PDF passages and audio evidence] --> E
    E --> I[Automatically applied corrections and unresolved spans]
    I --> F
    J[Student memory and course knowledge] --> D
    D --> K[Validated tools and background jobs]
    K --> L[Managed files and optional calendar integration]
```

Organize course materials by year, teaching period, subject, lecture, and topic. Preserve original transcripts and source materials alongside corrected versions. Generated notes and quizzes retain evidence references.

The application assembles context, checks permissions, runs allowed operations, verifies results, and returns progress or artifacts. The document knowledge index, student memory, and learning history have distinct records and retrieval responsibilities.

The initial development environment is Windows. Other platforms and display integrations are tracked in [future implementations](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md). Processing is local during development, with cloud services planned for deployment. Provider and account architecture details remain open.
