# End-to-end example: Academic workflow

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Consider this request:

> "Use my Data Science course materials and corrected transcript to generate a study guide with explanations and practice questions."

This is a post-MVP study-workflow proposal. The approved MVP generates notes after live classroom listening and saves them to memory. Revision PDFs, practice questions, and broader study resources follow in [post-MVP study tools](../development/post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md).

The workflow would be:

1. Receive input: Accept the student's request and resolve its lecture or subject.
2. Classify: Identify the request as an academic document-generation workflow.
3. Resolve context: Identify the relevant Data Science course and current semester.
4. Retrieve performance: Load relevant saved question attempts and feedback when available.
5. Retrieve documents: Search versioned transcripts with automatically applied supported corrections, lecture PDFs, notes, and practice exams, preserving timestamps and page citations.
6. Create study plan: Determine explanations, examples, and exercises from the requested course topics.
7. Generate content: Produce structured sections with source references and answer keys.
8. Validate: Check topic coverage, citation integrity, question-answer consistency, and document completeness.
9. Render: Generate the PDF in a temporary workspace, inspect the output, then publish it to the approved destination.
10. Respond: Display the file in the dashboard, give its location, and report the actual completion status.

This workflow combines retrieval, persistent state, reasoning, document generation, orchestration, and tool execution.

It also creates measurable outcomes: correct retrieval, useful practice questions, reliable citations, successful file generation, and improved study performance.

Use transcript review states to identify uncertain material. Generated questions and explanations need traceable evidence, and attempts feed the learning history. See [transcript validation](../rika/context-aware-lecture-transcript-validation-and-correction-architecture.md).
