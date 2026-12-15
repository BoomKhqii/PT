"""Exercise the desktop event loop with controlled Whisper, chat and playback timing."""

import importlib.util
import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch


class AgentSwitchTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "apps" / "desktop" / "main.py"
        spec = importlib.util.spec_from_file_location("desktop_main", path)
        app = self.app = importlib.util.module_from_spec(spec)
        modules = ("state", "logic", "orb", "tkinter", "piper", "pt_speech", "requests", "idle_behaviour")
        with patch.dict(sys.modules, {name: MagicMock() for name in modules}):
            spec.loader.exec_module(app)

        app.state.progress = 0
        app.state.opened = True
        app.is_playback_echo.return_value = False
        app.listening_context.return_value = "study"
        app.requests.RequestException = OSError
        app.subprocess = MagicMock()
        app.subprocess.Popen.side_effect = lambda *a, **kw: Mock(poll=Mock(return_value=None))
        self.capture = app.MeetingCapture.return_value
        app.start_reader.__name__ = "start_reader"

        # Hold each worker until the test explicitly runs it.
        self.workers = {}
        app.threading = Mock()
        app.threading.Thread.side_effect = self.thread
        widgets = [MagicMock() for _ in range(25)]
        widgets[3] = {"placeholder_visible": False}
        widgets[10] = dict(app.THEMES["dark"])
        self.window, self.agent, self.mic, self.draft = (widgets[i] for i in (0, 2, 5, 23))
        self.agent.get.return_value = "general"
        self.agent.set.side_effect = lambda name: setattr(self.agent.get, "return_value", name)
        app.orb.return_value = widgets
        self.callbacks = {}
        self.window.after.side_effect = lambda ms, fn: self.callbacks.update({ms: fn})
        self.window.mainloop.side_effect = self.start

    def thread(self, *, target, args=(), daemon):
        worker = self.workers[target.__name__] = Mock()
        worker.args = args
        worker.is_alive.return_value = True
        worker.run.side_effect = lambda: target(*args)
        return worker

    def start(self):
        self.change = self.app.orb.call_args.args[0]
        self.quit = self.window.protocol.call_args.args[1]
        self.poll = self.callbacks[50]
        self.window.after_idle.call_args.args[0]()  # Start the first microphone.
        self.scenario()

    def read(self, *steps):
        """Interleave UI actions with real read_microphone() output before EOF."""
        def lines():
            for step in steps:
                if callable(step):
                    step()
                else:
                    yield f"[00:00:01.000 --> 00:00:02.000] {step}\n"
                    yield "### Transcription 1 END\n"

        reader = self.workers["read_microphone"]
        process = reader.args[0]
        process.stdout = nullcontext(lines())
        reader.run()
        reader.is_alive.return_value = False
        self.poll()

    def test_general_waits_for_late_speech_reply_and_playback(self):
        def switch():
            self.change("idle")
            self.change("academic")
            self.draft.bind.call_args.args[1]()
            self.poll()
            self.assertNotIn("request_reply", self.workers)
            self.assertEqual(self.agent.get(), "general")

        def scenario():
            self.read("First", self.poll, switch, "last")
            request = self.workers["request_reply"]
            self.poll()
            self.app.requests.post.return_value.json.return_value = {"reply": "Yes"}
            request.run()
            self.poll()
            self.assertEqual(self.agent.get(), "general")
            self.assertEqual(self.app.subprocess.Popen.call_count, 1)
            payload = self.app.requests.post.call_args.kwargs["json"]
            self.assertEqual(payload["message"], "First last")
            self.assertEqual(payload["agent"], "general")
            self.assertEqual(payload["desktop_context"], "study")
            self.assertTrue(payload["listening"])
            self.workers["play_reply"].run()
            self.poll()
            self.assertEqual(self.agent.get(), "idle")
            self.assertEqual(self.app.subprocess.Popen.call_count, 2)
            self.read(lambda: self.change("general"))
            self.capture.append_idle_capture.assert_not_called()
            self.app.requests.post.assert_called_once()

        self.scenario = scenario
        self.app.main()

    def test_failed_request_stays_with_original_agent_until_retry(self):
        def scenario():
            self.read("Question", lambda: self.change("academic"))
            self.app.requests.post.side_effect = OSError("offline")
            self.workers["request_reply"].run()
            self.poll()
            self.poll()
            self.assertEqual(self.agent.get(), "general")
            self.app.requests.post.assert_called_once()
            self.app.requests.post.side_effect = None
            self.app.requests.post.return_value.json.return_value = {
                "reply": "Yes", "commands": [{"action": "set_voice_output", "enabled": False}]
            }
            self.read(lambda: self.change("academic"))
            self.workers["request_reply"].run()
            self.poll()
            self.assertEqual(self.app.requests.post.call_args.kwargs["json"]["message"], "Question")
            self.assertEqual(self.agent.get(), "academic")
            self.assertNotIn("play_reply", self.workers)

        self.scenario = scenario
        self.app.main()

    def test_idle_saves_late_speech_before_switch_and_quit(self):
        def scenario():
            self.read(lambda: self.change("idle"))
            self.read("Start", self.poll, lambda: self.change("general"), self.poll, "end")
            self.capture.append_idle_capture.assert_called_once_with("Start end")
            self.capture.finish_meeting.assert_called_once()
            self.assertEqual(self.agent.get(), "general")
            self.read(lambda: self.change("idle"))
            self.read(self.quit, self.poll, "On quit")
            self.capture.append_idle_capture.assert_called_with("On quit")
            self.assertEqual(self.capture.finish_meeting.call_count, 2)
            self.window.destroy.assert_called_once()
            self.assertNotIn("request_reply", self.workers)

        self.scenario = scenario
        self.app.main()

    def test_failed_idle_save_blocks_switch_and_muted_retry_stays_muted(self):
        def scenario():
            self.read(lambda: self.change("idle"))
            self.capture.append_idle_capture.side_effect = OSError("locked")
            self.read("Keep me", lambda: self.change("general"))
            self.assertEqual(self.agent.get(), "idle")
            self.capture.finish_meeting.assert_not_called()
            self.capture.append_idle_capture.side_effect = None
            mute = next(c.kwargs["command"] for c in self.mic.configure.call_args_list if "command" in c.kwargs)
            mute()
            starts = self.app.subprocess.Popen.call_count
            self.read(lambda: self.change("general"))
            self.capture.append_idle_capture.assert_called_with("Keep me")
            self.capture.finish_meeting.assert_called_once()
            self.assertEqual(self.agent.get(), "general")
            self.assertEqual(self.app.subprocess.Popen.call_count, starts)

        self.scenario = scenario
        self.app.main()

    def test_quit_supersedes_idle_switch_and_failed_close_can_retry(self):
        def scenario():
            self.read(lambda: self.change("idle"))
            self.change("idle")
            self.workers["read_microphone"].args[0].terminate.assert_not_called()
            self.capture.finish_meeting.side_effect = [OSError("locked"), None]
            self.read(lambda: self.change("general"), self.quit, "Last words")
            self.window.destroy.assert_not_called()
            self.assertEqual(self.agent.get(), "idle")
            self.read(lambda: self.change("general"), self.quit, self.poll)
            self.window.destroy.assert_called_once()
            self.capture.append_idle_capture.assert_called_once_with("Last words")
            self.assertEqual(self.capture.finish_meeting.call_count, 2)
            self.assertEqual(self.agent.get(), "idle")

        self.scenario = scenario
        self.app.main()
