import json
import threading
from datetime import date
from pathlib import Path

from transformers import AutoTokenizer


TRANSCRIPT_DIR = Path("transcript")
PENDING_DIR = TRANSCRIPT_DIR / "pending"

# Retains your current threshold.
BATCH_TOKEN_LIMIT = 5500
POLL_SECONDS = 1


def write_json_atomic(path, data):
    temporary_path = path.with_suffix(path.suffix + ".tmp")

    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    temporary_path.replace(path)


def persist_batch(source_path, end_position, text):
    batch_id = f"{source_path.stem}-{end_position:012d}"
    pending_path = PENDING_DIR / f"{batch_id}.json"

    write_json_atomic(
        pending_path,
        {
            "batch_id": batch_id,
            "transcript_date": source_path.stem,
            "text": text,
        },
    )

    return pending_path


def scan_transcript(tokenizer):
    source_path = TRANSCRIPT_DIR / f"{date.today():%Y-%m-%d}.txt"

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
                    source_path,
                    file.tell(),
                    batch,
                )

                pending_paths.append(pending_path)
                batch = ""

                print(f"Token count exceeded: {token_count}")

        position = file.tell()

    write_json_atomic(
        checkpoint_path,
        {
            "position": position,
            "batch": batch,
        },
    )

    return pending_paths


def start_reader(extraction_queue, stop_event):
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
            pending_paths = scan_transcript(tokenizer)

        except Exception as error:
            print(f"Transcript reader stopped: {error}")
            return

        for pending_path in pending_paths:
            extraction_queue.put(pending_path)

        stop_event.wait(POLL_SECONDS)