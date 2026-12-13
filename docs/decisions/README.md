# Confirmed planning decisions and open questions

[Documentation index](../README.md)

## Confirmed product decisions

| Area | Direction |
| --- | --- |
| Audience | Students |
| Processing | Local during development, with cloud services planned for deployment |
| Reference sources | Course materials supplied by the student |
| Transcript correction | Automatically apply well-supported corrections, preserve uncertainty for unclear passages |
| Memory saving | Automatic for now, with configurable approval controls in future work |
| Meeting scope | Online-meeting transcription and meeting gap analysis grouped as future work |
| MVP input | Listen to classroom audio live through icon controls |
| MVP output | Generate notes after listening stops and automatically save notes and lecture context |
| Capture expansion | Uploaded audio recordings and full lecture-video import follow the MVP |
| Interface | Icon and listening controls for the MVP; course-management application follows later |
| Platforms | Windows plus future independently usable iOS, without requiring a running Windows host |
| Display | Future Meta display glasses integration |

## Architecture proposals

Keep the transcript, validation, retrieval, generation, and memory workflows consistent across local and cloud deployments. Provider adapters supply environment-specific execution. A modular Python backend, SQLite prototype storage, and shared API contracts remain inherited candidates.

Organize materials by year, teaching period, subject, lecture, and topic. Retain source text, correction history, and evidence links. Deadline detection and calendar integration remain undecided.

## Open questions

- Audio buffering and retention for validation and later replay.
- Prioritization of deadline detection and calendar synchronization.
- Cloud providers, account onboarding, and per-student isolation.
- Supported languages and criteria for automatically applying corrections.
- Audio and document retention limits.
- Meeting-gap criteria and exact Meta glasses model.
- iOS processing division and offline support.

See [future implementations](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md).
