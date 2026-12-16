# Stage 6 · Recover complete records from damaged Idle transcripts

**MVP implementation and verification** · Baseline `d239f2e` · [GitHub #11](https://github.com/BoomKhqii/PT/issues/11)

## Scope

Recover every complete record before an interrupted final write, preserve the original bytes, and allow a subsequently repaired record to appear once in the meeting result. Keep one meeting folder, one consolidated request per inference attempt and one current `details.json`. Continue using the console and `extraction.log`.

Startup discovery, marking interrupted meetings, isolating failures by folder, immediate retries and atomic output already exist. [Desktop notifications #24](https://github.com/BoomKhqii/PT/issues/24) are deferred until before live deployment. The future Free-plan prompt to resume an abruptly ended recording is separate. No capture changes, legacy import, batching, database, model prompt changes or new UI are planned here.

## What changed

[recover_meetings()](../../apps/desktop/idle_behaviour.py#L73) marks an unfinished recording as interrupted. [extraction_worker()](../../apps/desktop/main.py#L743) calls [extract_meeting()](../../apps/desktop/idle_behaviour.py#L304). The desktop now runs [_prepare_meeting()](../../apps/desktop/idle_behaviour.py#L248) before entering the attempt loop. It inspects the original bytes first so a torn UTF-8 ending cannot prevent recovery of earlier records and text-mode newline conversion cannot disguise a trailing CR.

The table compares temporary meeting folders with a stubbed extraction endpoint. Counts include the initial attempt and any save-only retries. A request is a call from the desktop to the extraction endpoint.

| Scenario | Previous attempts | Current attempts | Current requests and outcome |
|---|---:|---:|---|
| Complete CRLF records | 1 | 1 | One request, complete result |
| Good record followed by an unfinished line or torn UTF-8 character | 3 | 1 | One request, complete records only |
| Good record followed by a fragment ending in bare CR | 1 | 1 | One request, fragment excluded |
| Missing file, empty file or invalid UTF-8 inside a terminated record | 3 | 0 | No request, logged for reinspection |
| Three timeouts | 3 | 3 | Three requests, no new output |
| First output write denied, second succeeds | 2 | 2 | One request, published from the cached answer |
| Two timeouts followed by success | 3 | 3 | Three requests, published |

## Method flow

```mermaid
flowchart TD
    A["recover_meetings() or finish_meeting()"] --> B["extraction_worker()"]
    B --> C["extract_meeting() checks remaining budget → _prepare_meeting()"]
    C --> D["inspect_transcript() reads a byte snapshot"]
    D --> E{"Usable complete records?"}
    E -->|No| F["Log the blocked meeting and continue with the next folder"]
    E -->|Yes| G["Use all complete records and identify any omitted tail"]
    G --> H{"valid_idle_result() and covers_same_records()?"}
    H -->|Yes| I["Refresh tail metadata if needed, skip inference"]
    H -->|No| J{"Attempt available?"}
    J -->|No| K["Stop and preserve files"]
    J -->|Yes| L["Reserve attempt in session.json"]
    L --> M["idle_extraction_request() → verify_result()"]
    M -->|Rejected| Q{"Source unchanged before retry?"}
    Q -->|Yes| J
    Q -->|No| O
    M -->|Verified| N{"Source unchanged?"}
    N -->|No| O["Keep previous output and recheck at next recovery"]
    N -->|Yes| P["write_json_atomic() → details.json"]
```

## Implementation

### 6.1 · Inspect transcript bytes before decoding

[inspect_transcript(raw)](../../apps/desktop/idle_behaviour.py#L191) locates the last LF byte and splits immediately after it. It accepts LF and CRLF. A bare CR at EOF belongs to the unfinished tail. A complete line needs no sentence punctuation.

- Decode only the complete prefix with strict UTF-8. Normalize CRLF to LF for the existing line-number and evidence lookup. Preserve original order, whitespace and line positions.
- Return the usable text, complete byte count and omitted byte count. Keep the entire original file intact. Never guess missing words, append a newline or replace damaged characters.
- If the complete prefix contains invalid UTF-8, or no usable complete record exists, block that meeting and log the reason. Do not silently discard interior records. Continue with other folders.

### 6.2 · Extract the usable recording and recognize repairs

`_prepare_meeting()` uses the same inspected text for `source_lines()`, the model request and desktop verification. The original recording status and times stay intact. An interrupted recording with a clean ending can still have complete source coverage.

For partial recovery, the desktop adds `recovery` to the saved version 2 result. The fields `complete_bytes` and `omitted_bytes` count the original bytes. `prefix_sha256` hashes the complete bytes before CRLF normalization. The log records the meeting ID and omitted byte count without speech. `valid_idle_result()` checks the metadata shape and validates the four server fields with `verify_result()`. A separate coverage check compares the byte count and digest.

- If the complete prefix is unchanged, reuse its verified extraction. A change confined to the unfinished tail needs no new model call. Record any updated omitted-byte count locally.
- When the tail becomes a complete record, the covered prefix changes. With an attempt available, extract the entire repaired meeting once. Preserve the previous partial result until a verified replacement succeeds. Remove the partial marker when the whole file is covered.
- PT compares the source bytes before a retry and immediately before atomic replacement. A detected change stops that pass and keeps the prior result. A reservation already made still counts. These checks assume one PT desktop owns the directory. They do not lock out an external editor.
- Limit this work to repaired or partially recovered meetings. General detection of edits to previously complete results remains [#21](https://github.com/BoomKhqii/PT/issues/21). Keep the existing handling of older files.

### 6.3 · Approach B retry policy

**Preparation comes first.** A usable prefix proceeds immediately. A blocked source produces one error per recovery pass, sends no request and leaves the stored count unchanged. PT reinspects the file on the next startup if attempts remain.

Keep the [Stage 4 retry policy](stage-4-whole-meeting-extraction.md#workflow-and-retries) for inference and publication. Reserve before sending. An interrupted request consumes its reservation. Keep one initial attempt plus two immediate retries across restarts. A failed result write reuses the verified answer in memory within the same limit. A failed counter write stops before inference.

**Existing exhausted meetings** — Never reset a stored count of three automatically. Older counters cannot distinguish preparation failures from actual requests. A valid third-attempt result is a success. Reprocessing a repaired source after exhaustion would require a separate explicit policy decision.

### 6.4 · Verify recovery

[test_idle_capture.py](../../tests/test_idle_capture.py) uses temporary directories and stubbed extraction. The restart-isolation test checks that a blocked meeting can be inspected again without sending invalid input or preventing a healthy meeting from running.

- [x] Healthy LF and CRLF recordings, non-ASCII text and a complete line without punctuation keep their original line numbers and timestamps.
- [x] A missing newline, partial multibyte character or final bare CR excludes only the incomplete tail. The request contains every earlier record once. The source is byte-for-byte unchanged.
- [x] Missing, empty, entirely partial and internally corrupted sources do not trigger inference or consume an attempt.
- [x] Repeated restarts with the same partial source reuse the saved result. Repairing the tail causes one verified replacement when budget remains. A subsequent restart makes no further request.
- [x] Source changes during inference and failed replacement preserve the previous verified result. A repaired record appears exactly once after successful replacement.
- [x] Healthy folders continue after damaged ones. The three-attempt limit, third-attempt success, interrupted requests and save-only retries retain their existing behavior.

Run `python -B -m unittest discover -s tests -v`. Review the actual request text, persisted counters, log entries and saved results. Keep live microphone, performance and deployment checks in Stage 7.
