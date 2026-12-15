import json
import logging
from datetime import datetime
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


def write_json_atomic(path, data):
    temporary_path = path.with_suffix(path.suffix + ".tmp")

    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    temporary_path.replace(path)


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


def _existing_unversioned_result(result, folder):
    """Only files already saved by earlier desktops use the original type checks."""
    return (
        isinstance(result, dict)
        and "schema_version" not in result
        and result.get("meeting_id") == folder.name
        and isinstance(result.get("session"), dict)
        and isinstance(result.get("status"), str)
        and isinstance(result.get("updates"), list)
        and all(isinstance(update, dict) for update in result["updates"])
        and isinstance(result.get("session_observations"), dict)
    )


def valid_idle_result(result, folder, recording, lines):
    if not isinstance(result, dict):
        return False
    payload = result.copy()
    version = payload.pop("schema_version", None)
    if (type(version) is not int or version != 2 or payload.pop("meeting_id", None) != folder.name
            or payload.pop("recording", None) != recording):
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
    transcript = (folder / "transcript.txt").read_text(encoding="utf-8")
    if not transcript.strip():
        raise ExtractionError("Empty transcript")
    if not transcript.endswith("\n"):
        raise ExtractionError("Incomplete final transcript record")
    lines = source_lines(transcript)
    if has_output:
        if valid_idle_result(existing, folder, recording, lines):
            return
        destination.rename(folder / f"details.invalid-{uuid4().hex}.json")

    return transcript, recording, lines


def _log_error(folder, diagnostic):
    message = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {folder.name} {diagnostic}"
    logger.error(message)
    try:
        with (folder / "extraction.log").open("a", encoding="utf-8") as log:
            log.write(message + "\n")
    except OSError:
        logger.error("Could not write extraction log for %s", folder.name)


def _log_storage_error(folder, error):
    _log_error(folder, f"Cannot read or persist session ({type(error).__name__}), "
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
    destination = folder / "details.json"
    result = None
    for attempt in range(used + 1, MAX_ATTEMPTS + 1):
        preparation_error = None
        try:
            if result is None:
                prepared = _prepare_meeting(folder, session)
                if prepared is None:
                    return
                transcript, recording, lines = prepared
        except (OSError, ValueError, KeyError) as error:
            preparation_error = error

        session["extraction_attempts"] = attempt
        try:
            write_json_atomic(path, session)
        except OSError as error:
            _log_storage_error(folder, error)
            return

        try:
            if preparation_error:
                raise preparation_error
            if result is None:
                payload = request(transcript, f"idle:{folder.name}", folder.name, recording, attempt)
                verify_result(payload, lines)
                result = {**payload, "meeting_id": folder.name, "recording": recording, "schema_version": 2}
            # A failed replacement can retry the same verified answer without another model call.
            write_json_atomic(destination, result)
            return
        except Exception as error:
            reason = str(error) if isinstance(error, ExtractionError) else type(error).__name__
            action = "retrying immediately" if attempt < MAX_ATTEMPTS else "stopped"
            _log_error(folder, f"attempt {attempt}/{MAX_ATTEMPTS} failed ({reason}), {action}")
