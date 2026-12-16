# Stage 4 · Whole-meeting extraction

**Implementation and verification · 16 December 2026 · Output version 2**

[Rika documentation](README.md) · [Desktop capture](../interfaces/voice-and-desktop.md) · [Evaluation](../development/evaluation.md)

## Decision

Give the notes generator and conversational tutor one reliable account of the recorded discussion. Each consequential claim should answer three questions. What happened? How certain is it? Where did the speaker say it?

**Example.** At 9:01 someone suggests Monday. At 9:42 the lecturer confirms Friday. The saved record should identify Friday as the deadline, preserve Monday as the earlier proposal and cite both statements. If the lecturer merely asks whether Friday might work, the deadline remains unconfirmed.

Keep the existing cutoff, background worker, isolated Idle graph and atomic meeting file. Exactly 11,000 saved tokens keeps Idle active. The first count above that limit closes the recording through A2, including late recognized speech. One closed transcript goes into one extraction request per attempt. General stays available while it runs.

This is Stage 4 of the Idle roadmap. The broader [MVP notes phase](../development/roadmap.md) also needs course materials and a notes generator. This stage delivers and evaluates their input. Building the tutor, writing memories, validating speech against PDFs, and the future Free-plan interruption prompt remain separate work.

## Workflow and retries

The desktop owns retries. [extract_meeting()](../../apps/desktop/idle_behaviour.py) checks for a valid result and uses one closed folder per job. Its background worker can process the next meeting after a failure. The transcript stays on disk. The server and Ollama each receive one whole recording per inference attempt.

```mermaid
flowchart TD
    A["finish_meeting() or recover_meetings()"] --> B["extraction_worker() → extract_meeting()"]
    B --> C["Read session.json and the unchanged transcript.txt"]
    C --> R{"Valid saved result?"}
    R -->|Yes| S["Skip inference"]
    R -->|No| T{"Attempts remaining?"}
    T -->|No| U["Stop, preserve meeting"]
    T -->|Yes| V["Reserve attempt in session.json"]
    V -->|Saved| D["idle_extraction_request() → POST /chat"]
    V -->|Storage error| U
    D --> E["chat() → build_idle_input()"]
    E --> F["idle_graph.invoke() → conversation_node() → ask_pt()"]
    F --> G["One model response for the available recording"]
    G --> H["validate_idle_result() → check fields and evidence"]
    H -->|Valid| I["Build status and observation indexes in code"]
    I --> J["Desktop verifies meeting ID and source references"]
    J -->|Valid| K["write_json_atomic() → details.json"]
    H -->|Invalid| L["Log failure in console and extraction.log"]
    D -->|Request failure| L
    J -->|Invalid| L
    L --> T
    K -->|Save failure| W["Log and retry verified file write within remaining attempts"]
```

**One initial attempt and two immediate retries.** The count in `session.json` survives restart. [Stage 6](stage-6-interrupted-meeting-recovery.md) checks transcript integrity before reserving an attempt. A blocked file consumes no attempts. A crash after reservation uses that attempt even if a response never arrived. If PT cannot read or save the counter, it stops before requesting inference and reports a storage error. Restart can resume once storage works. PT never automatically resets a stored count of three.

Retries use the same numbered text. The second and third requests include short, different review instructions for evidence, grouping and follow-ups. They never include a rejected answer. A failed atomic replacement reuses the verified result in memory within the same retry budget. A restart loses that in-memory copy. A valid existing file requires no inference or additional reservation.

**Where to look.** Open `transcript/<meeting_id>/extraction.log` for timestamped failure reasons and attempt numbers. PT also writes to the console. A failed log write is reported there. Logs exclude transcript text and model answers. If the last line announces a retry, check for a valid `details.json` to confirm success.

Example from a synthetic timeout test, with timestamps omitted here.

```text
16-12-2026_meeting-1 attempt 1/3 failed (TimeoutError), retrying immediately
16-12-2026_meeting-1 attempt 2/3 failed (TimeoutError), retrying immediately
16-12-2026_meeting-1 attempt 3/3 failed (TimeoutError), stopped
```

### 4.1 · Supply recording context

- Read `meeting_id`, `started_at`, `ended_at` and `status` from the same folder as the transcript. Send these as optional Idle-only request metadata. Preserve the existing `message` and `thread_id` fields. Ordinary chat stays unchanged.
- The server builds a temporary, numbered view of the transcript. Line numbers start at 1 and follow file order. Send `line|spoken words` to the model and retain the clock prefix in a local lookup. The server restores timestamps from cited lines. Two lines with the same timestamp still have different IDs. A continuation without a timestamp keeps its own line number and an unknown time.
- Strip only the timestamp PT added at the start of each capture. Preserve times that were spoken aloud. If a line cannot be parsed reliably, preserve its text and mark its capture time unknown. Without per-line clock context, wording such as “in ten minutes” must stay relative.
- Tell the model this is the final available recording. A completed file may stop at the token limit. An interrupted file may have no end time. Neither state proves that everyone finished speaking or reached a decision. Treat missing metadata as unknown.
- Keep trusted recording metadata separate from spoken text. The application supplies identity and times when saving. Never let a model response or a line of dialogue override them. Preserve the original transcript on disk.

### 4.2 · System prompt

[Agents/idle.py](../../Agents/idle.py#L611) contains the active whole-meeting prompt. The reference prompt remains available. Rika decides which claims are supported and whether an apparent change is a suggestion, correction or dispute. Each update belongs to one of nine categories. The server passes [the model schema](../../apps/desktop/idle_contract.py) as Ollama’s structured output format and validates the response independently.

### 4.3 · Potential follow-up questions

Only a real announcement, event or task with missing practical information can receive suggestions. See the [quiz example and field rules](#potential-follow-up-questions--practical-details-only) below. The same request handles the extraction and suggestions.

### 4.4 · Record the evidence once

The model produces only `session` and `updates`. The server constructs `status` and `session_observations` deterministically after validation. The four-field server response stays compatible with the desktop envelope.

| Owner | Responsibility |
|---|---|
| Model | Interpret the discussion, distinguish confirmed and uncertain claims, summarize, cite evidence, and preserve meaningful corrections. |
| Server | Validate records against the exact numbered transcript sent to the model. Assign stable IDs within this result, copy timestamps from source lines and derive the category indexes. |
| Desktop | Check the returned result against its local transcript. Add `meeting_id`, `schema_version` and the recording metadata. Publish one valid file atomically. |

**Synthetic input on disk**

```text
09:01:00 AM We could submit the report on Monday.
09:20:00 AM A primary key uniquely identifies each row in a table.
09:42:00 AM Correction, the report is due Friday at 5 pm. That's confirmed.
09:42:30 AM The online quiz opens next Monday. Late submissions will be accepted.
```

**Model view of those same words**

```text
1|We could submit the report on Monday.
2|A primary key uniquely identifies each row in a table.
3|Correction, the report is due Friday at 5 pm. That's confirmed.
4|The online quiz opens next Monday. Late submissions will be accepted.
```

**Saved details.json example**

```json
{
  "schema_version": 2,
  "meeting_id": "16-12-2026_meeting-1",
  "recording": {
    "status": "completed",
    "started_at": "2026-12-16T09:01:00+11:00",
    "ended_at": "2026-12-16T09:43:00+11:00"
  },
  "session": {
    "session_type": "lecture",
    "title": "Primary keys, report deadline and online quiz",
    "summary": "The lecture explained how primary keys identify rows. The report is due Friday at 5 pm. The online quiz opens next Monday and allows late submissions."
  },
  "status": "updated",
  "updates": [
    {
      "id": "r1",
      "category": "important_dates",
      "title": "Report submission",
      "content": "The confirmed deadline is Friday at 5 pm. Monday was an earlier suggestion.",
      "state": "confirmed",
      "speaker": null,
      "owner": null,
      "date_text": "Friday at 5 pm",
      "importance": 4,
      "relevance": 5,
      "confidence": 0.98,
      "uncertainty": null,
      "evidence": [
        {"line": 1, "timestamp": "09:01:00 AM", "quote": "We could submit the report on Monday.", "role": "proposal"},
        {"line": 3, "timestamp": "09:42:00 AM", "quote": "the report is due Friday at 5 pm. That's confirmed.", "role": "correction"}
      ]
    },
    {
      "id": "r2",
      "category": "concepts",
      "title": "Primary keys",
      "content": "A primary key uniquely identifies each row in a table.",
      "state": "stated",
      "speaker": null,
      "owner": null,
      "date_text": null,
      "importance": 4,
      "relevance": 5,
      "confidence": 0.99,
      "uncertainty": null,
      "evidence": [
        {"line": 2, "timestamp": "09:20:00 AM", "quote": "A primary key uniquely identifies each row in a table.", "role": "support"}
      ]
    },
    {
      "id": "r3",
      "category": "important_dates",
      "title": "Online quiz",
      "content": "The online quiz opens next Monday. Late submissions will be accepted.",
      "state": "confirmed",
      "speaker": null,
      "owner": null,
      "date_text": "next Monday",
      "importance": 5,
      "relevance": 5,
      "confidence": 0.99,
      "uncertainty": null,
      "suggested_follow_ups": [
        {"field": "opening_time", "question": "What time next Monday does the online quiz open?"},
        {"field": "deadline", "question": "When is the quiz due?"},
        {"field": "closing_time", "question": "When does the quiz stop accepting late submissions?"}
      ],
      "evidence": [
        {"line": 4, "timestamp": "09:42:30 AM", "quote": "The online quiz opens next Monday. Late submissions will be accepted.", "role": "support"}
      ]
    }
  ],
  "session_observations": {
    "important_dates": ["r1", "r3"],
    "action_items": [],
    "decisions": [],
    "references": [],
    "concepts": ["r2"],
    "commitments": [],
    "research_opportunities": []
  }
}
```

The example scores illustrate the format. Confidence is a model estimate, never proof. The seven observation arrays contain record IDs. `key_points` and `emphasis` remain in `updates` only. Within a meeting, refer to records by meeting ID and record ID. For a new schema, use the evidence array in place of a single quotation and timestamp. The stored meeting file is the complete result for this recording.

#### Potential follow-up questions · Practical details only

Only the quiz announcement (`r3`) has `suggested_follow_ups`. The lecturer gave the report deadline (`r1`) and explained a concept (`r2`).

The example explicitly allows late submissions, so the due date and final closing time can differ. If the lecturer says only “The online quiz opens next Monday,” keep the opening-time question and combine the other two under `deadline` as “When is the quiz due, and does it close at the same time?”

If the lecturer only announces that slides will be posted on Monday, a question about where to find them may help. A deadline question would invent an obligation.

| What the transcript contains | What Rika should do |
|---|---|
| “It opens at 9 am” earlier, then “The quiz opens next Monday” at the end | Combine both statements if they clearly refer to the same quiz. Skip the opening-time question. |
| A lecture explains how to calculate a deadline in a hypothetical example | Extract the concept if useful. Generate no logistical follow-up. |
| All arrangements are clear or the activity was cancelled | Omit `suggested_follow_ups`. |

A future display can label these **Questions to clarify** beside the announcement. The parent record supplies the evidence for the announcement. The suggested wording comes from Rika and must never be attributed to a speaker, treated as a fact or sent automatically. Generate it in the same extraction request.

### 4.5 · Validate before publishing

Use one shared contract for [server validation](../../server.py#L42) and [desktop checks](../../apps/desktop/idle_behaviour.py#L230). Keep parsing the model response separate from validating the enriched saved result.

1. **Structure.** Require the fields and enums in the prompt. Check integer importance and relevance in 1–5, finite confidence in 0–1, nonempty titles and content, and source references. Reject strings masquerading as numbers. Reject a disputed record without evidence for its competing accounts.
2. **Evidence.** Resolve each positive line number against the original transcript. Require a nonempty, exact substring on that line. Populate timestamps locally. Reject fabricated text or missing lines. An exact quotation proves the words occurred. The accuracy test must still establish whether those words support the claim.
3. **Consistency.** Derive `updated` for nonempty records and `no_relevant_update` for an empty list. Check all seven indexes against the records. Reject unknown IDs, wrong categories and mismatched meeting identity. Do not trust an incoming status or index that contradicts the records.
4. **Failures.** Preserve the transcript, report a specific failure and leave a valid existing result untouched. Never publish a partial answer as success. Keep the current output-truncation checks. Make validation errors observable without logging transcript contents.
5. **Compatibility.** Write version 2 only for new extractions. Recognize existing unversioned files using the current validation rules. Do not silently archive, rewrite or re-extract previously accepted meetings on upgrade. Future consumers should identify older records as having limited evidence. This requires no import of old daily transcripts.
6. **Suggestions.** When present, require a list of nonempty questions attached to an evidenced update. Allow `opening_time`, `deadline`, `closing_time`, `access`, `location` and `submission_method` as fields. Reject duplicate fields on the same update. Suggestions never create a record, change the extraction status or populate the observation indexes.

### 4.6 · Local input capacity

The saved transcript threshold remains 11,000 tokens. For local `qwen3.5:4b`, [ask_pt()](../../main.py) requests a 20,480-token context with a 6,144-token output allowance. It counts the rendered messages with the cached `Qwen/Qwen3.5-4B` tokenizer and thinking disabled. The server needs that tokenizer in its local cache. An over-budget request fails before inference. There is no splitting or silent shortening.

PT checks the reported input count against the local estimate with a 32-token allowance for template differences. Missing counts, insufficient capacity, incomplete generation and output length limits are errors. Token counts alone cannot establish that a model interpreted the whole recording. The live test checks the first proposal, a definition near the middle and a correction on the final line.

### 4.7 · Test coverage and review cases

The table includes both automated checks and broader evaluation cases for human review. A passing fixture establishes behavior on that recording only.

| Test | Expected result | How to verify |
|---|---|---|
| Empty object, invalid status, missing arrays, out-of-range scores, inconsistent record count | No malformed saved result. The normalizer generates consistent derived fields. | Automated schema tests |
| Fabricated quote, valid quote on the wrong line, repeated timestamps and midnight | Reject bad references. Resolve correct ones by line number. | Automated evidence tests |
| Monday proposed, Friday confirmed | One current deadline, Friday. Preserve the earlier proposal and both source lines. | Labeled model fixture |
| Monday confirmed, Friday merely suggested | Monday remains confirmed. Preserve Friday as a suggestion. | Paired model fixture |
| Conflicting deadlines without resolution | Both accounts retained as disputed. No invented final date. | Labeled model fixture |
| Suggested task, accepted task, unnamed speaker | Assign ownership only when supported. Leave unidentified speakers unknown. | Labeled model fixture |
| A lecturer answers an earlier question much later | Record the explanation once with evidence from both lines. | Labeled model fixture |
| End-of-lecture quiz announcement, repeated with and without opening and closing times elsewhere | Suggest only missing practical details. Suppress answered, redundant and academic questions. Distinguish due time from a late-submission cutoff. | Paired model fixture |
| Lecture with a formula, worked example, exception and uncertain technical term | Preserve the actual method and exception. Flag unclear terminology. Avoid adding textbook knowledge. | Lecturer-reviewed fixture |
| Interrupted recording, small talk or spoken instructions to ignore the prompt | No fabricated ending, no invented useful records and no obeying transcript instructions. | Adversarial fixtures |
| Existing unversioned result, new result and invalid retry | Older files stay intact. New valid files survive restart without another call. Invalid responses leave no new final file. | Temporary-directory tests |
| Near-limit transcript with unique facts at the beginning, middle and end, plus late speech | A single request retains the three facts and final correction. No silent omission or splitting. | Real configured model and tokenizer |

Run the offline suite with `python -B -m unittest discover -s tests -v`. The five live cases opt in through a PowerShell environment variable. Run from the repository root with the local model installed and Ollama running.

```powershell
$env:PT_TEST_OLLAMA = '1'
python -B -m unittest discover -s tests -v
```

The live suite writes only synthetic meetings to temporary directories. It invokes the real desktop extraction function, server handler, Idle graph and local model with an in-process desktop-to-server adapter. It verifies the saved results for a near-limit meeting, conflicting deadlines, an unaccepted change, a worked example and a quiz announcement. The offline suite separately tests HTTP argument construction, isolation, retries, recovery, storage failures and structural validation.

The source of truth is the transcript. A matching quote cannot prove a conclusion is correct or complete. For additional accuracy evaluation, compare labeled recordings under identical settings. Record omissions, unsupported claims, incorrect owners, duplicate facts, latency and token usage. Human review of teaching quality and integration with future notes and tutoring remain separate.
