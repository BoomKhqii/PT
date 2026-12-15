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

    def test_restart_recovers_whole_meeting_once_and_uses_next_number(self):
        self.capture.append_idle_capture("Résumé")
        folder = self.capture.active_meeting
        self.capture.append_idle_capture("Last line")

        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        self.assertEqual(restarted.finished.get_nowait(), folder)
        session = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        self.assertEqual(session["status"], "interrupted")
        self.assertIsNone(session["ended_at"])
        request = Mock(return_value={"meeting_id": "wrong", "status": "updated",
                                     "session": {}, "updates": [], "session_observations": {}})
        idle.extract_meeting(folder, request)
        idle.extract_meeting(folder, request)
        request.assert_called_once_with(
            (folder / "transcript.txt").read_text(encoding="utf-8"), f"idle:{folder.name}"
        )
        result = json.loads((folder / "details.json").read_text(encoding="utf-8"))
        self.assertEqual(result["meeting_id"], folder.name)
        restarted.append_idle_capture("After restart")
        self.assertEqual(restarted.active_meeting.name, "15-12-2026_meeting-2")

    def test_saved_token_boundary_and_late_append(self):
        # One character per token, including timestamp, space and newline.
        for count in (10_999, 11_000, 11_001, 22_000):
            with self.subTest(count=count):
                capture = idle.MeetingCapture()
                capture.append_idle_capture("é" * (count - len("11:58:00 PM \n")))
                folder = capture.active_meeting
                if count > 11_000:
                    capture.append_idle_capture("Late words")
                capture.saved.put(None)
                tokenizer = Mock()
                tokenizer.encode.side_effect = lambda text, **kw: text
                idle.start_reader(capture, tokenizer)
                tokenizer.encode.assert_called_once()
                self.assertEqual(len(tokenizer.encode.call_args.args[0]), count)
                self.assertFalse(tokenizer.encode.call_args.kwargs["add_special_tokens"])
                if count > 11_000:
                    self.assertEqual(capture.limit_events.get_nowait(), (folder, None))
                self.assertTrue(capture.limit_events.empty())
                self.assertTrue(capture.finished.empty())
                self.assertEqual(capture.active_meeting, folder)

    def test_count_failure_does_not_disable_later_meetings(self):
        self.capture.append_idle_capture("First")
        first = self.capture.active_meeting
        self.capture.finish_meeting()
        self.capture.append_idle_capture("Next")
        second = self.capture.active_meeting
        self.capture.saved.put(None)
        tokenizer = Mock()
        tokenizer.encode.side_effect = [ValueError("count failed"), range(11_001)]
        idle.start_reader(self.capture, tokenizer)
        self.assertEqual(self.capture.limit_events.get_nowait(), (first, "count failed"))
        self.assertEqual(self.capture.limit_events.get_nowait(), (second, None))

    def test_failed_extraction_leaves_transcript_for_restart(self):
        self.capture.append_idle_capture("Retain this meeting")
        folder = self.capture.active_meeting
        self.capture.finish_meeting()
        with self.assertRaises(TimeoutError):
            idle.extract_meeting(folder, Mock(side_effect=TimeoutError))
        self.assertFalse((folder / "details.json").exists())
        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        self.assertEqual(restarted.finished.get_nowait(), folder)
        self.assertIn("Retain this meeting", (folder / "transcript.txt").read_text(encoding="utf-8"))

    def test_invalid_output_is_never_treated_as_complete(self):
        self.capture.append_idle_capture("One meeting")
        folder = self.capture.active_meeting
        self.capture.finish_meeting()
        output = folder / "details.json"
        with self.assertRaises(ValueError):
            idle.extract_meeting(folder, Mock(return_value={}))
        self.assertFalse(output.exists())

        damaged = json.dumps({"meeting_id": folder.name})
        output.write_text(damaged, encoding="utf-8")
        request = Mock(return_value={"session": {}, "updates": [], "status": "updated",
                                     "session_observations": {}})
        idle.extract_meeting(folder, request)
        request.assert_called_once()
        backup, = folder.glob("details.invalid-*.json")
        self.assertEqual(backup.read_text(encoding="utf-8"), damaged)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "updated")
