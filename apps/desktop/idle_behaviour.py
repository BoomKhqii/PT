import json
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from queue import SimpleQueue
from uuid import uuid4

if __package__:
    from .idle_contract import ExtractionError, Recording, parse_result, source_lines, verify_result
else:
    from idle_contract import ExtractionError, Recording, parse_result, source_lines, verify_result

MAX_ATTEMPTS = 3
TRANSCRIPT_DIR = Path(__file__).resolve().parents[2] / "transcript"
MEETING_TOKEN_LIMIT = 11_000
logger = logging.getLogger(__name__)


def attempts_used(session):
    count = session.get("extraction_attempts", 0)
    if type(count) is not int or count < 0:
        raise ExtractionError("Invalid extraction attempt counter")
    return count


class SourceChanged(ExtractionError):
    """An in-flight result no longer has a verifiable transcript."""


def _check_source(folder, snapshot):
    try:
        raw = (folder / "transcript.txt").read_bytes()
    except OSError as error:
        raise SourceChanged(f"Cannot recheck transcript ({type(error).__name__})") from None
    if raw != snapshot.raw:
        raise SourceChanged("Transcript changed during extraction")


def write_json_atomic(path, data, *, snapshot=None):
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    try:
        temporary_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        if snapshot is not None:
            # Check after staging the JSON, immediately before publishing it.
            _check_source(path.parent, snapshot)
        temporary_path.replace(path)
    except (OSError, SourceChanged):
        # A stale staged result should not survive an aborted retry.
        with suppress(OSError):
            temporary_path.unlink(missing_ok=True)
        raise


class MeetingCapture:
    """Tk writes transcripts. The counter and extractor consume separate queues."""

    def __init__(self):
        self.active_meeting = None
        self.saved = SimpleQueue()
        self.limit_events = SimpleQueue()
        self.finished = SimpleQueue()

    @staticmethod
    def _read_session(path):
        session = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(session, dict) or session.get("meeting_id") != path.parent.name:
            raise ValueError(f"Unexpected meeting ID in {path}")
        return session

    def recover_meetings(self):
        """Run before listening starts, while no new meetings are being created."""
        for path in TRANSCRIPT_DIR.glob("*_meeting-*/session.json"):
            try:
                session = self._read_session(path)
                if session["status"] == "recording":
                    # The exact end time is unknown after an interrupted recording.
                    session["status"] = "interrupted"
                    write_json_atomic(path, session)
                # Leave pre-cutoff output alone instead of replaying older meetings.
                old_details = TRANSCRIPT_DIR / f"{path.parent.name}_details.txt"
                if (session["status"] in ("completed", "interrupted") and not old_details.exists()
                        and attempts_used(session) < MAX_ATTEMPTS):
                    self.finished.put(path.parent)
            except (OSError, ValueError, KeyError) as error:
                _log_storage_error(path.parent, error)

    def _start_meeting(self, now):
        prefix = f"{now:%d-%m-%Y}_meeting-"
        numbers = (
            int(path.name[len(prefix):])
            for path in TRANSCRIPT_DIR.glob(f"{prefix}*")
            if path.name[len(prefix):].isdecimal()
        )
        folder = TRANSCRIPT_DIR / f"{prefix}{max(numbers, default=0) + 1}"
        folder.mkdir(parents=True)
        write_json_atomic(folder / "session.json", {
            "meeting_id": folder.name,
            "started_at": now.isoformat(timespec="seconds"),
            "ended_at": None,
            "status": "recording",
        })
        self.active_meeting = folder

    def append_idle_capture(self, message):
        """Append one timestamped message, keeping the meeting ID across midnight."""
        now = datetime.now().astimezone()
        if self.active_meeting is None:
            self._start_meeting(now)

        record = f"{now:%I:%M:%S %p} {message}\n"
        with (self.active_meeting / "transcript.txt").open("ab") as file:
            file.write(record.encode("utf-8"))
            end = file.tell()
        self.saved.put((self.active_meeting, end))

    def finish_meeting(self):
        folder = self.active_meeting
        if folder is None:
            return
        path = folder / "session.json"
        session = self._read_session(path)
        session["ended_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        session["status"] = "completed"
        write_json_atomic(path, session)
        self.active_meeting = None
        self.finished.put(folder)


def count_meeting_tokens(tokenizer, folder, end):
    """Count exactly the complete writes visible at the time of the notification."""
    with (folder / "transcript.txt").open("rb") as file:
        text = file.read(end).decode("utf-8").replace("\r\n", "\n")
    return len(tokenizer.encode(text, add_special_tokens=False))


def start_reader(capture, tokenizer=None):
    """Report a crossing once per meeting. Only Tk may end a recording."""
    signalled = None
    while (saved := capture.saved.get()) is not None:
        folder, end = saved
        if folder == signalled:
            continue
        try:
            if tokenizer is None:
                from transformers import AutoTokenizer
                tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-4B")
            count = count_meeting_tokens(tokenizer, folder, end)
        except Exception as error:
            capture.limit_events.put((folder, str(error)))
            continue
        if count > MEETING_TOKEN_LIMIT:
            signalled = folder
            capture.limit_events.put((folder, None))


@dataclass(frozen=True, repr=False)
class TranscriptSnapshot:
    raw: bytes
    text: str
    lines: list[tuple[str | None, str]]
    complete_bytes: int

    @property
    def omitted_bytes(self):
        return len(self.raw) - self.complete_bytes

    def prefix_digest(self):
        return sha256(self.raw[:self.complete_bytes]).hexdigest()

    def recovery_metadata(self):
        if not self.omitted_bytes:
            return None
        return {
            "complete_bytes": self.complete_bytes,
            "omitted_bytes": self.omitted_bytes,
            "prefix_sha256": self.prefix_digest(),
        }

    def covers_same_records(self, recovery):
        if recovery is None:
            # A previously complete recording has no fingerprint to prove coverage
            # if a damaged ending is now present.
            return not self.omitted_bytes
        return (recovery["complete_bytes"] == self.complete_bytes
                and recovery["prefix_sha256"] == self.prefix_digest())


def inspect_transcript(raw):
    """Only LF commits a record. A partial UTF-8 character may follow the last LF."""
    end = raw.rfind(b"\n") + 1
    try:
        text = raw[:end].decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise ExtractionError(f"Invalid UTF-8 in complete records at byte {error.start}") from None
    lines = source_lines(text)
    if not any(words.strip() for _, words in lines):
        raise ExtractionError("No usable complete transcript records")
    return TranscriptSnapshot(raw, text, lines, end)


def _existing_unversioned_result(result, folder):
    """Only files already saved by earlier desktops use the original type checks."""
    return (
        isinstance(result, dict)
        and "schema_version" not in result
        and "recovery" not in result
        and result.get("meeting_id") == folder.name
        and isinstance(result.get("session"), dict)
        and isinstance(result.get("status"), str)
        and isinstance(result.get("updates"), list)
        and all(isinstance(update, dict) for update in result["updates"])
        and isinstance(result.get("session_observations"), dict)
    )


def _valid_recovery(info):
    return (
        isinstance(info, dict)
        and set(info) == {"complete_bytes", "omitted_bytes", "prefix_sha256"}
        and all(type(info[k]) is int and info[k] > 0 for k in ("complete_bytes", "omitted_bytes"))
        and isinstance(info["prefix_sha256"], str)
        and len(info["prefix_sha256"]) == 64
        and all(c in "0123456789abcdef" for c in info["prefix_sha256"])
    )


def valid_idle_result(result, folder, recording, lines):
    """Verify the saved answer independently of whether the source has grown."""
    if not isinstance(result, dict):
        return False
    payload = result.copy()
    version = payload.pop("schema_version", None)
    if (type(version) is not int or version != 2 or payload.pop("meeting_id", None) != folder.name
            or payload.pop("recording", None) != recording):
        return False
    if "recovery" in payload and not _valid_recovery(payload.pop("recovery")):
        return False
    try:
        verify_result(payload, lines)
    except ExtractionError:
        return False
    return True


def _prepare_meeting(folder, session):
    destination = folder / "details.json"
    try:
        existing = parse_result(destination.read_text(encoding="utf-8"))
    except FileNotFoundError:
        has_output = False
    except ValueError:
        has_output, existing = True, None
    else:
        has_output = True
        if _existing_unversioned_result(existing, folder):
            return

    recording = Recording.model_validate({k: session[k] for k in Recording.model_fields}).model_dump()
    snapshot = inspect_transcript((folder / "transcript.txt").read_bytes())
    if has_output:
        if not valid_idle_result(existing, folder, recording, snapshot.lines):
            destination.rename(folder / f"details.invalid-{uuid4().hex}.json")
        elif snapshot.covers_same_records(existing.get("recovery")):
            # If only the unfinished tail changed, the verified answer still applies.
            recovery = snapshot.recovery_metadata()
            if existing.get("recovery") != recovery:
                if recovery is None:
                    existing.pop("recovery")
                else:
                    existing["recovery"] = recovery
                write_json_atomic(destination, existing, snapshot=snapshot)
                _log_coverage(folder, snapshot)
            return
        # Keep a verified earlier answer in place until atomic replacement succeeds.

    if snapshot.omitted_bytes:
        _log_coverage(folder, snapshot)
    return snapshot, recording


def _log_coverage(folder, snapshot):
    _log_event(folder, f"Transcript recovery covers {snapshot.complete_bytes} bytes, "
                       f"omitted {snapshot.omitted_bytes} trailing bytes", level=logging.WARNING)


def _log_event(folder, diagnostic, *, level=logging.ERROR):
    message = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {folder.name} {diagnostic}"
    logger.log(level, message)
    try:
        with (folder / "extraction.log").open("a", encoding="utf-8") as log:
            log.write(message + "\n")
    except OSError:
        logger.error("Could not write extraction log for %s", folder.name)


def _log_storage_error(folder, error):
    _log_event(folder, f"Cannot read or persist session ({type(error).__name__}), "
                      "no request sent for this attempt. Check storage before restarting.")


def extract_meeting(folder, request):
    """One worker owns closed folders. Reserve each attempt before inference, even across Quit."""
    path = folder / "session.json"
    try:
        session = MeetingCapture._read_session(path)
        used = attempts_used(session)
    except (OSError, ValueError) as error:
        _log_storage_error(folder, error)
        return
    if used >= MAX_ATTEMPTS:
        return

    # A blocked source can be inspected again on restart, without using a model attempt.
    try:
        prepared = _prepare_meeting(folder, session)
    except (OSError, ValueError, KeyError) as error:
        reason = str(error) if isinstance(error, ExtractionError) else type(error).__name__
        _log_event(folder, f"Meeting preparation blocked ({reason}), no attempt reserved")
        return
    if prepared is None:
        return
    snapshot, recording = prepared
    destination = folder / "details.json"
    result = None
    for attempt in range(used + 1, MAX_ATTEMPTS + 1):
        session["extraction_attempts"] = attempt
        try:
            if attempt > used + 1:
                _check_source(folder, snapshot)
            write_json_atomic(path, session)
        except SourceChanged as error:
            _log_event(folder, f"{error}, stopped before retry")
            return
        except OSError as error:
            _log_storage_error(folder, error)
            return

        try:
            if result is None:
                payload = request(snapshot.text, f"idle:{folder.name}", folder.name, recording, attempt)
                verify_result(payload, snapshot.lines)
                result = {**payload, "meeting_id": folder.name, "recording": recording, "schema_version": 2}
                if snapshot.omitted_bytes:
                    result["recovery"] = snapshot.recovery_metadata()
            # A failed replacement can retry the same verified answer without another model call.
            write_json_atomic(destination, result, snapshot=snapshot)
            return
        except SourceChanged as error:
            _log_event(folder, f"attempt {attempt}/{MAX_ATTEMPTS} stopped ({error}), result withheld")
            return
        except Exception as error:
            reason = str(error) if isinstance(error, ExtractionError) else type(error).__name__
            action = "retrying immediately" if attempt < MAX_ATTEMPTS else "stopped"
            _log_event(folder, f"attempt {attempt}/{MAX_ATTEMPTS} failed ({reason}), {action}")
