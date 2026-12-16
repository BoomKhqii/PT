import json
import unittest
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from apps.desktop import idle_behaviour as idle
from apps.desktop.idle_contract import normalize_result, source_lines


class TranscriptInspectionTests(unittest.TestCase):
    def test_newline_boundaries_and_exact_byte_offsets(self):
        text = "11:59:59 PM Résumé\n\n12:00:00 AM 東京\n"
        for ending in ("\n", "\r\n"):
            prefix = text.replace("\n", ending).encode()
            for tail in (b"", b"unfinished", b"torn\xc3", b"unfinished\r"):
                with self.subTest(ending=ending, tail=tail):
                    snapshot = idle.inspect_transcript(prefix + tail)
                    self.assertEqual(snapshot.text, text)
                    self.assertEqual(snapshot.lines, [
                        ("11:59:59 PM", "Résumé"), (None, ""), ("12:00:00 AM", "東京")
                    ])
                    self.assertEqual(snapshot.complete_bytes, len(prefix))
                    self.assertEqual(snapshot.omitted_bytes, len(tail))
                    self.assertEqual(snapshot.recovery_metadata(), {
                        "complete_bytes": len(prefix), "omitted_bytes": len(tail),
                        "prefix_sha256": sha256(prefix).hexdigest(),
                    } if tail else None)

    def test_no_usable_record_or_invalid_interior_is_blocked(self):
        for raw in (b"", b"partial", b"\r", b"\r\n \npartial", b"09:00:00 AM \n",
                    b"first\nbroken\xff\nlast\n", b"first\nbroken\xc3\npartial"):
            with self.subTest(raw=raw), self.assertRaises(idle.ExtractionError):
                idle.inspect_transcript(raw)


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

    def recover(self, request):
        restarted = idle.MeetingCapture()
        restarted.recover_meetings()
        while not restarted.finished.empty():
            idle.extract_meeting(restarted.finished.get_nowait(), request)

    def partial(self):
        folder = self.closed()
        (folder / "transcript.txt").write_bytes(b"First\nLast")
        with self.assertLogs(idle.logger, level="WARNING"):
            idle.extract_meeting(folder, Mock(return_value=self.result))
        return folder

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
        def deny_first(path, data, **kwargs):
            if path.name == "details.json":
                saves.append(data)
                if len(saves) == 1:
                    raise PermissionError
            write(path, data, **kwargs)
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
        pending = [restarted.finished.get_nowait(), restarted.finished.get_nowait()]
        self.assertCountEqual(pending, [folder, other])
        with self.assertLogs(idle.logger):
            for item in pending:
                idle.extract_meeting(item, request)
        request.assert_called_once()
        self.assertNotIn("extraction_attempts", json.loads((folder / "session.json").read_text()))
        self.assertTrue((other / "details.json").is_file())

    def test_preparation_failures_preserve_attempts_and_log_once(self):
        for source in (None, b"", b"no newline", b"first\n\xff\n", b"01:02:03 PM  \n"):
            with self.subTest(source=source):
                folder = self.closed()
                path = folder / "transcript.txt"
                if source is None:
                    path.unlink()
                else:
                    path.write_bytes(source)
                session = folder / "session.json"
                state = json.loads(session.read_text())
                idle.write_json_atomic(session, dict(state, extraction_attempts=1))
                before = session.read_bytes()
                request = Mock(return_value=self.result)
                with self.assertLogs(idle.logger) as logs:
                    idle.extract_meeting(folder, request)
                self.assertEqual(len(logs.output), 1)
                self.assertIn("no attempt reserved", logs.output[0])
                self.assertEqual(session.read_bytes(), before)
                request.assert_not_called()
                path.write_bytes(b"Repaired\n")
                idle.extract_meeting(folder, request)
                request.assert_called_once()
                self.assertEqual(request.call_args.args[-1], 2)

    def test_recovery_excludes_only_the_tail_then_reextracts_after_repair(self):
        prefix = "11:58:00 PM Résumé\r\n12:00:00 AM Monday\n".encode()
        for tail, completion in ((b"Friday", b"\n"), (b"Caf\xc3", b"\xa9\r\n"), (b"Friday\r", b"\n")):
            with self.subTest(tail=tail):
                folder = self.closed()
                path = folder / "transcript.txt"
                path.write_bytes(prefix + tail)
                request = Mock(return_value=self.result)
                with self.assertLogs(idle.logger, level="WARNING"):
                    idle.extract_meeting(folder, request)
                output = folder / "details.json"
                first = json.loads(output.read_text())
                self.assertEqual(first["recovery"], {
                    "complete_bytes": len(prefix), "omitted_bytes": len(tail),
                    "prefix_sha256": sha256(prefix).hexdigest(),
                })
                self.assertEqual(path.read_bytes(), prefix + tail)
                self.assertEqual(request.call_args.args[0], prefix.decode().replace("\r\n", "\n"))
                self.assertEqual(set(request.call_args.args[3]), {"status", "started_at", "ended_at"})
                log = (folder / "extraction.log").read_text()
                self.assertIn(f"omitted {len(tail)} trailing bytes", log)
                self.assertNotIn("Monday", log)
                self.assertNotIn("Friday", log)
                idle.extract_meeting(folder, request)
                request.assert_called_once()
                repaired = prefix + tail + completion
                path.write_bytes(repaired)
                idle.extract_meeting(folder, request)
                idle.extract_meeting(folder, request)
                self.assertEqual(request.call_count, 2)
                self.assertEqual(request.call_args.args[0], repaired.decode().replace("\r\n", "\n"))
                self.assertNotIn("recovery", json.loads(output.read_text()))
                self.assertEqual(path.read_bytes(), repaired)

    def test_interrupted_meeting_retains_evidence_across_repair_and_restart(self):
        self.capture.append_idle_capture("Interrupted")
        folder = self.capture.active_meeting
        path = folder / "transcript.txt"
        output = folder / "details.json"
        path.write_bytes("11:59:59 PM Résumé\r\n\r\n12:00:00 AM Caf".encode())

        def extract(text, thread, meeting, recording, attempt):
            lines = source_lines(text)
            evidence = [{"line": i, "quote": words, "role": "support"}
                        for i, (_, words) in enumerate(lines, 1) if words]
            record = dict(category="key_points", title="Session", content=text,
                          importance=4, relevance=5, confidence=0.95, state="stated",
                          speaker=None, owner=None, date_text=None, uncertainty=None, evidence=evidence)
            return normalize_result({"session": self.result["session"], "updates": [record]}, lines)

        request = Mock(side_effect=extract)
        with self.assertLogs(idle.logger, level="WARNING"):
            self.recover(request)
        first = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(first["recording"]["status"], "interrupted")
        self.assertIsNone(first["recording"]["ended_at"])
        self.assertEqual(len(first["updates"][0]["evidence"]), 1)
        self.recover(request)
        request.assert_called_once()

        path.write_bytes(path.read_bytes() + "é\r\n".encode())
        self.recover(request)
        self.recover(request)
        self.assertEqual(request.call_count, 2)
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertNotIn("recovery", result)
        self.assertEqual(result["updates"][0]["evidence"], [
            {"line": 1, "timestamp": "11:59:59 PM", "quote": "Résumé", "role": "support"},
            {"line": 3, "timestamp": "12:00:00 AM", "quote": "Café", "role": "support"},
        ])
        self.assertFalse(list(folder.glob("details.invalid-*")))

    def test_tail_changes_refresh_metadata_without_inference_or_reservation(self):
        folder = self.partial()
        session = (folder / "session.json").read_bytes()
        output = folder / "details.json"
        path = folder / "transcript.txt"
        request = Mock()
        for tail in (b"Last part\xc3", b"x", b""):
            path.write_bytes(b"First\n" + tail)
            with self.assertLogs(idle.logger, level="WARNING"):
                self.recover(request)
            result = json.loads(output.read_text())
            if tail:
                self.assertEqual(result["recovery"]["omitted_bytes"], len(tail))
            else:
                self.assertNotIn("recovery", result)
            self.assertEqual((folder / "session.json").read_bytes(), session)
        request.assert_not_called()

    def test_same_length_prefix_edit_requires_new_answer(self):
        folder = self.partial()
        (folder / "transcript.txt").write_bytes(b"Other\nLast")
        request = Mock(return_value=self.result)
        with self.assertLogs(idle.logger, level="WARNING"):
            self.recover(request)
        self.recover(request)
        request.assert_called_once()
        self.assertEqual(request.call_args.args[0], "Other\n")

    def test_invalid_partial_results_are_quarantined_before_retry(self):
        for change in ("payload", "metadata", "identity"):
            with self.subTest(change=change):
                folder = self.partial()
                output = folder / "details.json"
                saved = json.loads(output.read_text())
                if change == "payload":
                    saved["updates"] = "malformed"
                elif change == "metadata":
                    saved["recovery"]["omitted_bytes"] = True
                else:
                    saved["meeting_id"] = "other"
                idle.write_json_atomic(output, saved)
                with self.assertLogs(idle.logger):
                    idle.extract_meeting(folder, Mock(side_effect=TimeoutError))
                self.assertFalse(output.exists())
                backup, = folder.glob("details.invalid-*.json")
                self.assertEqual(json.loads(backup.read_text()), saved)

    def test_preserve_verified_answer_when_changed_source_exhausts_budget(self):
        for earlier, changed in ((b"First\n", b"First\nLast"), (b"First\nLast", b"First\nLast\n")):
            with self.subTest(earlier=earlier):
                folder = self.closed()
                path = folder / "transcript.txt"
                path.write_bytes(earlier)
                with patch.object(idle, "logger"):
                    idle.extract_meeting(folder, Mock(return_value=self.result))
                output = folder / "details.json"
                before = output.read_bytes()
                path.write_bytes(changed)
                request = Mock(side_effect=TimeoutError)
                with self.assertLogs(idle.logger):
                    idle.extract_meeting(folder, request)
                idle.extract_meeting(folder, request)
                self.assertEqual(request.call_count, 2)
                self.assertEqual(output.read_bytes(), before)
                self.assertFalse(list(folder.glob("details.invalid-*")))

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

    def test_source_changes_during_inference_defer_publication_and_retries(self):
        for scenario in ("edit", "delete", "timeout"):
            with self.subTest(scenario=scenario):
                folder = self.partial()
                path = folder / "transcript.txt"
                path.write_bytes(b"First\nLast\n")
                output = folder / "details.json"
                before = output.read_bytes()

                def change_source(*args):
                    if scenario == "delete":
                        path.unlink()
                    else:
                        path.write_bytes(b"First\nLast\nCorrection\n")
                    if scenario == "timeout":
                        raise TimeoutError
                    return self.result

                request = Mock(side_effect=change_source)
                with self.assertLogs(idle.logger):
                    idle.extract_meeting(folder, request)
                request.assert_called_once()
                self.assertEqual(json.loads((folder / "session.json").read_text())["extraction_attempts"], 2)
                self.assertEqual(before, output.read_bytes())
                self.assertFalse((folder / "details.json.tmp").exists())

    def test_source_change_before_cached_save_retry_keeps_prior_output(self):
        folder = self.partial()
        path = folder / "transcript.txt"
        path.write_bytes(b"First\nLast\n")
        output = folder / "details.json"
        before = output.read_bytes()
        replace = Path.replace

        def fail_publish(temp, destination):
            if destination == output:
                path.write_bytes(b"First\nLast\nCorrection\n")
                raise PermissionError
            return replace(temp, destination)

        request = Mock(return_value=self.result)
        with patch.object(Path, "replace", fail_publish), self.assertLogs(idle.logger):
            self.recover(request)
        request.assert_called_once()
        self.assertEqual(before, output.read_bytes())
        self.assertFalse((folder / "details.json.tmp").exists())
        self.assertEqual(json.loads((folder / "session.json").read_text())["extraction_attempts"], 2)
        self.recover(request)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[0], "First\nLast\nCorrection\n")
        self.assertNotIn("recovery", json.loads(output.read_text()))
        self.recover(request)
        self.assertEqual(request.call_count, 2)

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
