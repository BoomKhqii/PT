# Rika icon and classroom listening interface

[Documentation index](../README.md)

The approved MVP interface is the Rika icon with controls and status for starting and stopping classroom listening.

## MVP flow

```text
Start from icon -> Capture classroom audio -> Transcribe
                -> Validate with lecture context and supplied PDFs
                -> Stop listening -> Generate notes -> Save to memory
```

Provide visible listening state, stop controls, and feedback for interruptions, processing, and failed saves. Produce notes after the listening session ends.

Automatically apply well-supported transcript corrections and flag uncertain spans. Preserve source text, correction evidence, and available timestamps so results remain inspectable. Audio retention and the exact inspection interaction remain design details.

## Expanded interfaces

Course navigation, lecture libraries, editing, study activities, and a full dashboard are post-MVP features. PySide6 / Qt and React + TypeScript remain candidates from the earlier architecture, subject to implementation decisions.

See [approved MVP phases](../development/roadmap.md) and [post-MVP stages](../development/post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md).
