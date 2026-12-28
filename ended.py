"""List official pages that seem to say their offer has ended.

usage: python ended.py OLD NEW      (OLD is the issue text now, NEW gets the new one)

Wording can mislead, so nothing closes because of it. A person reads the page,
then corrects the offer or ticks the line. A ticked line stays quiet until the
page says something else.
"""
import datetime as dt
import html
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ticklist
from check import load_all
from links import HEADERS

SITE = "https://brishabkc24.github.io/devperks-map/"
MAX_BYTES = 600_000
SECONDS = 20
OFFER = (r"(?:offers?|promotions?|promo|program(?:me)?s?|campaigns?|deals?|scholarships?|sign-?ups?|submissions?|"
         r"free (?:plans?|tiers?|versions?|editions?|credits?|accounts?)|applications?|registrations?|enrol?lments?)")
ENDED = re.compile(
    rf"\b{OFFER}\b[^.!?\n]{{0,60}}\b(?:"
    r"(?:has|have) (?:now |already )?(?:ended|expired|closed)|"
    r"(?:is|are) (?:now |currently |already )?(?:closed|over|discontinued)|"
    r"(?:is|are) no longer (?:available|offered|open|active)|"
    r"(?:has|have) been (?:discontinued|retired|sunset|closed|suspended|paused))\b"
    r"|\bwill be (?:sunset|discontinued|retired|shut down)\b"
    r"|\b(?:is|are) (?:being sunset|shutting down)\b"
    r"|\bno longer (?:accept|accepting|offer|offering|provide|providing)\b[^.!?\n]{0,40}"
    r"\b(?:applications?|free|new (?:customers?|users?|sign-?ups?|members?))\b", re.I)
HIDDEN = re.compile(r"<(script|style|noscript|template|svg)\b.*?</\1\s*>|<!--.*?-->", re.I | re.S)
BLOCK = re.compile(r"</?(?:p|div|li|ul|ol|h[1-6]|br|td|th|tr|table|section|article|button|option|dt|dd)\b[^>]*>", re.I)


def sentence(page):
    """The first sentence on the page that says an offer ended, or None."""
    if not re.search(r"ended|expired|closed|over|discontinued|no longer|retired|sunset|suspended|paused|shut", page, re.I):
        return None
    text = re.sub(r"\s+", " ", HIDDEN.sub(" ", page))
    text = html.unescape(re.sub(r"<[^>]*>", "", BLOCK.sub("\n", text)))
    match = ENDED.search(text)
    if not match:
        return None
    start = max(text.rfind(mark, 0, match.start()) + len(mark) for mark in ("\n", ". ", "! ", "? "))
    end = min((i for i in (text.find(mark, match.end()) for mark in ("\n", ". ", "! ", "? ")) if i >= 0),
              default=len(text))
    return " ".join(text[start:end].split())


def read_page(url):
    """The page as text, or None when it did not open. links.py reports those."""
    stop = time.monotonic() + SECONDS
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=10) as response:
            data = b""
            while len(data) < MAX_BYTES and time.monotonic() < stop and (chunk := response.read(65536)):
                data += chunk
            return data.decode(response.headers.get_content_charset() or "utf-8", "replace")
    except Exception:  # Any fault on one of 1,900 sites must not stop the rest.
        return None


def look(url):
    page = read_page(url)
    return page is not None, page and sentence(page)


def render(offers, results, old, today):
    """The issue text, unticked lines first."""
    lines = []
    for slug, offer in offers.items():
        _, words = results.get(offer["source"], (False, None))
        if words:
            text = f'[{ticklist.safe(offer["name"])}]({SITE}offer/{slug}.html): “{ticklist.safe(words, 240)}”'
            lines.append((*old.get(text, (False, today)), text))
    lines.sort(key=lambda item: (item[0], item[2]))
    opened = sum(ok for ok, _ in results.values())
    return "\n".join([
        "The official pages of these offers have wording that suggests the offer has ended. "
        "A script found them, and wording can mislead, so nothing was changed.",
        "",
        "Open the official page and read it:",
        "",
        "- **It has ended:** set `status: closed` in the offer's file, or add its last day as `ends:`.",
        "- **It is still open:** comment here, and the line gets ticked. It stays quiet unless the page changes.",
        "",
        *(ticklist.line(text, ticked, day) for ticked, day, text in lines),
        "",
        f"Updated every week. Last run {today}: read {opened:,} of {len(results):,} pages.",
    ]) + "\n"


def main(old_file, new_file):
    offers = {slug: offer for slug, offer in load_all()[0].items() if offer["status"] == "open"}
    urls = sorted({offer["source"] for offer in offers.values()})
    with ThreadPoolExecutor(64) as pool:
        results = dict(zip(urls, pool.map(look, urls)))
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    old = ticklist.read(Path(old_file).read_text("utf-8"))
    Path(new_file).write_text(render(offers, results, old, today), "utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
