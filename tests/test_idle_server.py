"""Run the real chat handler and graph with isolated history and stubbed inference."""

import json
import sys
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from langgraph.checkpoint.sqlite import SqliteSaver


from apps.desktop.idle_contract import normalize_result


def isolated_server(case):
    # Importing the desktop backend normally opens pt.db and loads memory tools.
    dependencies = ("memory.write_gate", "memory.retrieval", "memory.store",
                    "router", "apps.desktop.pt_speech", "piper")
    case.enterClassContext(patch.dict(sys.modules, {name: MagicMock() for name in dependencies}))
    sys.modules.pop("main", None)
    sys.modules.pop("server", None)
    with patch("sqlite3.connect"):
        import main
        import server

    case.enterClassContext(patch.object(main, "sqlite3"))
    return main, server


class IdleServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main, cls.server = isolated_server(cls)

    def setUp(self):
        main, server = self.main, self.server
        saver = self.enterContext(SqliteSaver.from_conn_string(":memory:"))
        server.app.state.graph = main.builder.compile(checkpointer=saver)
        main.memoryTerm_request.return_value = ([], False)
        self.post = self.enterContext(patch.object(main.requests, "post"))
        self.size = self.enterContext(patch.object(main, "idle_prompt_size", return_value=900))
        self.result = {"session": {"session_type": "meeting", "title": None, "summary": None},
                       "updates": []}

    def chat(self, agent, question, answer, **metadata):
        self.post.return_value.json.return_value = {"message": {"content": answer},
                                                   "prompt_eval_count": 900, **metadata}
        request = self.server.ChatRequest(agent=agent, message=question, thread_id="same-thread")
        return self.server.chat(request)

    def test_idle_does_not_enter_general_history_even_with_same_thread_id(self):
        self.chat("general", "First question", "First answer")
        reply = self.chat("idle", "Private transcript", json.dumps(self.result))
        self.assertEqual(reply["idle"], normalize_result(self.result, []))
        self.chat("general", "Next question", "Next answer")
        messages = self.post.call_args.kwargs["json"]["messages"]
        self.assertEqual([m["content"] for m in messages if m["role"] != "system"],
                         ["First question", "First answer", "Next question"])

    def test_truncated_output_fails_even_when_json_is_valid(self):
        for metadata in ({"done": False}, {"done_reason": "length"}):
            with self.subTest(metadata=metadata), self.assertRaises(HTTPException) as caught:
                self.chat("idle", "Meeting", json.dumps(self.result), **metadata)
            self.assertEqual(caught.exception.status_code, 502)
            self.assertIn("truncated", caught.exception.detail["idle_error"])

    def test_budget_and_provider_prompt_count(self):
        self.size.return_value = self.main.IDLE_CONTEXT - self.main.IDLE_OUTPUT + 1
        with self.assertRaises(HTTPException):
            self.chat("idle", "Meeting", json.dumps(self.result))
        self.post.assert_not_called()
        self.size.return_value = 900
        for actual in (None, 500, self.main.IDLE_CONTEXT):
            with self.subTest(actual=actual), self.assertRaises(HTTPException):
                self.chat("idle", "Meeting", json.dumps(self.result), prompt_eval_count=actual)

    def test_model_receives_numbered_words_and_recording_context(self):
        recording = {"status": "interrupted", "started_at": "2026-12-16T09:00:00+11:00", "ended_at": None}
        self.post.return_value.json.return_value = {
            "message": {"content": json.dumps(self.result)}, "prompt_eval_count": 900}
        req = self.server.ChatRequest(agent="idle", message="09:00:00 AM At 5 pm.\nNext line.\n",
                                      thread_id="idle:m1", meeting_id="m1", recording=recording)
        self.server.chat(req)
        payload = self.post.call_args.kwargs["json"]
        self.assertEqual(payload["options"]["num_ctx"], self.main.IDLE_CONTEXT)
        content = payload["messages"][1]["content"]
        self.assertIn(json.dumps(recording), content)
        self.assertIn('"meeting_id": "m1"', content)
        self.assertTrue(content.endswith("1|At 5 pm.\n2|Next line."))

    def test_errors_do_not_echo_model_response(self):
        secret = "private response"
        for raw in ["{}", "not JSON " + secret, '{"session":null,"session":null}',
                    json.dumps({**self.result, secret: secret})]:
            with self.assertRaises(HTTPException) as caught:
                self.chat("idle", "Meeting", raw)
            self.assertNotIn(secret, str(caught.exception.detail))
