# Rika MVP phases and post-MVP direction

[Documentation index](../README.md)

Status: the five MVP phases below were approved during planning. Features are planned capabilities, with implementation completion to be verified separately.

## Approved MVP goal

Use the Rika icon to listen during class, transcribe the lecture, validate the transcript against lecture context and supplied course PDFs, generate notes after listening stops, and save notes and lecture context to memory.

```text
Rika icon -> Start classroom listening -> Transcribe -> Validate
          -> Stop listening -> Generate notes -> Save to memory
```

## MVP phases

| Phase | Work | Completion check |
| --- | --- | --- |
| 1. Connect the existing foundation | Bring the existing processing, memory, and icon together, with listening controls and status | Start and stop a session from the icon |
| 2. Implement classroom listening | Capture microphone audio and produce a timestamped transcript; report interruptions | Capture a lecture session and make interruptions visible |
| 3. Validate transcription | Use surrounding speech and supplied course PDFs to correct supported recognition errors automatically; flag uncertainty | Inspect original text, corrected wording, and supporting evidence |
| 4. Generate notes after listening | Turn the completed transcript into organized lecture notes using course materials for context | Stopping a session produces grounded lecture notes |
| 5. Save and verify the complete flow | Store notes and lecture context, verify retrieval across restarts, and handle failures | Notes remain retrievable after restarting Rika and failed saves are visible |

## MVP boundaries

The visible interface is the Rika icon with controls and status needed for the listening workflow. The broader course-management application belongs to post-MVP work.

Develop locally. Cloud deployment follows the MVP. Uploaded recordings, lecture-video ingestion, quizzes, flashcards, revision guides, independent iOS, macOS, Meta display glasses, online meetings with gap analysis, and configurable memory-save approval are expansion work.

Deadline detection and calendar sync remain undecided.

## Post-MVP suggestions

**Free plan — [Abrupt meeting-end detection](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md#abrupt-meeting-end-detection-free-plan).** When recording stops unexpectedly, let the user resume the same meeting or finish and extract the saved transcript.

The six proposed stages are note quality and recall improvements, a course workspace, study tools, recorded-lecture ingestion, cloud deployment, and independent iOS access. See [post-MVP stages](post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md) and [future implementation details](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md).
