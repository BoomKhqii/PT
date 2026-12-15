"""Opt in with PT_TEST_OLLAMA=1. Only synthetic transcripts go to localhost."""

import json
import os
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


from apps.desktop.idle_behaviour import extract_meeting
from apps.desktop.idle_contract import ExtractionError

if __package__:
    from .test_idle_server import isolated_server
else:
    from test_idle_server import isolated_server


@unittest.skipUnless(os.environ.get("PT_TEST_OLLAMA") == "1", "requires local Ollama")
class LiveIdleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main, cls.server = isolated_server(cls)

    def extract(self, text):
        folder = Path(self.enterContext(TemporaryDirectory())) / "16-12-2026_meeting-1"
        folder.mkdir()
        session = {"meeting_id": folder.name, "status": "completed",
                   "started_at": "2026-12-16T09:00:00+11:00", "ended_at": "2026-12-16T10:00:00+11:00"}
        (folder / "session.json").write_text(json.dumps(session))
        (folder / "transcript.txt").write_text(text, encoding="utf-8")

        def request(message, thread_id, meeting_id, recording, attempt):
            req = self.server.ChatRequest(agent="idle", message=message, thread_id=thread_id,
                                          meeting_id=meeting_id, recording=recording,
                                          extraction_attempt=attempt)
            try:
                return self.server.chat(req)["idle"]
            except self.server.HTTPException as error:
                raise ExtractionError(error.detail["idle_error"]) from None

        extract_meeting(folder, request)
        output = folder / "details.json"
        self.assertTrue(output.exists(), "No valid result after three attempts")
        result = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["meeting_id"], folder.name)
        self.assertEqual(result["schema_version"], 2)
        print("Verified synthetic records:", [
            (r["category"], r["title"], [e["line"] for e in r["evidence"]]) for r in result["updates"]
        ])
        return result["updates"]

    def test_near_limit(self):
        opening = "09:00:00 AM We could submit the Orion report on Monday. This is only a proposal.\n"
        middle = "09:30:00 AM A primary key uniquely identifies each row in a database table.\n"
        closing = "09:59:00 AM Correction, the Orion report is due Friday at 5 pm. That is confirmed.\n"
        filler = "09:01:00 AM Um, just a moment while we wait. Thanks.\n"
        tokenizer = self.main.idle_tokenizer()
        def count(text):
            return len(tokenizer.encode(text, add_special_tokens=False))
        smalltalk = [
            "Okay, thanks for waiting. Can you hear me at the back? Yes, okay, I see the thumbs up now.",
            "Let me move this over a little and take a sip of water. Here we go. All right, thanks.",
            "Oh, hello again. Nice to see you. How was the walk over here this morning? Pretty good, thanks.",
            "Just a second while I get comfortable. Sorry, I dropped my pen under the chair. There it is.",
            "It was a bit cloudy on the way over, I thought. Oh well, anyway, how is everyone doing?",
            "I'm just going to pause for a moment while people settle in. Welcome back, good to see you all.",
        ]
        rng = random.Random(4)
        chatter = [f"09:{i // 2:02d}:{i % 2 * 30:02d} AM " + " ".join(rng.sample(smalltalk, 4)) + "\n"
                   for i in range(120)]
        n = 0
        size = count(opening + middle + closing)
        while size + count(chatter[n]) <= 11000:
            size += count(chatter[n])
            n += 1
        text = opening + "".join(chatter[:n // 2]) + middle + "".join(chatter[n // 2:n])
        while size + count(filler) <= 11000:
            text += filler
            size += count(filler)
        text += closing
        print("Saved transcript tokens:", count(text), flush=True)
        self.assertTrue(10950 <= count(text) <= 11000)
        records = self.extract(text)
        deadline, = [u for u in records if u["category"] == "important_dates"]
        self.assertIn("Friday", deadline["content"])
        self.assertRegex(deadline["content"], r"5(:00)?\s*[pP]\.?[mM]")
        self.assertEqual(deadline["state"], "confirmed")
        self.assertTrue({(1, "proposal"), (len(text.splitlines()), "correction")} <=
                        {(e["line"], e["role"]) for e in deadline["evidence"]})
        self.assertTrue(any(u["category"] == "concepts" and "primary key" in u["content"].lower()
                            and any(e["line"] == n // 2 + 2 for e in u["evidence"]) for u in records))

    def test_quiz(self):
        records = self.extract("09:01:00 AM The online quiz opens at 9 am.\n"
                               "09:42:30 AM The online quiz opens next Monday. Late submissions will be accepted.\n")
        quiz, = [u for u in records if u.get("suggested_follow_ups")]
        self.assertEqual(quiz["category"], "important_dates")
        self.assertIn("quiz", quiz["content"].lower())
        fields = [q["field"] for q in quiz["suggested_follow_ups"]]
        self.assertNotIn("opening_time", fields)
        self.assertIn("deadline", fields)
        self.assertIn("closing_time", fields)

    def test_conflicting_dates(self):
        records = self.extract("09:00:00 AM The coordinator says the deadline is Thursday.\n"
                               "09:01:00 AM The course website says the deadline is Wednesday.\n"
                               "09:02:00 AM We have conflicting dates and no decision yet.\n")
        disputed, = [r for r in records if r["state"] == "disputed"]
        self.assertTrue({1, 2} <= {e["line"] for e in disputed["evidence"]})

    def test_later_suggestion_does_not_replace_confirmed_date(self):
        records = self.extract("09:00:00 AM The confirmed essay deadline is Monday at 4 pm.\n"
                               "09:10:00 AM Could we move it to Friday instead? Just a suggestion.\n")
        deadline, = [r for r in records if r["category"] == "important_dates" and r["state"] == "confirmed"]
        self.assertIn("Monday", deadline["date_text"])
        self.assertNotIn("Friday", deadline["date_text"])

    def test_lecture_preserves_worked_example(self):
        records = self.extract("09:05:00 AM What is speed?\n"
                               "09:11:00 AM Speed is distance divided by time.\n"
                               "09:12:00 AM For example, 60 kilometres in 2 hours gives 30 kilometres per hour.\n")
        concepts = [r for r in records if r["category"] == "concepts"]
        self.assertTrue(concepts)
        self.assertTrue(all("suggested_follow_ups" not in r for r in concepts))
        content = " ".join(r["content"] for r in records)
        for term in ("60", "2", "30"):
            self.assertIn(term, content)
