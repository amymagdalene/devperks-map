"""Keep track of official pages that are gone, so build.py can close their offers.

usage: python gone.py FILE      (FILE has the result of earlier nights and is updated)

One bad answer proves little, so a page only counts as gone once it was missing
on two different days and did not open in between. It counts as back as soon as
it opens again.
"""
import datetime as dt
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import links
from check import load_all

# More than this many pages vanishing in one night means the check itself is at fault.
MAX_NEW = 30


def update(seen, states, today):
    """seen and the result are {url: [first day missing, last day missing]}."""
    result = {}
    for url, state in states.items():
        if state == "dead":
            result[url] = [seen.get(url, [today])[0], today]
        elif state == "unsure" and url in seen:
            result[url] = seen[url]
    return result


def confirmed(seen):
    """{url: first day missing} for the pages missing on two different days."""
    return {url: first for url, (first, last) in seen.items() if last > first}


def main(path):
    path = Path(path)
    seen = json.loads(path.read_text("utf-8")) if path.exists() else {}
    offers, _, _, _ = load_all()
    urls = sorted({offer["source"] for offer in offers.values() if offer["status"] == "open"})
    with ThreadPoolExecutor(64) as pool:
        states = dict(zip(urls, (state for state, _ in pool.map(links.look, urls))))
    # A second try, one at a time, for the few that look dead.
    dead = [url for url in urls if states[url] == "dead"]
    if len(dead) <= MAX_NEW + len(seen):
        states.update({url: links.look(url)[0] for url in dead})

    new = [url for url in urls if states[url] == "dead" and url not in seen]
    if len(new) > MAX_NEW:
        print(f"::warning::{len(new)} pages vanished at once, so this check was ignored")
        return
    seen = update(seen, states, dt.datetime.now(dt.timezone.utc).date().isoformat())
    path.write_text(json.dumps(seen, indent=1), "utf-8")
    print(f"{len(urls)} pages: {len(confirmed(seen))} gone, {len(new)} missing for the first time")
    for url, (first, last) in seen.items():
        print(f"- {url} missing since {first}, last looked {last}")


if __name__ == "__main__":
    main(sys.argv[1])
