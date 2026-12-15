import json
from datetime import date, datetime
from pathlib import Path
from queue import SimpleQueue


TRANSCRIPT_DIR = Path(__file__).resolve().parents[2] / "transcript"
PENDING_DIR = TRANSCRIPT_DIR / "pending"

# Retains your current threshold.
BATCH_TOKEN_LIMIT = 11000
POLL_SECONDS = 1


def write_json_atomic(path, data):
    temporary_path = path.with_suffix(path.suffix + ".tmp")

    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    temporary_path.replace(path)


class MeetingCapture:
    """Tk owns the active meeting. The reader drains closed meetings in order."""

    def __init__(self):
        self.active_meeting = None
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
                if session["status"] in ("completed", "interrupted"):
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

        with (self.active_meeting / "transcript.txt").open("a", encoding="utf-8") as file:
            file.write(f"{now:%I:%M:%S %p} {message}\n")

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


def persist_batch(source_id, end_position, text):
    batch_id = f"{source_id}-{end_position:012d}"
    pending_path = PENDING_DIR / f"{batch_id}.json"

    write_json_atomic(
        pending_path,
        {
            "batch_id": batch_id,
            "transcript_date": source_id,
            "text": text,
        },
    )

    return pending_path


def scan_transcript(tokenizer, meeting=None, *, finished=False):
    if meeting is None:
        source_id = date.today().isoformat()
        source_path = TRANSCRIPT_DIR / f"{source_id}.txt"
    else:
        source_id = meeting.name
        source_path = meeting / "transcript.txt"

    if not source_path.exists():
        return []

    checkpoint_path = Path(str(source_path) + ".checkpoint.json")

    checkpoint = {
        "position": 0,
        "batch": "",
    }

    if checkpoint_path.exists():
        checkpoint = json.loads(
            checkpoint_path.read_text(encoding="utf-8")
        )

    batch = checkpoint["batch"]
    pending_paths = []

    with source_path.open("r", encoding="utf-8") as file:
        file.seek(checkpoint["position"])

        while True:
            line = file.readline()

            if not line:
                break

            batch += line

            token_count = len(
                tokenizer.encode(
                    batch,
                    add_special_tokens=False,
                )
            )

            if token_count > BATCH_TOKEN_LIMIT:
                # Save the batch before recording that it was read.
                pending_path = persist_batch(
                    source_id,
                    file.tell(),
                    batch,
                )

                pending_paths.append(pending_path)
                batch = ""

                print(f"Token count exceeded: {token_count}")

        position = file.tell()

    if finished and batch:
        pending_paths.append(persist_batch(source_id, position, batch))
        batch = ""

    if position == checkpoint["position"] and batch == checkpoint["batch"]:
        return []

    write_json_atomic(
        checkpoint_path,
        {
            "position": position,
            "batch": batch,
        },
    )

    return pending_paths


def start_reader(extraction_queue, stop_event, capture):
    from transformers import AutoTokenizer

    TRANSCRIPT_DIR.mkdir(exist_ok=True)
    PENDING_DIR.mkdir(exist_ok=True)

    # Recover batches left pending by an earlier run.
    for pending_path in sorted(PENDING_DIR.glob("*.json")):
        extraction_queue.put(pending_path)

    tokenizer = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3.5-4B"
    )

    while not stop_event.is_set():
        try:
            # Keep supporting the original daily transcript alongside meeting folders.
            for path in scan_transcript(tokenizer):
                extraction_queue.put(path)
            active = capture.active_meeting
            if active is not None:
                for path in scan_transcript(tokenizer, active):
                    extraction_queue.put(path)
            while not capture.finished.empty():
                folder = capture.finished.get_nowait()
                for path in scan_transcript(tokenizer, folder, finished=True):
                    extraction_queue.put(path)

        except Exception as error:
            print(f"Transcript reader stopped: {error}")
            return

        stop_event.wait(POLL_SECONDS)
