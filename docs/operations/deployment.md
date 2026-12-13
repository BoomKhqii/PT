# Deployment proposals for the student workspace

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

Windows is the initial development environment inherited from Rika. A local prototype can run the application interface, Python backend, background worker, inference runtime, SQLite, and managed source files on one machine.

Rika targets students. Processing is local during development, with cloud services planned for deployment. The logical workflows remain consistent across environments. Cloud provider, account onboarding, synchronization, backup ownership, and per-student data isolation require technical design.

macOS, iOS, and Meta display support are tracked in [future implementations](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md). iOS must be independently usable without a running Windows computer. Cloud-backed processing can support this; on-device models and offline behavior require separate evaluation.

Any remote deployment requires authenticated access and an explicit ownership boundary for recordings, documents, memories, and study records. Recovery must cover both structured data and the source files its records reference.
