import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from apps.desktop import idle_behaviour as idle


class MeetingCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "transcript"
        self.enterContext(patch.object(idle, "TRANSCRIPT_DIR", self.root))
        self.enterContext(patch.object(idle, "PENDING_DIR", self.root / "pending"))
        self.clock = self.enterContext(patch.object(idle, "datetime"))
        self.clock.now.return_value = datetime(2026, 12, 15, 23, 58)
        self.capture = idle.MeetingCapture()

    def test_numbering_and_midnight(self):
        self.capture.append_idle_capture("First meeting")
        self.capture.finish_meeting()
        self.capture.append_idle_capture("Before midnight")
        folder = self.root / "15-12-2026_meeting-2"
        self.assertEqual(self.capture.active_meeting, folder)
        self.clock.now.return_value = datetime(2026, 12, 16, 0, 1)
        self.capture.append_idle_capture("After midnight")
        self.capture.finish_meeting()
        transcript = (folder / "transcript.txt").read_text(encoding="utf-8")
        self.assertEqual(transcript.splitlines(), [
            "11:58:00 PM Before midnight",
            "12:01:00 AM After midnight",
        ])
        session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session["status"], "completed")
        self.assertTrue(session["ended_at"].startswith("2026-12-16"))
        self.capture.append_idle_capture("New meeting")
        self.assertEqual(self.capture.active_meeting.name, "16-12-2026_meeting-1")

    def test_failed_close_keeps_meeting_open_for_retry(self):
        self.capture.append_idle_capture("Saved draft")
        folder = self.capture.active_meeting
        with patch.object(idle, "write_json_atomic", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.capture.finish_meeting()
        self.assertEqual(self.capture.active_meeting, folder)
        self.assertTrue(self.capture.finished.empty())
        self.capture.finish_meeting()
        self.capture.finish_meeting()
        self.assertEqual(self.capture.finished.get_nowait(), folder)
        self.assertTrue(self.capture.finished.empty())

    def test_restart_recovers_saved_tail_once_and_uses_next_number(self):
        idle.PENDING_DIR.mkdir(parents=True)
        tokenizer = Mock()
        tokenizer.encode.return_value = [1]
        self.capture.append_idle_capture("Résumé")
        folder = self.capture.active_meeting
        self.assertEqual(idle.scan_transcript(tokenizer, folder), [])
        self.capture.append_idle_capture("Last line")

        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        self.assertEqual(restarted.finished.get_nowait(), folder)
        session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session["status"], "interrupted")
        self.assertIsNone(session["ended_at"])
        pending, = idle.scan_transcript(tokenizer, folder, finished=True)
        batch = json.loads(pending.read_text(encoding="utf-8"))
        self.assertEqual(batch["text"], (folder / "transcript.txt").read_text(encoding="utf-8"))
        self.assertEqual(idle.scan_transcript(tokenizer, folder, finished=True), [])
        restarted.append_idle_capture("After restart")
        self.assertEqual(restarted.active_meeting.name, "15-12-2026_meeting-2")
