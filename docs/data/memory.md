# Memory architecture

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Rika plans to support persistent, user-controlled memory.

The design separates conversation and user memory from the document knowledge index.

Memory Manager

Retrieval · Consolidation · Correction · Retention rules

Working Memory

Current request, recent turns, workflow state

Episodic Memory

Past interactions, outcomes, completed tasks

Semantic Memory

Automatically saved facts, preferences, courses, and goals

Knowledge Index

Lectures, notes, documents, source citations

### Memory lifecycle

```
Conversation / Tool Result
        |
        v
Memory candidate extraction
        |
        v
Relevance + sensitivity classification
        |
        v
Automatic saving under current defaults
        |
        v
Store structured memory with provenance
        |
        v
Index for retrieval
        |
        v
Retrieve when relevant
        |
        v
Correction / expiration / deletion
```

Each long-term memory should have a stable ID, source, creation date, last update, confidence or verification status, and retention policy.

A memory about a timetable must not be treated as permanently true. When an updated timetable arrives, Rika needs to supersede the earlier record rather than retrieve both as equally authoritative.

The system must support reviewing, correcting, exporting, and deleting memories, including their associated retrieval-index entries.

## Student learning records

Maintain student preferences and goals, source-linked academic knowledge, and learning history as distinct record groups. Question attempts and feedback need topic and subject references. Transcript guesses retain their review state when used by downstream tools. Accepted corrections supersede prior versions and update derived retrieval entries.

## Current saving policy

Memory is saved automatically for the MVP. Configurable rules and approval before saving belong to [future implementations](../rika/future-platform-integrations-meeting-transcription-and-lecture-video-ingestion.md). Provenance and deletion support remain part of the proposed storage design.
