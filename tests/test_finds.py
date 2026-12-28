import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ended
import finds
import ticklist

TODAY = "2026-12-28"
OFFERS = {
    "sample": {"name": "Sample Free", "provider": "Someone", "source": "https://docs.sample.com/free"},
    "maps": {"name": "Google Maps", "provider": "Google", "source": "https://cloud.google.com/maps"},
}


class TicklistTests(unittest.TestCase):
    def test_ticks_survive_an_edit_on_github(self):
        body = "Intro\r\n" + ticklist.line("One", False, TODAY).replace("[ ]", "[x]") + "\r\n" + ticklist.line("Two", False, TODAY)
        self.assertEqual(ticklist.read(body), {"One": (True, TODAY), "Two": (False, TODAY)})

    def test_text_from_other_sites_stays_text(self):
        text = ticklist.safe("Hi @someone, see #12 [here](http://x.test) <b>now</b>\nnext")
        self.assertNotIn("@s", text)
        self.assertNotIn("#1", text)
        self.assertNotIn("\n", text)
        self.assertIn(r"\[here\]", text)
        self.assertIn(r"\<b\>", text)


class EndedTests(unittest.TestCase):
    def test_finds_the_sentence(self):
        for page, expected in {
            "<p>Hello. This promotion has ended. Bye.</p>": "This promotion has ended",
            "<h2>Applications are now closed</h2><p>More</p>": "Applications are now closed",
            "<div>Our free <b>plan</b> is no longer available.</div>": "Our free plan is no longer available.",
            "<p>The service will be sunset in April 2027</p>": "The service will be sunset in April 2027",
            "<p>We are no longer accepting new customers</p>": "We are no longer accepting new customers",
        }.items():
            with self.subTest(page=page):
                self.assertEqual(ended.sentence(page), expected)

    def test_leaves_other_wording_alone(self):
        for page in ("<p>Once your trial has ended you can upgrade.</p>", "<p>Idle apps shut down after 30 seconds.</p>",
                     "<script>'This promotion has ended.'</script>", "<!-- This promotion has ended -->",
                     "<p>See our offers</p><p>The door is closed</p>", "<p>We may discontinue the program at any time.</p>"):
            with self.subTest(page=page):
                self.assertIsNone(ended.sentence(page))

    def test_a_tick_holds_until_the_wording_changes(self):
        offers = {"a": {"name": "Sample", "source": "u"}}
        first = ended.render(offers, {"u": (True, "The offer has ended.")}, {}, TODAY)
        self.assertIn("- [ ] [Sample](", first)
        old = ticklist.read(first.replace("- [ ]", "- [x]"))
        self.assertIn("- [x] [Sample](", ended.render(offers, {"u": (True, "The offer has ended.")}, old, "2027-01-04"))
        self.assertIn("- [ ] [Sample](", ended.render(offers, {"u": (True, "Sign-ups are closed.")}, old, "2027-01-04"))


class FindsTests(unittest.TestCase):
    def setUp(self):
        self.known = finds.known(OFFERS)

    def merge(self, old, results, today=TODAY):
        return finds.merge(old, results, self.known, today)

    def test_only_new_list_entries_count(self):
        old = "* [One](https://one.com) - a\n"
        new = ("* [One](https://www.one.com/pricing) - moved\n  * [Two](https://two.com/free) - b\n"
               "* [Three](https://three.com) [DISCOUNT] - 20% off\nText with [a link](https://four.com)\n")
        self.assertEqual(finds.added(old, new), [("Two", "https://two.com/free")])

    def test_offers_we_have_are_known(self):
        self.assertTrue(self.known("Other name", "https://sample.com/"))
        self.assertTrue(self.known("sample FREE", "https://elsewhere.net/"))
        self.assertFalse(self.known("New", "https://new.com/"))

    def test_companies_with_many_products_and_shared_hosts(self):
        self.assertFalse(self.known("Google Run", "https://cloud.google.com/run"))
        self.assertTrue(self.known("Maps", "https://cloud.google.com/maps/"))
        self.assertNotEqual(finds.site("https://a.github.io"), finds.site("https://b.github.io"))
        self.assertEqual(finds.site("https://www.shop.co.uk/x"), "shop.co.uk")

    def test_reads_rss_and_atom(self):
        rss = "<rss><channel><item><title>A</title><link>https://a.test/</link><pubDate>Mon, 28 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>B</title><link href="https://b.test/"/>'
                "<updated>2026-12-27T10:00:00Z</updated></entry></feed>")
        self.assertEqual(finds.entries(rss), [("A", "https://a.test/", "2026-12-28")])
        self.assertEqual(finds.entries(atom), [("B", "https://b.test/", "2026-12-27")])

    def test_addresses_that_do_not_belong_in_the_issue(self):
        self.assertIsNone(finds.clean_url("javascript:alert(1)"))
        self.assertIsNone(finds.clean_url("https://github.com/a/b/issues/1"))
        self.assertEqual(finds.clean_url("https://a.test/x(y)"), "https://a.test/x%28y%29")

    def test_a_find_keeps_its_tick_and_day_until_it_is_added_or_old(self):
        results = {"free-for-dev": [("New", "https://new.com/"), ("Sample", "https://sample.com/")],
                   "Hacker News": [("Show: a [free] plan", "https://hn.test/a")]}
        first = self.merge({}, results)
        self.assertEqual(list(first), ["https://new.com/", "https://hn.test/a"])
        body = finds.render(first, [], TODAY)
        old = ticklist.read(body.replace("- [ ] [New]", "- [x] [New]"))
        self.assertEqual(len(old), 2)

        later = self.merge(old, results, "2027-01-10")
        self.assertEqual(later["https://new.com/"][1:], (True, TODAY))
        # The sources being down does not lose anything.
        self.assertEqual(self.merge(old, {}, "2027-01-10"), later)
        self.assertEqual(self.merge(old, {}, "2027-01-27"), {})
        self.known = finds.known({**OFFERS, "new": {"name": "N", "provider": "N", "source": "https://new.com/free"}})
        self.assertEqual(list(self.merge(old, results, "2027-01-10")), ["https://hn.test/a"])

    def test_the_issue_names_sources_that_did_not_answer(self):
        self.assertIn("No answer today from AWS.", finds.render({}, ["AWS"], TODAY))
