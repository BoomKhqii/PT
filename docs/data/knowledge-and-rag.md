# Document intelligence and RAG

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

RAG stands for Retrieval-Augmented Generation. It allows Rika to locate relevant information from stored materials before asking the LLM to produce an answer.

### Ingestion pipeline

```text
Source document -> Extract text / OCR when needed -> Chunk with source metadata
                -> Generate embeddings -> Store text and metadata -> Index for retrieval
```



Source identifiers must travel with every chunk. For lecture PDFs, record the lecture, section, page, extraction quality, and document version.

### Retrieval pipeline

```
User question
     |
     v
Query normalization
     |
     +--> Full-text search (FTS5)
     |
     +--> Semantic similarity search
     |
     v
Merge and deduplicate results
     |
     v
Rerank relevant evidence
     |
     v
Fetch source excerpts + metadata
     |
     v
Grounded LLM response
     |
     v
Return explanation + page citations
```

The design uses SQLite FTS5 for full-text search.

For your academic use case, the system should prefer original lecture material when asked what a lecturer taught. It should distinguish that from general explanations based on model knowledge.

Scanned PDFs may require an OCR fallback, while slides containing charts, diagrams, and tables may need separate visual extraction. Plain-text chunking alone will not reliably preserve every figure.

## Transcript validation retrieval

Use the selected subject, lecture, transcript span, and nearby speech to retrieve relevant PDF passages. Retain page and version references. A topic mismatch is a signal for review. Audio evidence determines whether suggested wording is supported. Version accepted corrections and refresh affected indexes.
