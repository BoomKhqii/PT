import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from apps.desktop import idle_behaviour as idle
from apps.desktop.idle_contract import normalize_result


class MeetingCaptureTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "transcript"
        self.enterContext(patch.object(idle, "TRANSCRIPT_DIR", self.root))
        self.clock = self.enterContext(patch.object(idle, "datetime"))
        self.clock.now.return_value = datetime(2026, 12, 15, 23, 58)
        self.capture = idle.MeetingCapture()
        self.result = normalize_result({"session": {"session_type": "meeting", "title": None,
                                                    "summary": None}, "updates": []}, [])

    def closed(self):
        self.capture.append_idle_capture("Private meeting")
        self.capture.finish_meeting()
        return self.capture.finished.get_nowait()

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
        request = Mock(return_value=self.result)
        idle.extract_meeting(folder, request)
        idle.extract_meeting(folder, request)
        request.assert_called_once_with(
            (folder / "transcript.txt").read_text(encoding="utf-8"), f"idle:{folder.name}",
            folder.name, {k: session[k] for k in ("status", "started_at", "ended_at")}, 1
        )
        result = json.loads((folder / "details.json").read_text(encoding="utf-8"))
        self.assertEqual(result["meeting_id"], folder.name)
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["recording"]["status"], "interrupted")
        self.assertEqual(json.loads((folder / "session.json").read_text())["extraction_attempts"], 1)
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

    def test_three_failures_stop_even_after_restart_and_log_safely(self):
        folder = self.closed()
        request = Mock(side_effect=TimeoutError("Private meeting"))
        with self.assertLogs(idle.logger) as logs:
            idle.extract_meeting(folder, request)
        idle.extract_meeting(folder, request)
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args[-1] for call in request.call_args_list], [1, 2, 3])
        self.assertEqual(len(logs.output), 3)
        log = (folder / "extraction.log").read_text()
        self.assertEqual(log.count("retrying immediately"), 2)
        self.assertIn("3/3 failed (TimeoutError), stopped", log)
        self.assertNotIn("Private meeting", log)
        self.assertFalse((folder / "details.json").exists())
        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        self.assertTrue(restarted.finished.empty())
        self.assertIn("Private meeting", (folder / "transcript.txt").read_text())

    def test_retry_then_success_with_one_result(self):
        folder = self.closed()
        request = Mock(side_effect=[TimeoutError, {**self.result, "meeting_id": "wrong"}, self.result])
        with self.assertLogs(idle.logger):
            idle.extract_meeting(folder, request)
        idle.extract_meeting(folder, request)
        self.assertEqual(request.call_count, 3)
        self.assertEqual(json.loads((folder / "details.json").read_text())["meeting_id"], folder.name)

    def test_interrupted_attempt_is_counted_on_restart(self):
        folder = self.closed()
        with self.assertRaises(KeyboardInterrupt):
            idle.extract_meeting(folder, Mock(side_effect=KeyboardInterrupt))
        request = Mock(side_effect=TimeoutError)
        with self.assertLogs(idle.logger):
            idle.extract_meeting(folder, request)
        self.assertEqual(request.call_count, 2)

    def test_save_retry_reuses_verified_result(self):
        folder = self.closed()
        write = idle.write_json_atomic
        saves = []
        def deny_first(path, data):
            if path.name == "details.json":
                saves.append(data)
                if len(saves) == 1:
                    raise PermissionError
            write(path, data)
        request = Mock(return_value=self.result)
        with patch.object(idle, "write_json_atomic", side_effect=deny_first), self.assertLogs(idle.logger):
            idle.extract_meeting(folder, request)
        request.assert_called_once()
        self.assertEqual(len(saves), 2)
        self.assertTrue((folder / "details.json").is_file())

    def test_storage_error_never_starts_untracked_inference(self):
        folder = self.closed()
        request = Mock()
        with patch.object(idle, "write_json_atomic", side_effect=PermissionError), self.assertLogs(idle.logger):
            idle.extract_meeting(folder, request)
        request.assert_not_called()
        self.assertIn("no request sent", (folder / "extraction.log").read_text())

    def test_incomplete_transcript_isolated_across_restart(self):
        folder = self.closed()
        other = self.closed()
        path = folder / "transcript.txt"
        path.write_bytes(b"incomplete\xc3")
        request = Mock(return_value=self.result)
        with self.assertLogs(idle.logger):
            idle.extract_meeting(folder, request)
        request.assert_not_called()
        self.assertEqual(path.read_bytes(), b"incomplete\xc3")
        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        self.assertEqual(restarted.finished.get_nowait(), other)
        self.assertTrue(restarted.finished.empty())
        idle.extract_meeting(other, request)
        self.assertTrue((other / "details.json").is_file())

    def test_changed_evidence_cannot_pass_recovery(self):
        folder = self.closed()
        request = Mock(return_value=self.result)
        idle.extract_meeting(folder, request)
        path = folder / "details.json"
        result = json.loads(path.read_text())
        result["session_observations"]["decisions"] = ["r1"]
        path.write_text(json.dumps(result))
        idle.extract_meeting(folder, request)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(json.loads(path.read_text())["session_observations"]["decisions"], [])

    def test_unversioned_saved_result_stays_untouched(self):
        folder = self.closed()
        old = json.dumps({"meeting_id": folder.name, "session": {}, "updates": [],
                          "status": "updated", "session_observations": {}})
        path = folder / "details.json"
        path.write_text(old)
        request = Mock()
        idle.extract_meeting(folder, request)
        request.assert_not_called()
        self.assertEqual(path.read_text(), old)

    def test_invalid_output_is_never_treated_as_complete(self):
        folder = self.closed()
        output = folder / "details.json"
        with self.assertLogs(idle.logger):
            idle.extract_meeting(folder, Mock(return_value={}))
        self.assertFalse(output.exists())

        folder = self.closed()
        output = folder / "details.json"
        damaged = json.dumps({"meeting_id": folder.name})
        output.write_text(damaged, encoding="utf-8")
        request = Mock(return_value=self.result)
        idle.extract_meeting(folder, request)
        request.assert_called_once()
        backup, = folder.glob("details.invalid-*.json")
        self.assertEqual(backup.read_text(encoding="utf-8"), damaged)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "no_relevant_update")
