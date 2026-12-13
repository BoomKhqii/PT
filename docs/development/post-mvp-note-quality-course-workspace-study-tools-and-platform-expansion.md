# Post-MVP stages for note quality, course organization, study tools, and platform expansion

[Documentation index](../README.md) · [MVP roadmap](roadmap.md)

Status: post-MVP suggestions included at the user's request for planning. Delivery dates and detailed acceptance criteria remain open.

## Starting point

The approved MVP uses the Rika icon to start and stop classroom listening, transcribes and validates the lecture using supplied course PDFs, generates notes after listening ends, and saves notes and lecture context to memory. Basic retrieval across restarts is included in the MVP.

## Suggested stages

| Stage | Suggested work | Student outcome |
| --- | --- | --- |
| 1. Improve note quality and recall | Evaluate notes against actual lectures, improve technical-term corrections, and improve source references and retrieval of past sessions | More dependable notes and answers about previous classes |
| 2. Build the course workspace | Organize lectures and PDFs by year, teaching period, subject, and topic, with search and editing | Manage an entire semester in a student workspace |
| 3. Add study tools | Generate quizzes, flashcards, revision guides, and explanations from saved lectures; store attempts and feedback | Practice using the student's course content |
| 4. Add recorded-lecture ingestion | Accept uploaded audio and video, process full recordings, provide timestamped navigation, and incorporate supported visual content | Review missed classes and prerecorded lectures |
| 5. Deploy cloud services | Add student accounts, isolated storage, cloud processing, durable background jobs, and usage limits | Make Rika available to other students across devices |
| 6. Add independent iOS access | Capture lectures, access notes, and study through an iOS client using the deployed backend | Use Rika without a Windows computer running |

The first stage improves the MVP's existing notes and recall. The course workspace and study tools expand the interface and outputs after the icon-based MVP.

## Scope carried forward

- Use supplied course materials as the reference content.
- Automatically apply well-supported transcript corrections and retain uncertainty for ambiguous speech.
- Save memories automatically under the current policy.
- Keep the logical processing workflow consistent when replacing local execution with cloud services.
- Independently usable iOS can use cloud processing. Offline operation and on-device inference remain open decisions.

## Other future or undecided work

- Deadline detection and calendar synchronization remain undecided, with prioritization left to the project owner.
- Add memory inspection, correction, deletion, and configurable save-approval controls in the expanded product.
- Group online-meeting transcription and meeting gap analysis as one future capability.
- Track macOS and Meta display glasses separately from the six-stage sequence.

See [future implementation details](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md) for these extensions.
