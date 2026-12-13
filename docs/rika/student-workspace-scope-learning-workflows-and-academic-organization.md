# Student workspace scope, learning workflows, and academic organization

[Rika documentation index](README.md)

Status: proposed product direction based on the December 2026 planning sketches.

## Product direction

Rika is planned as a student workspace that captures lectures, organizes academic materials, retrieves prior learning context, generates study resources, and tracks academic commitments.

The target audience is students. Online-meeting support and meeting gap analysis are grouped as future capabilities. Initial development uses local processing, with cloud services planned for deployment.

## Inputs

- Live classroom audio captured during the MVP listening session.
- Supplied course PDFs used for contextual transcript validation.
- Uploaded recordings and lecture videos as future inputs.
- Uploaded PDFs, lecture slides, notes, and other academic files.
- Student questions and answers to practice activities.
- Course information and confirmed academic dates.

The MVP uses the icon to start and stop listening in class. Supplying course PDFs supports validation. The broader file-management workspace and uploaded lecture recordings or videos belong to post-MVP work.

## Academic organization

Materials are organized by academic year, semester or term or quarter, subject, and topic. Lectures and their source files are associated with the relevant subject and topics.

```text
Academic year
  Teaching period (semester, term, or quarter)
    Subject
      Lecture and source materials
        Topics
```

The hierarchy represents navigation and relationships. Its database representation has not been selected. A lecture may cover several topics, and a topic may recur across lectures.

## Target learning workflow

This diagram shows the broader product vision. The approved MVP covers icon-controlled live listening, transcription, validation, notes after stopping, and memory storage. Quizzes, structured workspace management, and academic productivity are expansions; calendar scope remains undecided.

```mermaid
flowchart TD
    A[Live lecture audio] --> B[Raw transcript with timestamps]
    C[Uploaded PDFs and course files] --> D[Extract content and source metadata]
    B --> E[Validate transcript using lecture context and relevant passages]
    D --> E
    E --> F[Automatically apply supported corrections and flag uncertain passages]
    F --> G[Save lecture under subject and teaching period]
    G --> H[Generate notes, explanations, and quizzes]
    H --> I[Student attempts and feedback]
    I --> J[Save student attempts and feedback]
    J --> H
    G --> K[Extract candidate deadlines and lecturer details]
    K --> L[Review and confirm academic records]
    L --> M[Tasks and calendar synchronization]
```

Transcript validation is described in the [validation and correction architecture](context-aware-lecture-transcript-validation-and-correction-architecture.md).

## Planned capabilities

| Capability | Planned behavior |
| --- | --- |
| Lecture capture — MVP | Produce a transcript from lecture audio and retain timestamps for review |
| Contextual validation | Identify likely recognition errors using nearby speech, topic context, and relevant PDF passages |
| Notes | Generate lecture notes and summaries linked to source material |
| Practice — post-MVP | Generate quizzes and questions from course materials |
| Meeting gap analysis — future | Identify omissions and unresolved points in online meetings; detailed behavior remains to be defined |
| Study questions | Generate questions from the student's course materials |
| Academic extraction | Identify candidate deadlines, assignment information, lecturer details, and other relevant records |
| Calendar synchronization | Synchronize confirmed academic commitments through an integration |
| Multilingual support | Support multiple languages, with supported languages and evaluation criteria to be selected |
| Persistent recall | Automatically save relevant student context and learning records, then retrieve them when applicable |

## Persistent information

The proposed information model covers three groups.

- Student context includes preferences, courses, goals, and study routines.
- Academic knowledge includes lectures, documents, topics, transcripts, and source references.
- Learning history includes question attempts, feedback, recurring mistakes, and progress records.

Detected dates and contact details require source references and review before becoming confirmed records. Source documents, generated notes, and corrected transcripts retain their relationship so students can inspect where information came from.

## MVP boundary

The approved MVP uses the Rika icon to start and stop listening during class. It transcribes the lecture, validates it against lecture context and supplied PDFs, generates notes after listening stops, and automatically stores notes and lecture context in memory. Well-supported corrections apply automatically; uncertain spans stay flagged.

The course-management application, study quizzes, uploaded recordings or videos, online meetings and meeting gap analysis, additional platforms, and configurable memory-save approval are post-MVP work. Deadline detection and calendar synchronization remain undecided.

The MVP completion check is one classroom session that produces notes saved to memory and retrievable after a restart, with processing and save failures visible. See the [approved five phases](../development/roadmap.md).

## Requested future implementations

Meta display glasses, macOS support (interpreting “maco”), independent iOS use, online meetings with gap analysis, memory-save approval controls, and complete lecture-video imports are tracked in [future implementations](future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md).

## Source and memory defaults

Use the student's supplied course materials for retrieval and generation. Web search and outside reference sources are outside the current content scope. Automatically saved memories retain provenance so later corrections can be traced. Approval settings for memory saving belong to future work.
