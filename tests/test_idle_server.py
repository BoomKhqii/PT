"""Run the real chat handler and graph with isolated history and stubbed inference."""

import json
import sys
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from langgraph.checkpoint.sqlite import SqliteSaver


class IdleServerTests(unittest.TestCase):
    def setUp(self):
        # Importing the desktop backend normally opens pt.db and loads memory tools.
        dependencies = ("memory.write_gate", "memory.retrieval", "memory.store",
                        "router", "apps.desktop.pt_speech", "piper")
        self.enterContext(patch.dict(sys.modules, {name: MagicMock() for name in dependencies}))
        sys.modules.pop("main", None)
        sys.modules.pop("server", None)
        with patch("sqlite3.connect"):
            import main
            import server

        self.server = server
        self.enterContext(patch.object(main, "sqlite3"))
        saver = self.enterContext(SqliteSaver.from_conn_string(":memory:"))
        server.app.state.graph = main.builder.compile(checkpointer=saver)
        main.memoryTerm_request.return_value = ([], False)
        self.post = self.enterContext(patch.object(main.requests, "post"))
        self.result = {"session": {}, "status": "updated", "updates": [],
                       "session_observations": {}}

    def chat(self, agent, question, answer, **metadata):
        self.post.return_value.json.return_value = {"message": {"content": answer}, **metadata}
        request = self.server.ChatRequest(agent=agent, message=question, thread_id="same-thread")
        return self.server.chat(request)

    def test_idle_does_not_enter_general_history_even_with_same_thread_id(self):
        self.chat("general", "First question", "First answer")
        reply = self.chat("idle", "Private transcript", json.dumps(self.result))
        self.assertEqual(reply["idle"], self.result)
        self.chat("general", "Next question", "Next answer")
        messages = self.post.call_args.kwargs["json"]["messages"]
        self.assertEqual([m["content"] for m in messages if m["role"] != "system"],
                         ["First question", "First answer", "Next question"])

    def test_truncated_output_fails_even_when_json_is_valid(self):
        for metadata in ({"done": False}, {"done_reason": "length"}):
            with self.subTest(metadata=metadata), self.assertRaises(HTTPException) as caught:
                self.chat("idle", "Meeting", json.dumps(self.result), **metadata)
            self.assertEqual(caught.exception.status_code, 502)
            self.assertIn("truncated", caught.exception.detail)
