"""Deterministic validation and source attribution tests, independent of Ollama."""

from copy import deepcopy
import unittest

from apps.desktop.idle_contract import (
    ExtractionError, INDEXES, build_idle_input, normalize_result, source_lines, verify_result,
)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.lines = source_lines("11:59:59 PM Monday?\r\n11:59:59 PM Friday at 5.\n"
                                  "00:00:00 malformed\n12:00:00 AM Résumé\ncontinuation\n")
        self.record = {
            "category": "important_dates", "title": "Deadline", "content": "Friday at 5.",
            "state": "confirmed", "speaker": None, "owner": None, "date_text": "Friday at 5",
            "importance": 4, "relevance": 5, "confidence": 0.95, "uncertainty": None,
            "evidence": [{"line": 1, "quote": "Monday?", "role": "proposal"},
                         {"line": 2, "quote": "Friday at 5.", "role": "correction"}],
        }
        self.session = {"session_type": "lecture", "title": None, "summary": None}

    def result(self, *updates):
        return normalize_result({"session": self.session, "updates": list(updates)}, self.lines)

    def test_clocks_midnight_and_continuations(self):
        self.assertEqual(self.lines, [("11:59:59 PM", "Monday?"), ("11:59:59 PM", "Friday at 5."),
                                     (None, "00:00:00 malformed"), ("12:00:00 AM", "Résumé"),
                                     (None, "continuation")])
        result = self.result(self.record)
        verify_result(result, self.lines)
        self.assertEqual(result["updates"][0]["evidence"][1]["timestamp"], "11:59:59 PM")
        self.assertEqual(result["session_observations"]["important_dates"], ["r1"])
        self.assertNotIn("id", self.record)

    def test_all_categories_and_seven_indexes(self):
        categories = ["key_points", "important_dates", "action_items", "decisions", "references",
                      "concepts", "emphasis", "commitments", "research_opportunities"]
        result = self.result(*[dict(self.record, category=c) for c in categories])
        self.assertEqual(len(INDEXES), 7)
        for i, category in enumerate(categories, 1):
            if category in ("key_points", "emphasis"):
                self.assertNotIn(category, result["session_observations"])
            else:
                self.assertEqual(result["session_observations"][category], [f"r{i}"])
        self.assertEqual(self.result()["status"], "no_relevant_update")
        self.session["summary"] = "Unsupported summary"
        with self.assertRaises(ExtractionError):
            self.result()

    def test_bad_fields(self):
        with self.assertRaises(ExtractionError):
            self.result(self.record, self.record)
        for field, value in (("category", "unknown"), ("state", "maybe"), ("confidence", True),
                             ("confidence", float("inf")), ("confidence", float("nan")),
                             ("importance", False), ("importance", 0), ("relevance", "4"),
                             ("relevance", 6), ("title", "  "), ("id", "model-generated"),
                             ("evidence", []), ("speaker", 1)):
            with self.subTest(field=field, value=value), self.assertRaises(ExtractionError):
                self.result({**self.record, field: value})

    def test_bad_evidence(self):
        first, last = self.record["evidence"]
        for evidence in ([last], [first, dict(last, quote="Friday at 6.")],
                         [first, dict(last, line=1)], [first, dict(last, line=9)],
                         [first, dict(first, role="correction")], [dict(first, role="question")],
                         [dict(first, role="question"), dict(first, role="answer")]):
            with self.subTest(evidence=evidence), self.assertRaises(ExtractionError):
                self.result(dict(self.record, evidence=evidence))

    def test_disputes_require_both_accounts(self):
        claims = [dict(e, role="conflict") for e in self.record["evidence"]]
        self.result(dict(self.record, evidence=claims, state="disputed"))
        with self.assertRaises(ExtractionError):
            self.result(dict(self.record, evidence=claims[:1], state="disputed"))

    def test_retries_preserve_numbered_input(self):
        messages = [build_idle_input(self.lines, "m1", None, i) for i in (1, 2, 3)]
        self.assertEqual(len(set(messages)), 3)
        self.assertEqual(len({m.split("Final available transcript:")[1] for m in messages}), 1)

    def test_opening_time_question_uses_current_clock_only(self):
        lines = source_lines("Quiz opens next Monday at 9 am.\nCorrection, the time is undecided.\n")
        record = dict(self.record, suggested_follow_ups=[{"field": "opening_time", "question": "What time?"}],
                      evidence=[{"line": 1, "quote": lines[0][1], "role": "support"}])
        raw = {"session": self.session, "updates": [record]}
        with self.assertRaises(ExtractionError):
            normalize_result(raw, lines)
        record["evidence"].append({"line": 2, "quote": lines[1][1], "role": "correction"})
        normalize_result(raw, lines)

    def test_suggestions_are_optional_and_scoped(self):
        q = {"field": "submission_method", "question": "How do I submit?"}
        record = dict(self.record, suggested_follow_ups=[q])
        result = self.result(record)
        self.assertEqual(len(result["updates"]), 1)
        self.assertEqual(result["session_observations"], self.result(self.record)["session_observations"])
        for bad in (dict(record, category="concepts"), dict(record, state="cancelled"),
                    dict(record, suggested_follow_ups=[]), dict(record, suggested_follow_ups=[q, q]),
                    dict(record, suggested_follow_ups=[q, dict(q, field="access")]),
                    dict(record, suggested_follow_ups=[dict(q, field="study")])):
            with self.subTest(bad=bad), self.assertRaises(ExtractionError):
                self.result(bad)

    def test_desktop_rechecks_derived_fields(self):
        result = self.result(self.record)
        for path, value in ((["status"], "no_relevant_update"),
                            (["updates", 0, "id"], "r2"),
                            (["updates", 0, "evidence", 0, "timestamp"], "01:01:01 AM"),
                            (["session_observations", "decisions"], ["r1"]),
                            (["session_observations", "important_dates"], ["r3"])):
            bad = deepcopy(result)
            item = bad
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ExtractionError):
                verify_result(bad, self.lines)
