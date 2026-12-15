# Future platform integrations, meeting transcription, and lecture-video ingestion

[Rika documentation index](README.md)

These future implementations were requested during the December 2026 scope discussion. Priorities, dates, technologies, and acceptance thresholds are open for review.

## Meta display glasses integration

The requested display target is Meta display glasses. The exact model, supported developer interface, input methods, and deployment permissions remain technical decisions.

Potential views include lecture status, captions, contextual prompts, and study reminders. These are interface proposals. Decide whether the display is a companion to another host or can run any processing itself. Define when source material is transmitted to the device.

## macOS support

The user's term “maco” is interpreted as macOS for this proposal and remains subject to confirmation.

Evaluate desktop packaging, microphone and system-audio permissions, capture devices, file import, background jobs, and local inference. Platform-specific window transparency and orb behavior require verification on macOS.

Proposed acceptance is completion of the same import, validation, review, and study workflow on macOS with recoverable recording and file-access failures.

## iPhone and iOS support

Provide a student interface for accessing subjects, importing files, reviewing transcripts, studying, and viewing confirmed commitments.

iOS must work independently of a running Windows computer. The platform target includes Windows and iOS. Independent use may access the planned cloud backend; it does not by itself require all models to run on the phone. On-device processing and offline capability remain technical decisions.

Define account access, synchronization conflicts, recording permissions, background execution, storage, and battery usage for the selected iOS architecture.

Native versus cross-platform UI, minimum iOS version, notifications, and distribution remain open decisions.

## Online-meeting transcription and gap analysis

Online-meeting transcription and gap analysis are one future feature group within the student-focused plan. Gap analysis refers to meeting analysis here. Detailed criteria for what constitutes a meeting gap remain open.

Extend lecture transcription to online meetings. Capture options may include an authorized system-audio source, a supported provider integration, or imported meeting recordings. Provider-specific capabilities require investigation.

Apply the contextual validation pipeline to meeting transcripts with relevant agendas and documents when available. Preserve timestamps, uncertain wording, and evidence references. Speaker identification is a possible extension requiring evaluation.

Show capture status and obtain appropriate recording permission. Candidate actions, dates, and participant details retain source references and require review before calendar changes.

Proposed acceptance covers intelligible multi-speaker audio, interruptions, capture failure, automatically applied supported corrections, source-linked meeting notes, and traceable meeting-gap findings. Meeting notes can reference participant-provided materials; expanding content retrieval beyond student-supplied course materials requires a separate scope decision.

### Abrupt meeting-end detection (Free plan)

If recording stops unexpectedly during an Idle meeting, Rika should show which meeting was interrupted and when the last transcript entry was saved. Offer two choices, including after a restart if Rika closed during capture.

- **Resume recording** continues in the same meeting folder and marks the gap in the timeline so the user can see which part is missing.
- **Finish and extract** ends the meeting at the last complete saved entry and processes the remaining transcript once.

An intentional mute pauses the meeting. Switching away from Idle or quitting normally ends it. These actions should bypass the interruption prompt.

The [Idle recovery work in #1](https://github.com/BoomKhqii/PT/issues/1) preserves saved speech after an interruption. This future Free plan feature adds the choice to resume or finish before Rika finalizes the interrupted meeting. Detection signals and timing remain open for testing.

## Drop-file lecture-video ingestion

Allow a student to drop a full lecture video into a subject workspace. Rika processes the complete recording and generates a navigable transcript, notes, and study resources with timestamps.

Proposed flow:

```mermaid
flowchart TD
    A[Drop lecture video] --> B[Validate file and select subject]
    B --> C[Persist source and enqueue processing]
    C --> D[Extract timestamped audio]
    C --> E[Extract slide changes, frames, and visible text]
    D --> F[Transcribe the full recording]
    E --> G[Align visual material and supplied PDFs]
    F --> H[Validate transcript using audio and related sources]
    G --> H
    H --> I[Review uncertainty and inspect processing coverage]
    I --> J[Generate notes, topic navigation, questions, and candidate deadlines]
```

The goal is to help students review the whole lecture through generated materials and targeted replay. Full-recording coverage must be visible. Short summaries can omit details, and complete coverage cannot guarantee every important concept is captured.

- Retain timestamps for explanations, examples, assignment announcements, and topic changes.
- Include visual evidence from diagrams, demonstrations, equations, code, and slides where processing supports it.
- Display unprocessed spans, unclear audio, and unsupported visual content.
- Provide links to replay the original video at the cited timestamp.
- Support progress, cancellation, resumable jobs, and large-file limits.
- Evaluate topic and detail coverage against manually reviewed recordings.

Video decoding, frame selection, OCR, visual interpretation, supported formats, and resource limits remain unselected.

## Relationship to the approved MVP

Live classroom listening is included in the approved icon-based MVP. Uploaded audio recordings and lecture videos extend this workflow after the MVP. Meeting transcription and meeting gap analysis also remain future work.

See the [six post-MVP stages](../development/post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md) for the proposed expansion sequence.

## Configurable memory saving and approval

The current MVP default is automatic memory saving. Future controls can let students choose what is saved automatically and what requires approval. Specific controls, sensitivity categories, and interface behavior remain to be designed.

## Cloud deployment

Use local processing during development and cloud services when deploying. Preserve the workflow contracts for transcription, contextual validation, retrieval, generation, and persistence across both environments.

Provider adapters can change where operations execute. Cloud deployment additionally needs account authorization, per-student storage boundaries, job execution, credential handling, and data-transfer rules. Providers, models, hosting, and retention details remain open.

## Shared dependencies

These extensions depend on stable source identifiers, transcript versioning, review states, persistent jobs, ownership rules, retention controls, and traceable notes. The [validation architecture](context-aware-lecture-transcript-validation-and-correction-architecture.md) supplies the common correction flow.
