"""Shared Idle contract. The model supplies claims, PT supplies identity and timing."""

import json
import re
from datetime import datetime
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError, model_validator


class ExtractionError(ValueError):
    """Only use safe diagnostics here. These messages may reach the desktop log."""


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def nonblank(value):
    if not value.strip():
        raise ValueError("Blank text")
    return value


Text = Annotated[str, Field(min_length=1), AfterValidator(nonblank)]
Rating = Annotated[int, Field(ge=1, le=5)]
Category = Literal["key_points", "important_dates", "action_items", "decisions",
                   "references", "concepts", "emphasis", "commitments", "research_opportunities"]
INDEXES = tuple(c for c in get_args(Category) if c not in ("key_points", "emphasis"))


class Recording(StrictRecord):
    status: Literal["completed", "interrupted"]
    started_at: str
    ended_at: str | None

    @model_validator(mode="after")
    def check_times(self):
        start = datetime.fromisoformat(self.started_at)
        end = datetime.fromisoformat(self.ended_at) if self.ended_at is not None else None
        if start.tzinfo is None or (end and (not end.tzinfo or end < start)):
            raise ValueError("Invalid recording times")
        if self.status == "completed" and end is None:
            raise ValueError("Missing completion time")
        return self


class Session(StrictRecord):
    session_type: Literal["lecture", "meeting", "general_conversation"]
    title: Text | None
    summary: Text | None


class Evidence(StrictRecord):
    line: int = Field(ge=1)
    quote: Text
    role: Literal["support", "proposal", "correction", "question", "answer", "conflict"]


class FollowUp(StrictRecord):
    field: Literal["opening_time", "deadline", "closing_time", "access", "location", "submission_method"]
    question: Text


OPENING_CLOCK = re.compile(
    r"\bopens?\s+(?:(?:next\s+)?(?:\w+day|tomorrow)\s+)?"
    r"(?:at\s+)?(?:noon|midnight|\d{1,2}:\d{2}|\d{1,2}\s*[ap]\.?m)\b", re.I
)


class Update(StrictRecord):
    category: Category
    title: Text
    content: Text
    state: Literal["stated", "proposed", "confirmed", "disputed", "cancelled"]
    speaker: Text | None
    owner: Text | None
    date_text: Text | None
    importance: Rating
    relevance: Rating
    confidence: float = Field(ge=0, le=1)
    uncertainty: Text | None
    evidence: list[Evidence] = Field(min_length=1)
    suggested_follow_ups: list[FollowUp] = Field(default_factory=list, min_length=1, max_length=6)

    @model_validator(mode="after")
    def check_claim(self):
        roles = {e.role for e in self.evidence}
        sources = {(e.line, e.quote) for e in self.evidence}
        if len(sources) != len(self.evidence):
            raise ValueError("Repeated evidence")
        if "correction" in roles and not roles.intersection({"support", "proposal"}):
            raise ValueError("Correction lacks original evidence")
        if ("question" in roles) != ("answer" in roles):
            raise ValueError("Incomplete question and answer")
        if self.state == "disputed" or "conflict" in roles:
            if self.state != "disputed" or sum(e.role == "conflict" for e in self.evidence) < 2:
                raise ValueError("Incomplete conflict")
        fields = [q.field for q in self.suggested_follow_ups]
        current = "correction" if "correction" in roles else "support"
        if "opening_time" in fields and self.state != "disputed" and any(
            e.role == current and OPENING_CLOCK.search(e.quote) for e in self.evidence
        ):
            raise ValueError("Opening time already supplied")
        questions = {" ".join(q.question.casefold().split()) for q in self.suggested_follow_ups}
        if fields and (self.state == "cancelled" or self.category in ("concepts", "research_opportunities")
                       or len(fields) != len(set(fields)) or len(fields) != len(questions)):
            raise ValueError("Invalid practical follow-ups")
        return self


class ModelResult(StrictRecord):
    session: Session
    updates: list[Update]


CLOCK = re.compile(r"((?:0[1-9]|1[0-2]):[0-5]\d:[0-5]\d [AP]M) (.*)")


def source_lines(transcript):
    lines = []
    for line in transcript.replace("\r\n", "\n").removesuffix("\n").split("\n"):
        match = CLOCK.fullmatch(line)
        lines.append(match.groups() if match else (None, line))
    return lines


def build_idle_input(lines, meeting_id, recording, attempt=1):
    metadata = {"meeting_id": meeting_id, "recording": recording}
    numbered = "\n".join(f"{i}|{words}" for i, (_, words) in enumerate(lines, 1))
    # Give deterministic generation a fresh instruction on retries. Never replay an invalid answer.
    reminder = ""
    if attempt == 2:
        reminder = (
            "Verify citations carefully. Group every announcement into ONE record including "
            "any questions in its suggested_follow_ups. Use ONLY conflict roles for disputed "
            "accounts. For a confirmed schedule combine the day and time before looking for "
            "missing details. When opening is known and late work allowed, only ask about "
            "missing deadlines and late cutoffs.\n"
        )
    elif attempt == 3:
        reminder = (
            "Final review. Use short exact quotes and only essential records. For disputed "
            "claims, label each competing quote conflict. Preserve examples and calculations "
            "in the content of their concept. For educational explanations, omit the "
            "suggested_follow_ups key entirely. End a concept record after its evidence array. "
            "Only real logistical announcements can have suggested_follow_ups.\n"
        )
    return f"Recording metadata: {json.dumps(metadata)}\n{reminder}Final available transcript:\n{numbered}"


def _unique_keys(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ExtractionError("Duplicate JSON key")
    return obj


def parse_result(content):
    try:
        return json.loads(content, object_pairs_hook=_unique_keys)
    except json.JSONDecodeError as error:
        raise ExtractionError(f"Invalid JSON at line {error.lineno}, column {error.colno}") from None


def normalize_result(raw, lines):
    try:
        result = ModelResult.model_validate(raw)
    except ValidationError as error:
        # Unknown keys and input values can contain transcript text.
        issue = error.errors(include_input=False)[0]
        fields = set().union(*(cls.model_fields for cls in (ModelResult, Session, Update, Evidence, FollowUp)))
        path = ".".join(str(k) if isinstance(k, int) or k in fields else "?" for k in issue["loc"])
        reason = issue["type"]
        if reason == "value_error":
            # Only our validators supply a ValueError, with fixed diagnostic text.
            reason = str(issue["ctx"]["error"])
        raise ExtractionError(f"Invalid {path or 'result'} ({reason})") from None

    output = result.model_dump(exclude_unset=True)
    if not result.updates and result.session.summary is not None:
        raise ExtractionError("Summary without supporting records")
    indexes = {category: [] for category in INDEXES}
    seen = set()
    for number, record in enumerate(output["updates"], 1):
        fingerprint = json.dumps(record, sort_keys=True)
        if fingerprint in seen:
            raise ExtractionError("Duplicate extraction record")
        seen.add(fingerprint)
        record["id"] = f"r{number}"
        if record["category"] in indexes:
            indexes[record["category"]].append(record["id"])
        for evidence in record["evidence"]:
            line = evidence["line"]
            if line > len(lines) or evidence["quote"] not in lines[line - 1][1]:
                raise ExtractionError(f"Evidence mismatch at source line {line}")
            evidence["timestamp"] = lines[line - 1][0]
    output["status"] = "updated" if output["updates"] else "no_relevant_update"
    output["session_observations"] = indexes
    return output


def verify_result(result, lines):
    """Reconstruct the four server fields independently using the desktop transcript."""
    try:
        updates = []
        for item in result["updates"]:
            record = dict(item)
            del record["id"]
            record["evidence"] = [dict(e) for e in record["evidence"]]
            for evidence in record["evidence"]:
                del evidence["timestamp"]
            updates.append(record)
        expected = normalize_result({"session": result["session"], "updates": updates}, lines)
    except (TypeError, KeyError, ValueError) as error:
        if isinstance(error, ExtractionError):
            raise
        raise ExtractionError("Malformed server result") from None
    if expected != result:
        raise ExtractionError("Inconsistent result fields, indexes, IDs or timestamps")
