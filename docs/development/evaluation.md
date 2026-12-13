# Student-workspace evaluation proposal

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

Evaluate with manually checked lecture excerpts and course materials. Include technical terminology, accented and multilingual speech, noise, missing PDF content, contradictory sources, and legitimate digressions.

| Area | Measure or acceptance behavior |
| --- | --- |
| Speech recognition | Word error rate and technical-term errors against checked audio |
| Contextual correction | Accuracy before and after correction, false corrections, and preservation of meaning |
| Uncertainty | Detection and visible handling of unresolved spans |
| Provenance | Correct timestamps, PDF pages, and document versions |
| Retrieval | Recall on labeled questions and citation accuracy |
| Study resources | Grounding, topic coverage, and question-answer consistency |
| Learning history | Correct attribution of attempts, feedback, and progress |
| Scheduling | Reviewed dates, timezone handling, and duplicate prevention |
| Persistence | Restart recovery and consistent transcript versions |
| Privacy | Deleted records and derived indexes stop appearing in retrieval |
| Video ingestion | Coverage of the full recording, visual references, and visible processing gaps |
| Performance | Transcription throughput, correction latency, and resource use on target hardware |

Numeric acceptance thresholds require an agreed dataset and deployment target. They remain open for review.

See the [transcript validation evaluation proposal](../rika/context-aware-lecture-transcript-validation-and-correction-architecture.md).
