import unittest
from session_report import render, summarize


class ReportTests(unittest.TestCase):
    card = dict(track_id=0, sign="<b>", breached=True, ttc=0)

    def test_group_and_escape(self):
        page = render(summarize([self.card, dict(self.card, breached=False, ttc=None)]))
        self.assertIn("Breaches: 1 · Cards: 2", page)
        self.assertIn("Track 0 · &lt;b&gt;", page)
        self.assertIn("collision: 0 s", page)

    def test_untracked(self):
        self.assertEqual(len(summarize([dict(self.card, track_id=None)] * 2)), 2)
        self.assertIn("No cards", render(summarize([])))

    def test_invalid(self):
        for data in ({}, [None], [dict(self.card, breached="false")],
                     [dict(self.card, ttc=float("nan"))], [dict(self.card, ttc=-1)]):
            with self.assertRaises(ValueError):
                summarize(data)
