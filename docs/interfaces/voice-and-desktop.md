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
| `idle_behaviour.py` • `start_reader()`, `scan_transcript()` | Loads the tokenizer in the reader thread. Scans the active meeting and today's legacy daily file. A queue hands closed folders to the reader for a final pass, including any short tail. Startup rechecks closed and interrupted folders using each transcript's checkpoint. Unchanged checkpoints skip the disk rewrite. |

The existing extractor still uses its 5,500-token threshold and pending JSON files.
It uses the meeting ID as the output prefix for new recordings, producing
`transcript/<meeting_id>_details.txt`. A completed session means capture ended.
Extraction can still be pending, especially on Quit. The model-specific overflow
budget and final whole-meeting synthesis belong to the extraction stage.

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
