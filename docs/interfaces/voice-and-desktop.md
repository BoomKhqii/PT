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

## Desktop Idle capture (Proposal C)

The desktop keeps the active meeting folder in memory. The first saved message creates
`transcript/DD-MM-YYYY_meeting-N/` under the project root. Each folder contains
`transcript.txt` and `session.json`. The session records `meeting_id`, `started_at`,
`ended_at` and `status`. Times include the local UTC offset. Each new meeting takes the
next number for its start date, even after a restart. A meeting spanning midnight keeps
its original folder.

### Changes beyond the dispatch example

| Code to review | Behavior |
|---|---|
| `main.py` • `send_message()`, `check_replies()` | Manual and timed speech submissions both set `from_speech=True`. Empty Send does nothing. A speech submission returns immediately so it cannot also send an empty typed message. A failed save keeps the draft and stops the expired timer. Typed input clears only after dispatch succeeds. |
| `main.py` • `request_reply()` | The conversational request thread starts only for other agents. Removed the old daily Idle writer, unused `was_idle` branch and unused imports. Successful thread startup returns Python's `True` to the caller. |
| `main.py` • `drain_transcripts()`, `toggle_microphone()` | Polling, muting and finishing collect queued recognition events through the same echo and microphone-generation filters. Mute preserves the Idle draft. Unmute starts a fresh pause timer. Listener errors keep the Idle draft available. |
| `orb.py` • `choose_agent()` and `main.py` • `finish_idle_meeting()` | Mouse and keyboard selection, Quit and window close save remaining recognized speech before leaving Idle. A failed save blocks the transition. If only the metadata update failed, retrying closes the meeting without appending the saved draft again. Hiding the chat leaves the meeting open. |
| `idle_behaviour.py` • `MeetingCapture` | Owns `append_idle_capture()`, folder numbering, timestamped UTF-8 writes and atomic session metadata replacement. Leaving Idle changes `recording` to `completed`. At startup, a leftover `recording` becomes `interrupted` with an unknown end time. This assumes one running desktop per transcript directory. |

### Stage 3 · Automatic Idle cutoff

The test limit is `MEETING_TOKEN_LIMIT = 11_000` in `apps/desktop/idle_behaviour.py`.
Exactly 11,000 tokens keeps Idle listening. The first saved transcript above that
limit triggers a switch to General. The limit is a stopping point. A long final
utterance can take the request above it. The backend still needs enough context
for the full transcript, prompt and response.

1. After a successful append, `append_idle_capture()` queues the folder and the
   UTF-8 byte position of the completed write. `start_reader()` loads the Qwen
   tokenizer on demand. `count_meeting_tokens()` counts the saved text through
   that position, including timestamps. Speech waiting on the 2.5 s timer counts
   only when saved. If counting fails, the UI reports that manual switching is
   available and the counter tries again on the next save.
2. The reader signals once per meeting. On the next 50 ms poll, `check_replies()`
   calls `handle_idle_limit()`. Stale folders and pending manual switches or Quit
   take precedence over the signal. A valid signal calls `request_agent_change("general")`.
3. A2 collects late recognition, saves the draft and closes the meeting. A failed
   save keeps Idle selected. Retry by selecting General again. Only a successful
   close queues the folder for extraction. General can resume while the model runs.

### Supporting changes beyond the cutoff

- `extraction_worker()` consumes closed folders directly. `extract_meeting()`
  submits the complete transcript once per attempt, without splitting. Manual
  switches and Quit use the same close path. Quit can interrupt a pending request.
- Each request uses `idle:<meeting_id>`. The server runs passive extraction on
  `idle_graph` without adding those messages to General's checkpoint. Ollama can
  still delay replies when both agents use the same local model.
- [Stage 4](../rika/stage-4-whole-meeting-extraction.md) sends recording metadata
  and numbered lines. The server checks evidence and derives observation indexes.
  The desktop verifies the result again and atomically publishes one version 2
  `<meeting_id>/details.json`. The local meeting ID and recording times win.
- [Stage 6](../rika/stage-6-interrupted-meeting-recovery.md) inspects the original
  bytes before reserving an attempt. A damaged ending is left on disk. PT extracts
  the complete records in one request and stores their byte coverage in the result.
  A blocked transcript consumes no attempts and can be inspected on the next launch.
- The desktop reserves each attempt in `session.json` before inference. Two
  immediate retries are available after the initial failure. The limit survives
  Quit and restart. Check the console or the meeting's `extraction.log` for
  failures. If the counter cannot be saved, the worker stops before requesting
  inference. Valid files are skipped. Damaged results are kept as
  `details.invalid-<id>.json` before retry. The source transcript stays intact.
- Old daily transcripts, checkpoints and pending batch files are left untouched.
  Recovery skips folders with an existing `<meeting_id>_details.txt` sidecar to
  avoid replaying older output. There is no migration of partial legacy results.

### Switching agents with pending speech (A2)

`choose_agent()` calls `request_agent_change()`. The displayed agent stays selected
while Rika stops Whisper. The existing 50 ms poll in `check_replies()` waits for
the reader thread to finish without blocking the UI. Then `outgoing_speech_finished()`
collects the last recognized lines and retires the old microphone generation.

| When leaving | What happens before the selection changes |
|---|---|
| General or another conversational agent | Rika sends pending speech to the current agent once, skipping the usual pause timer. She waits for its reply and any voice playback. With no speech, she skips the request. |
| Idle | Rika saves the remaining speech and closes the meeting locally. Quit during this step takes priority over the requested switch. Extraction can finish later. |
| Either, if the request or save fails | Rika shows the error and stays with the original agent. Retry the switch to submit the unsaved draft. If only meeting closure failed, Rika retries closure without saving the same speech twice. |

`finish_switch()` restores the microphone unless muted. Send, microphone controls
and further agent selections are disabled during the switch. Unsent typed text
stays in the composer. Selecting the current agent does nothing.

There is a recording gap during the switch, including the wait for a reply.
Audio that Whisper has yet to emit as text when it stops can be lost.

Run `python -B -m unittest discover -s tests -v` from the project root. The tests
use synthetic meeting files and simulate the desktop, Whisper, replies and playback.

## Expanded interfaces

Course navigation, lecture libraries, editing, study activities, and a full dashboard are post-MVP features. PySide6 / Qt and React + TypeScript remain candidates from the earlier architecture, subject to implementation decisions.

See [approved MVP phases](../development/roadmap.md) and [post-MVP stages](../development/post-mvp-note-quality-course-workspace-study-tools-and-platform-expansion.md).
