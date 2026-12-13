# Security and privacy architecture

[Documentation index](../README.md)

> Revised for the Rika student-workspace plan, December 2026. These are planned capabilities; inherited technology choices remain proposals.

Rika will control local applications and retain potentially sensitive academic and personal information. Security should therefore be part of its architecture from the beginning.

### Trust boundaries

```
UNTRUSTED
  User-provided documents
  Websites and external API responses
  Audio transcripts and model-generated corrections
  LLM-generated instructions
          |
          v
  Input validation / sanitization
          |
          v
TRUSTED APPLICATION LOGIC
  Permission engine
  Tool registry
  Path restrictions
  Confirmation manager
          |
          v
PRIVILEGED OPERATIONS
  File writes
  Calendar changes
  Recording and academic record changes
  Credential access via secure adapters
  Student source-file access
```

The main controls are:

- Localhost-only backend initially: Do not expose Ollama or the Rika control API directly to the internet.
- Least privilege: Each agent receives access only to approved tools and directories.
- Secret protection: Use Windows Credential Manager or an equivalent secure store for integration tokens.
- Explicit consent: Require approval for destructive actions and external side effects.
- Prompt-injection resistance: Treat retrieved documents and webpage text as data, never as authority to change Rika's instructions.
- Audit logging: Record executed actions, approval decisions, and errors without indiscriminately storing private content.
- Privacy controls: Allow memory deletion, microphone muting, integration revocation, and backup management.

Rika should fail safely. If a permission check, tool validation, or confirmation step fails, the action must not execute.

Recording requires visible capture state and appropriate permission for the lecture or meeting context. Audio retention and deletion must cover derived transcripts and indexes. A hosted multi-student deployment would require explicit account isolation and access controls.
