# Technology candidates and selection status

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. This document describes planned behavior. Technical choices and implementation sequences marked as proposals require review.

These technologies come from the earlier Rika plan. Their suitability for Rika's revised scope remains to be evaluated.

| Area | Candidate | Planned role |
| --- | --- | --- |
| Backend | Python 3.11+ | Ingestion, orchestration, tools, and processing |
| API | FastAPI | File import, study requests, and progress events |
| Workflow engine | LangGraph | Stateful multi-step processing and review checkpoints |
| Local inference | Ollama with a benchmarked Qwen model | Context validation, grounded answers, and study generation |
| Speech recognition | Whisper through whisper.cpp | Timestamped lecture transcription |
| Desktop | PySide6 / Qt | Capture, uploads, transcript review, and study interaction |
| Dashboard | React + TypeScript | Subject navigation, documents, memory, and progress |
| Structured storage | SQLite | Academic records, memory, jobs, and review history |
| Keyword retrieval | SQLite FTS5 | Search transcript and document text |
| Semantic retrieval | FAISS or equivalent | Retrieve related passages using embeddings |
| Document processing | PyMuPDF, python-docx, ReportLab | Extraction and document export |
| Scheduling | APScheduler | Persistent academic reminders |
| Integrations | Provider adapters | Calendar synchronization and student-supplied course files |
| Testing | pytest and integration tests | Workflow, retrieval, correction, and recovery checks |

The earlier model candidate was `qwen3.5:4b`. Model size, context requirements, multilingual support, latency, and validation quality need benchmarks. Embedding, reranking, OCR, and video-processing components remain unselected.

Local development and cloud deployment are the confirmed processing direction. The same logical workflows will use environment-specific providers. Cloud infrastructure and independently usable iOS still require platform design.

Wake-word detection and speech synthesis are optional interaction extensions. They have no milestone dependency in the revised student workflow.
