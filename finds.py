"""Collect possible new offers for a person to check.

usage: python finds.py OLD NEW      (OLD is the issue text now, NEW gets the new one)

It compares public lists with how they looked four weeks ago, and picks news
titles that mention something free. Nothing is added to the site: a script
cannot tell a real offer from an ad, or read the country and card rules. A find
stays listed for 30 days, or until its offer is added.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from xml.etree import ElementTree

import ticklist
from check import load_all
from links import HEADERS

KEEP_DAYS = 30
LOOK_BACK_DAYS = 28
MAX_LINES = 100
LISTS = {
    "free-for-dev": "ripienaar/free-for-dev",
    "discount-for-student-dev": "AchoArnold/discount-for-student-dev",
}
FEEDS = {
    "AWS": "https://aws.amazon.com/about-aws/whats-new/recent/feed/",
    "Cloudflare": "https://developers.cloudflare.com/changelog/rss/index.xml",
    "GitHub": "https://github.blog/changelog/feed/",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "Google Cloud": "https://cloudblog.withgoogle.com/rss/",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "JetBrains": "https://blog.jetbrains.com/feed/",
    "Neon": "https://neon.com/blog/rss.xml",
    "OpenAI": "https://openai.com/news/rss.xml",
    "Supabase": "https://supabase.com/rss.xml",
    "Vercel": "https://vercel.com/atom",
}
HACKER_NEWS = ("free tier", "free plan", "free credits", "free for students", "free for open source")
FREE = re.compile(
    r"\bfree (?:tier|plan|credits?|trial|access)\b|\bfor free\b|\bfree of charge\b"
    r"|\bfree for (?:students?|teachers?|educators?|open[- ]source|startups?|developers?|everyone|all)\b"
    r"|\bstudents?\b.{0,40}\bfree\b|\bfree\b.{0,40}\bstudents?\b", re.I)
# One bullet of a list: its first link, then the rest of the line.
BULLET = re.compile(r"^\s*[*+-]\s+\[([^\]\n]+)\]\((https?://[^)\s]+)\)(.*)$", re.M)
FIND = re.compile(r"\[.+\]\((https?://[^)\s]+)\), from (.+)")
# Companies with many products, and hosts where every customer has a subdomain.
MANY_PRODUCTS = {"google.com", "microsoft.com", "amazon.com", "github.com", "gitlab.com", "notion.site"}
HOSTS = {"github.io", "gitlab.io", "vercel.app", "netlify.app", "pages.dev", "workers.dev", "web.app", "fly.dev"}


def fetch(url, token=None):
    headers = {**HEADERS, **({"Authorization": f"Bearer {token}"} if token else {})}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        return response.read()


def site(url):
    """The part of an address that stands for one company or product."""
    parts = urlsplit(url.lower())
    host = (parts.hostname or "").removeprefix("www.")
    labels = host.split(".")
    base = ".".join(labels[-2:])
    if base in MANY_PRODUCTS:
        return host + parts.path.rstrip("/")
    if base in HOSTS or (len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in ("co", "com", "org", "net", "ac", "edu")):
        return ".".join(labels[-3:])
    return base


def plain(name):
    return re.sub(r"\W+", "", name.lower())


def known(offers):
    """Test whether we already have an offer by its address or its name."""
    sites = {site(offer["source"]) for offer in offers.values()}
    names = {plain(offer[key]) for offer in offers.values() for key in ("name", "provider")}
    return lambda name, url: site(url) in sites or plain(name) in names


def added(old, new):
    """(name, url) for each list entry whose site was not on the old version."""
    before = {site(url) for _, url, _ in BULLET.findall(old)}
    return [(name, url) for name, url, rest in BULLET.findall(new)
            if site(url) not in before and "[DISCOUNT]" not in rest]


def from_list(repo, since):
    query = urlencode({"path": "README.md", "until": f"{since}T00:00:00Z", "per_page": 1})
    commits = json.loads(fetch(f"https://api.github.com/repos/{repo}/commits?{query}", os.environ.get("GH_TOKEN")))
    old, new = (fetch(f"https://raw.githubusercontent.com/{repo}/{ref}/README.md").decode("utf-8")
                for ref in (commits[0]["sha"], "HEAD"))
    return added(old, new)


def day_of(text):
    """2026-12-28 from the date of an RSS or Atom entry, or "" when it has none."""
    for parse in (dt.datetime.fromisoformat, parsedate_to_datetime):
        try:
            return parse(text.strip()).date().isoformat()
        except ValueError:
            pass
    return ""


def entries(xml):
    """(title, url, day) for each entry of an RSS or Atom feed."""
    found = []
    for item in ElementTree.fromstring(xml).iter():
        if item.tag.rpartition("}")[2] not in ("item", "entry"):
            continue
        parts = {}
        for child in item:
            parts.setdefault(child.tag.rpartition("}")[2], child.get("href") or "".join(child.itertext()))
        day = day_of(parts.get("pubDate") or parts.get("published") or parts.get("updated") or "")
        found.append((parts.get("title", ""), parts.get("link", "").strip(), day))
    return found


def from_feed(url, since):
    return [(title, link) for title, link, day in entries(fetch(url)) if day >= since and FREE.search(title)]


def from_hacker_news(since):
    start = int(dt.datetime.fromisoformat(f"{since}T00:00:00+00:00").timestamp())
    found = {}
    for words in HACKER_NEWS:
        query = urlencode({"tags": "story", "query": f'"{words}"', "numericFilters": f"created_at_i>{start}", "hitsPerPage": 50})
        for story in json.loads(fetch(f"https://hn.algolia.com/api/v1/search_by_date?{query}"))["hits"]:
            if story.get("url") and FREE.search(story["title"]):
                found[story["url"]] = story["title"]
    return [(title, url) for url, title in found.items()]


def collect(since):
    """({source: [(name, url)]}, [sources that did not answer])."""
    jobs = {name: (from_list, repo) for name, repo in LISTS.items()}
    jobs |= {name: (from_feed, url) for name, url in FEEDS.items()}
    jobs["Hacker News"] = (from_hacker_news,)
    results, failed = {}, []
    with ThreadPoolExecutor(8) as pool:
        waiting = {name: pool.submit(job, *args, since) for name, (job, *args) in jobs.items()}
    for name, future in waiting.items():
        try:
            results[name] = future.result()
        except Exception as error:  # One site being down must not cost the others.
            print(f"{name}: {type(error).__name__}: {error}")
            failed.append(name)
    return results, failed


def clean_url(url):
    """An address that is safe inside a Markdown link, or None for one to leave out."""
    parts = urlsplit(url)
    # Naming someone's issue or pull request here would leave a note on it.
    if parts.scheme not in ("http", "https") or not parts.hostname or (
            parts.hostname.endswith("github.com") and re.search(r"/(issues|pull|discussions|commit)/", parts.path)):
        return None
    return quote(url, safe=":/?&=%#+,;@!$~._-")


def merge(old, results, is_known, today):
    """{url: (text, ticked, day found)}: what was listed before, then what is new."""
    first_day = (dt.date.fromisoformat(today) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    kept = {}
    for text, (ticked, day) in old.items():
        if (match := FIND.fullmatch(text)) and day > first_day:
            name = text[1:text.rindex("](")]
            if match[2] not in LISTS or not is_known(name, match[1]):
                kept[match[1]] = (text, ticked, day)
    for source, finds in results.items():
        for name, address in finds:
            url = clean_url(address)
            if url and url not in kept and not (source in LISTS and is_known(name, url)):
                kept[url] = (f"[{ticklist.safe(name)}]({url}), from {source}", False, today)
    return kept


def render(kept, failed, today):
    """The issue text: newest finds first, ticked ones last."""
    def section(title, wanted):
        lines = sorted((item for item in kept.values() if wanted(FIND.fullmatch(item[0])[2])), key=lambda i: i[0].lower())
        lines.sort(key=lambda i: i[2], reverse=True)
        lines.sort(key=lambda i: i[1])
        shown = [ticklist.line(text, ticked, day) for text, ticked, day in lines[:MAX_LINES]]
        return ["", f"## {title}", "", *(shown or ["Nothing at the moment."])]

    return "\n".join([
        "A script found these. **Nobody has checked them yet**, so some are ads, copies or offers we already "
        "decided against. Look before you sign up anywhere.",
        "",
        "**Take one, or several:**",
        "",
        "1. Comment with its name, so two people don't do the same work.",
        "2. Read the company's own page. [What gets merged]"
        "(https://github.com/brishabkc24/devperks-map/blob/main/CONTRIBUTING.md#what-gets-merged) says what counts.",
        "3. Press **Add an offer** on [the site](https://brishabkc24.github.io/devperks-map/). "
        "Leave out `Fixes #` in the pull request, because this issue stays open.",
        "",
        "If one doesn't fit, say so in a comment and its line gets ticked.",
        *section("New on public lists", lambda source: source in LISTS),
        *section("In the news", lambda source: source not in LISTS),
        "",
        f"Updated every day, last on {today}. A line stays for {KEEP_DAYS} days or until its offer is added. The lists are "
        + " and ".join(f"[{name}](https://github.com/{repo})" for name, repo in LISTS.items()) + "."
        + (f" No answer today from {', '.join(failed)}." if failed else ""),
    ]) + "\n"


def main(old_file, new_file):
    today = dt.datetime.now(dt.timezone.utc).date()
    results, failed = collect((today - dt.timedelta(days=LOOK_BACK_DAYS)).isoformat())
    if not results:
        return 1
    old = ticklist.read(Path(old_file).read_text("utf-8"))
    kept = merge(old, results, known(load_all()[0]), today.isoformat())
    Path(new_file).write_text(render(kept, failed, today.isoformat()), "utf-8")
    print(f"{len(kept)} possible offers, {len(failed)} sources without an answer")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
