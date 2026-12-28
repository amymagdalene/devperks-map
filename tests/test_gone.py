import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import gone

URL = "https://example.com/free"
OFFER = {"status": "open", "source": URL}


class GoneTests(unittest.TestCase):
    def nights(self, *answers):
        seen = {}
        for day, state in enumerate(answers, 1):
            seen = gone.update(seen, {URL: state}, f"2027-01-{day:02}")
        return gone.confirmed(seen)

    def test_one_night_is_not_enough(self):
        self.assertEqual(self.nights("dead"), {})
        self.assertEqual(self.nights("dead", "ok", "dead"), {})

    def test_two_nights_count_from_the_first(self):
        self.assertEqual(self.nights("ok", "dead", "dead"), {URL: "2027-01-02"})

    def test_an_unclear_answer_changes_nothing(self):
        self.assertEqual(self.nights("dead", "unsure"), {})
        self.assertEqual(self.nights("dead", "unsure", "dead"), {URL: "2027-01-01"})
        self.assertEqual(self.nights("dead", "dead", "unsure"), {URL: "2027-01-01"})

    def test_a_page_that_returns_is_no_longer_gone(self):
        self.assertEqual(self.nights("dead", "dead", "ok"), {})

    def test_two_runs_on_one_day_count_once(self):
        seen = gone.update({}, {URL: "dead"}, "2027-01-01")
        self.assertEqual(gone.confirmed(gone.update(seen, {URL: "dead"}, "2027-01-01")), {})

    def run_main(self, answers, before):
        offers = {url: {**OFFER, "source": url} for url in answers}
        path = Path(tempfile.mkdtemp()) / "gone.json"
        path.write_text(json.dumps(before), "utf-8")
        with patch("gone.load_all", return_value=(offers, {}, {}, [])), \
                patch("gone.links.look", side_effect=lambda url: (answers[url], "")), \
                patch("sys.stdout", new=io.StringIO()) as out:
            gone.main(path)
        return json.loads(path.read_text("utf-8")), out.getvalue()

    def test_main_updates_the_file(self):
        before = {URL: ["2026-12-01", "2026-12-01"], "https://old.example/": ["2026-12-01", "2026-12-02"]}
        seen, _ = self.run_main({URL: "dead", "https://b.example/": "ok"}, before)
        self.assertEqual(list(seen), [URL])
        self.assertEqual(seen[URL][0], "2026-12-01")
        self.assertIn(URL, gone.confirmed(seen))

    def test_many_pages_vanishing_at_once_is_ignored(self):
        before = {URL: ["2026-12-01", "2026-12-01"]}
        answers = {f"https://example.com/{n}": "dead" for n in range(gone.MAX_NEW + 1)}
        seen, printed = self.run_main(answers, before)
        self.assertEqual(seen, before)
        self.assertIn("ignored", printed)


class ClosingTests(unittest.TestCase):
    TODAY = dt.date(2027, 1, 5)

    def test_only_open_offers_on_a_gone_page_close(self):
        offers = {"a": dict(OFFER), "b": {**OFFER, "source": "https://b.example/"}, "c": {**OFFER, "status": "not-real"}}
        build.mark_gone(offers, {URL: ["2027-01-01", "2027-01-02"], "https://b.example/": ["2027-01-02", "2027-01-02"]})
        self.assertEqual({k: build.state_of(o, self.TODAY) for k, o in offers.items()},
                         {"a": "closed", "b": "open", "c": "not-real"})
        self.assertEqual(offers["a"]["gone_since"], "2027-01-01")
