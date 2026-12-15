import json
from datetime import datetime
from pathlib import Path
from queue import SimpleQueue
from uuid import uuid4


TRANSCRIPT_DIR = Path(__file__).resolve().parents[2] / "transcript"
MEETING_TOKEN_LIMIT = 11_000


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
                if session["status"] in ("completed", "interrupted") and not old_details.exists():
                    self.finished.put(path.parent)
            except (OSError, ValueError, KeyError) as error:
                print(f"Could not recover {path}: {error}")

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


def valid_idle_result(result):
    """Apply the /chat response contract to both new and recovered details."""
    return (
        isinstance(result, dict)
        and isinstance(result.get("session"), dict)
        and isinstance(result.get("status"), str)
        and isinstance(result.get("updates"), list)
        and all(isinstance(update, dict) for update in result["updates"])
        and isinstance(result.get("session_observations"), dict)
    )


def extract_meeting(folder, request):
    """A closed folder is the unit of extraction, including on restart."""
    destination = folder / "details.json"
    if destination.exists():
        try:
            result = json.loads(destination.read_text(encoding="utf-8"))
        except ValueError:
            result = None
        if valid_idle_result(result) and result.get("meeting_id") == folder.name:
            return
        # Keep damaged or mismatched output available for inspection.
        destination.rename(folder / f"details.invalid-{uuid4().hex}.json")

    transcript = (folder / "transcript.txt").read_text(encoding="utf-8")
    if not transcript.strip():
        return
    if not transcript.endswith("\n"):
        raise ValueError("Incomplete final transcript record.")
    result = request(transcript, f"idle:{folder.name}")
    if not valid_idle_result(result):
        raise ValueError("Invalid Idle extraction result.")
    write_json_atomic(destination, {**result, "meeting_id": folder.name})
