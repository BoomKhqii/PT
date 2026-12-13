# Academic Agent — first major release

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Purpose: Manage course knowledge, lecture validation, study activities, and academic commitments.

Academic Supervisor

Select workflow · Manage academic context · Verify results

Knowledge

Lectures, PDFs, search

Study

Tutoring, quizzes, grading

Documents

PDFs, notes, reports

Planning

Exams, tasks, reminders

Its capabilities include:

| Capability             | Implementation                         |
| ---------------------- | -------------------------------------- |
| Import lectures        | Audio and PDF ingestion with timestamps and source metadata |
| Validate transcripts | Contextual review using audio and relevant PDF passages |
| Recall information     | Hybrid retrieval + cited evidence      |
| Explain concepts       | LLM with grounded context              |
| Create study materials | Study workflow + document renderer     |
| Generate mock exams    | Question generator + rubric manager    |
| Grade responses        | Rubric-based evaluation with feedback  |
| Save study feedback | Store student attempts and feedback for later recall |
| Manage assessments     | Calendar and task integrations         |
| Generate PDFs          | Structured content + PDF renderer      |
| Progress tracking      | Assignment and assessment records      |

For example, Rika could maintain a knowledge hierarchy of `Academic year -> Teaching period -> Subject -> Lecture -> Topic -> Source`.

Student attempts and feedback can reference course topics. Automated diagnosis of student mastery is a separate proposal and is not a confirmed MVP requirement. Meeting gap analysis belongs to future meeting support.

Confirmed academic dates, study sessions, and reminders are coordinated through the scheduling tools. Lecturer details and assignment information retain their source references. See [scheduling](../operations/scheduling.md).
