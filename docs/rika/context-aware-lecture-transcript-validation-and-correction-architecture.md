# Context-aware lecture transcript validation and correction architecture

[Rika documentation index](README.md)

Status: planned behavior from the user's clarification, with proposed processing and review details.

## Purpose

Rika checks whether a transcript makes sense within the surrounding lecture and course materials. When speech recognition appears inaccurate, it infers a plausible intended meaning and automatically applies a correction when available evidence supports it.

The validation stage checks terminology, sentence meaning, and topic relationships. A mismatch with a PDF can indicate an error, a legitimate digression, or a disagreement between sources. Topic relevance alone cannot establish what was spoken.

## Whisper's role

Whisper transcribes audio using learned speech and language patterns. The reference implementation can condition on preceding transcript text and accept an initial prompt containing vocabulary or names. It also supports decoding fallback based on measures such as average token log probability and repetition.

Standard Whisper does not include a separate review stage that compares a completed transcript with lecture PDFs. Rika's contextual validation layer supplies that behavior. Whisper can produce text absent from the recording, so proposed corrections require evidence checks.

These details describe the OpenAI reference implementation. The earlier PT stack proposes whisper.cpp. Equivalent prompt, decoding, and timestamp behavior must be checked against the chosen runtime and version during implementation.

Sources: [Whisper transcription implementation](https://github.com/openai/whisper/blob/main/whisper/transcribe.py), [Whisper model card](https://github.com/openai/whisper/blob/main/model-card.md).

## Inputs and evidence

| Input | Role |
| --- | --- |
| Raw transcript segment | Text under review |
| Surrounding transcript | Resolve references, sentence boundaries, and ongoing discussion |
| Audio segment and timestamps | Recheck what was spoken |
| Relevant PDF passages | Identify domain terminology and possible intended concepts |
| PDF page and version metadata | Trace the contextual evidence used for a suggestion |
| Selected subject and lecture | Limit retrieval to applicable course materials |

The original recording is the primary evidence for wording. PDFs supply context. Missing source material or unclear audio can leave a passage unresolved.

## Validation flow

```mermaid
flowchart TD
    A[Lecture audio] --> B[Whisper transcription with timestamps]
    B --> C[Group transcript into passages with nearby context]
    D[Extracted PDF content and page metadata] --> E[Retrieve passages relevant to the current lecture segment]
    C --> E
    E --> F[AI checks terminology, meaning, and contextual plausibility]
    F --> G{Likely recognition error?}
    G -->|No| H[Keep the passage]
    G -->|Yes| I[Recheck audio or re-transcribe the affected span]
    I --> J{Evidence supports a correction?}
    J -->|Yes| K[Automatically apply corrected wording and record evidence]
    J -->|Unclear| L[Mark uncertain wording and suggested interpretations]
    H --> M[Versioned transcript for downstream study tools]
    K --> M
    L --> N[Optional review of unresolved wording]
    N --> M
```

Automatic application of well-supported corrections is confirmed. Passage size, evidence criteria, context length, and audio retry strategy remain implementation decisions. Unclear passages retain uncertainty instead of receiving an unsupported rewrite. Live classroom listening is part of the approved MVP.

Reference retrieval uses course materials supplied by the student. The MVP transcribes live classroom audio. Retention duration and buffering for later audio rechecks remain technical decisions.

## Example

Raw recognition output:

> We use gradient decent to minimize the lost function.

Relevant PDF terminology includes gradient descent and loss function. If the audio supports those terms, the automatically corrected text is:

> We use gradient descent to minimize the loss function.

If the lecturer audibly uses different wording, preserve that wording and attach a contextual note where needed. A polished sentence can still be an inaccurate transcription.

## Proposed correction record

For each meaningful change, retain the following information.

| Field | Purpose |
| --- | --- |
| Lecture and segment identifiers | Link the change to its source |
| Start and end timestamps | Replay the affected audio |
| Original transcript text | Inspect the recognition output |
| Corrected or suggested text | Show automatically applied wording or an unresolved suggestion |
| Correction reason | Explain the suspected recognition problem |
| PDF document, version, and page references | Inspect contextual support |
| Evidence and uncertainty notes | Record audio checks and unresolved ambiguity |
| Correction state | Distinguish automatically applied, unresolved, manually accepted, and rejected changes |
| Version history | Track later corrections and user edits |

This is a proposed data contract. Numeric confidence scores require evaluation before being presented as probabilities of correctness.

## Review and downstream use

- Keep the raw transcript available alongside the corrected version.
- Automatically apply well-supported corrections and make their evidence inspectable.
- Allow later inspection and correction without requiring approval for every supported change.
- Mark unresolved spans so later notes and quizzes can retain or exclude their uncertainty appropriately.
- Keep added explanations identifiable as generated annotations.
- Apply later user corrections to the version used for notes, retrieval, and study activities.
- Set an audio retention policy so users know how long replay and re-transcription will remain possible.

## Evaluation proposal

Evaluate against manually checked lecture excerpts, including technical vocabulary, names, accented speech, multilingual speech, noise, and legitimate topic changes.

Measure transcription accuracy before and after correction, false corrections of already accurate speech, preservation of meaning, evidence-reference accuracy, unresolved-passage detection, and processing latency. Relevance to the topic is one evaluation input. Accurate recovery of the spoken content is the correction objective.

## Open technology decisions

The earlier PT architecture lists local Ollama/Qwen inference, whisper.cpp, SQLite, and document retrieval using FTS5 with FAISS or an equivalent. Their adoption for the revised Rika scope remains to be confirmed. The validation model, embedding model, multilingual coverage, PDF-to-audio alignment method, and detailed evidence criteria have not been selected. Processing is local during development, with cloud services planned for deployment. The validation workflow remains shared across those environments.
