"""Build the site into dist/ from the files in offers/, reports/ and country-lists/.

usage: python build.py

When gone.json from gone.py is here, offers whose official page is gone are closed.
"""
import csv
import datetime as dt
import functools
import hashlib
import io
import json
import re
import shutil
import sys
import unicodedata
from collections import Counter
from html import escape
from pathlib import Path
from string import Template

import gone
from check import ROOT, load_all, load_countries, load_well_known

REPO = "https://github.com/brishabkc24/devperks-map"
SITE = "https://brishabkc24.github.io/devperks-map/"
STALE_DAYS = 90
FIRST_ROWS = 50  # app.js shows as many, and as many again for each "Show more"
STATES = ("open", "closed", "not-real")
CATEGORY_LABELS = {
    "ai": "AI apps and coding", "ai-api": "AI models and APIs", "cloud": "Cloud", "hosting": "Hosting",
    "database": "Databases", "backend": "Backend services", "apis": "Maps and data APIs",
    "email": "Email and messaging", "security": "Security and sign-in",
    "monitoring": "Monitoring and analytics", "testing": "Testing and code quality",
    "devops": "Code hosting and CI", "tools": "Developer tools", "teamwork": "Teamwork",
    "design": "Design", "learning": "Learning", "domains": "Domains",
}
KIND_LABELS = {"free-plan": "Free plan", "credit": "Credit", "trial": "Long trial", "program": "Program"}
STATUS_LABELS = {"open": "Open", "closed": "Closed", "not-real": "Not real"}
CARD_LABELS = {"yes": "Needed", "no": "Not needed", "unknown": "Not stated"}
WHO_LABELS = {
    "everyone": "Everyone", "students": "Students", "teachers": "Teachers", "researchers": "Researchers",
    "maintainers": "Maintainers", "startups": "Startups", "nonprofits": "Nonprofits",
}
# Countries whose English name takes "the" in a sentence, besides the endings in in_country().
THE_COUNTRIES = {"Bahamas", "British Indian Ocean Territory", "Caribbean Netherlands", "Comoros", "Gambia", "Isle of Man", "Maldives", "Netherlands", "Philippines"}
TRAINS_LABELS = {"yes": "Yes, on this plan", "no": "No", "unknown": "Not stated"}


def state_of(offer, today):
    """An open offer closes by itself once its last day has passed or its official page is gone."""
    if offer["status"] == "open" and (offer.get("ends", "9999-12-31") < today.isoformat() or "gone_since" in offer):
        return "closed"
    return offer["status"]


def mark_gone(offers, seen):
    """Note on each open offer since when its official page is gone."""
    gone_pages = gone.confirmed(seen)
    for offer in offers.values():
        if offer["status"] == "open" and offer["source"] in gone_pages:
            offer["gone_since"] = gone_pages[offer["source"]]


def offers_csv(offers, today):
    """One row per offer, with the same effective state as the JSON export."""
    columns = ("slug", "name", "provider", "category", "kind", "state", "what",
               "duration", "who", "card", "source", "last_checked")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for slug, offer in offers.items():
        writer.writerow({**offer, "slug": slug, "state": state_of(offer, today),
                         "who": " ".join(offer["who"])})
    return output.getvalue()


def tally(reports):
    """{"NP": [yes, no]} for one offer."""
    counts = {}
    for report in reports:
        counts.setdefault(report["country"], [0, 0])[report["works"] == "no"] += 1
    return counts


def scope_of(offer, lists):
    """Return (codes, shared list). codes is "all", None when unknown, or a list."""
    official = offer["official_countries"]
    if isinstance(official, list):
        return official, None
    if official in lists:
        return lists[official]["countries"], lists[official]
    return ("all" if official == "all" else None), None


def country_status(offer, code, lists):
    """What the company says: yes, no, unlisted (it names other countries it leaves out) or unknown."""
    codes, _ = scope_of(offer, lists)
    excluded = offer.get("excluded_countries", [])
    if code in excluded:
        return "no"
    if codes:
        return "yes" if codes == "all" or code in codes else "no"
    return "unlisted" if excluded else "unknown"


def country_file(name):
    """Côte d’Ivoire -> cote-divoire.html"""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-") + ".html"


def in_country(name):
    the = name in THE_COUNTRIES or name.startswith("United ") or (
        name.endswith((" Islands", " Republic", " Territories")) and not name.startswith(("South Georgia", "Heard")))
    return f"the {name}" if the else name


def scope_text(offer, lists, countries):
    codes, _ = scope_of(offer, lists)
    excluded = offer.get("excluded_countries", [])
    if codes == "all":
        return "Worldwide, with exceptions" if excluded else "Worldwide"
    if codes:
        return f"{countries[codes[0]]} only" if len(codes) == 1 else f"{len(codes)} countries"
    return f"Not in {len(excluded)} countries" if len(excluded) > 1 else (
        f"Not in {countries[excluded[0]]}" if excluded else "Not stated")


def options(labels):
    return "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in labels.items())


def tag(state):
    return "" if state == "open" else f'<span class="tag tag-{state}">{STATUS_LABELS[state]}</span>'


def report_buttons(state):
    if state != "open":
        return ""
    return ('<button type="button" class="btn" data-report="yes">Works for me</button>'
            '<button type="button" class="btn" data-report="no">Didn’t work</button>')


def who_text(offer):
    return ", ".join(WHO_LABELS[w] for w in offer["who"])


def in_list_order(offers, today, well_known=()):
    """Open offers first, and the well-known ones before the rest of them, which go by type and name."""
    categories = list(CATEGORY_LABELS)
    place = {slug: number for number, slug in enumerate(well_known)}
    return sorted(offers, key=lambda s: (
        STATES.index(state_of(offers[s], today)), place.get(s, len(place)),
        categories.index(offers[s]["category"]), offers[s]["name"].lower()))


def list_entry(slug, offer, reports, lists, countries, today):
    """What app.js needs to search, filter and draw one offer. Empty values are left out."""
    codes, _ = scope_of(offer, lists)
    entry = {
        "slug": slug, "state": state_of(offer, today), "ends": offer.get("ends"), "checked": offer["last_checked"],
        # To filter by
        "category": offer["category"], "kind": offer["kind"], "who": offer["who"], "card": offer["card"],
        "only": ["*"] if codes == "all" else codes, "not": offer.get("excluded_countries"), "tally": tally(reports),
        # To show
        "name": offer["name"], "what": offer["what"], "conditions": offer["conditions"],
        "duration": offer["duration"], "who_text": who_text(offer), "card_text": CARD_LABELS[offer["card"]],
        "where": scope_text(offer, lists, countries), "source": offer["source"],
        # Also searched, besides the texts above
        "search": " ".join([offer["provider"], CATEGORY_LABELS[offer["category"]], KIND_LABELS[offer["kind"]]]),
    }
    return {key: value for key, value in entry.items() if value}


def row(slug, offer, lists, countries, today):
    """One of the first rows of the list. app.js draws the later ones as copies of these."""
    e = {k: escape(v) for k, v in offer.items() if isinstance(v, str)}
    state = state_of(offer, today)
    ends = f'<span class="ends">Claim by <time>{e["ends"]}</time></span>' if "ends" in offer and state == "open" else ""
    return f"""
<tr id="{slug}">
  <th scope="row">
    <a class="name" href="offer/{slug}.html">{e["name"]}</a> {tag(state)}
    <span class="what">{e["what"]}</span>
    <span class="catch">{e["conditions"]}</span>
  </th>
  <td data-label="How long">{e["duration"]}{ends}</td>
  <td data-label="For">{who_text(offer)}</td>
  <td data-label="Card">{CARD_LABELS[offer["card"]]}</td>
  <td data-label="Where" class="country">{escape(scope_text(offer, lists, countries))}</td>
  <td data-label="Last checked"><time>{e["last_checked"]}</time></td>
  <td class="actions"><a class="btn" href="{e["source"]}" rel="nofollow noopener" target="_blank">Official page</a>{report_buttons(state)}</td>
</tr>"""


def country_details(offer, lists, countries):
    codes, shared = scope_of(offer, lists)
    excluded = offer.get("excluded_countries", [])
    parts = []
    if codes == "all":
        parts.append(f"{scope_text(offer, lists, countries)}, according to the official page.")
    elif codes:
        names = ", ".join(sorted(escape(countries[c]) for c in codes))
        if len(codes) <= 8:
            parts.append(f"Only {names}.")
        else:
            parts.append(f"<details><summary>{len(codes)} countries and territories</summary><p>{names}</p></details>")
        if shared:
            parts.append(f'<span class="quiet">From <a href="{escape(shared["source"])}" rel="nofollow noopener">'
                         f'{escape(shared["name"])}</a>, read <time>{shared["last_checked"]}</time>.</span>')
    if excluded:
        parts.append("Not in " + ", ".join(escape(countries[c]) for c in excluded) + ".")
    return " ".join(parts) or "No official country list found."


def report_items(reports, countries):
    if not reports:
        return "<p>Nobody has reported this one yet. If you tried it, your country’s first report helps the next person.</p>"
    rows = []
    for r in sorted(reports, key=lambda r: r["date"], reverse=True):
        answer = "Works" if r["works"] == "yes" else "Did not work"
        user = escape(r["user"])
        rows.append(
            f'<li><span class="answer-{r["works"]}">{answer}</span> in {escape(countries[r["country"]])}: '
            f'{escape(r["note"])} <span class="quiet"><a href="https://github.com/{user}">{user}</a>, '
            f'<time>{r["date"]}</time></span></li>'
        )
    return f'<ul class="reports">{"".join(rows)}</ul>'


def offer_page(slug, offers, reports, lists, countries, today):
    offer = offers[slug]
    e = {k: escape(v) for k, v in offer.items() if isinstance(v, str)}
    state = state_of(offer, today)
    facts = [("How long", e["duration"]), ("Who can get it", who_text(offer)), ("Conditions", e["conditions"])]
    facts += [(label, e[key]) for key, label in (
        ("limits", "Limits"), ("how", "How to claim it"), ("after", "When it ends or runs out")) if key in e]
    facts.append(("Card", CARD_LABELS[offer["card"]]))
    if "trains_on_data" in offer:
        facts.append(("Your data used for training", TRAINS_LABELS[offer["trains_on_data"]]))
    if "ends" in offer:
        facts.append(("Last day to claim", f'<time>{e["ends"]}</time>'))
    facts.append(("Official countries", country_details(offer, lists, countries)))
    facts.append(("Last checked", f'<time>{e["last_checked"]}</time>'))
    rows = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in facts)
    told = "" if state != "open" and not reports else (
        f"<section><h2>Country reports</h2>{report_items(reports, countries)}</section>")
    siblings = [s for s in sorted(offers) if s != slug and offers[s]["provider"] == offer["provider"]]
    more = "" if not siblings else (
        f'<section><h2>More from {e["provider"]}</h2><ul class="plain">' + "".join(
            f'<li><a href="{s}.html">{escape(offers[s]["name"])}</a> {tag(state_of(offers[s], today))}</li>'
            for s in siblings) + "</ul></section>")
    closed = "" if "gone_since" not in offer else (
        f'<p class="closed-note">Its official page has been gone since <time>{e["gone_since"]}</time>, so this offer counts as closed. '
        f'If the page only moved, <a href="{REPO}/edit/main/offers/{slug}.yml">add its new address</a>.</p>')
    return f"""
<article class="offer" data-slug="{slug}">
  <p class="back"><a href="../?type={offer["category"]}">{CATEGORY_LABELS[offer["category"]]}</a></p>
  <h1><span class="name">{e["name"]}</span> {tag(state)}</h1>
  <p class="lead">{e["what"]}</p>{closed}
  <p class="actions"><a class="btn btn-primary" href="{e["source"]}" rel="nofollow noopener">Official page</a>{report_buttons(state)}</p>
  <dl>{rows}</dl>
  {told}
  {more}
  <p class="quiet">Something out of date? <a href="{REPO}/edit/main/offers/{slug}.yml">Correct or recheck this offer</a>.</p>
</article>"""


def country_table(slugs, offers):
    rows = []
    for slug in slugs:
        offer = offers[slug]
        ends = f'<span class="ends">Claim by <time>{offer["ends"]}</time></span>' if "ends" in offer else ""
        rows.append(
            f'<tr><th scope="row"><a class="name" href="../offer/{slug}.html">{escape(offer["name"])}</a>'
            f'<span class="what">{escape(offer["what"])}</span></th>'
            f'<td data-label="How long">{escape(offer["duration"])}{ends}</td>'
            f'<td data-label="For">{who_text(offer)}</td>'
            f'<td data-label="Card">{CARD_LABELS[offer["card"]]}</td></tr>')
    return ('<table><thead><tr><th scope="col">Offer</th><th scope="col">How long</th><th scope="col">For</th>'
            f'<th scope="col">Card</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def country_page(code, offers, reports, lists, countries, today):
    """Return (body, number of open offers that officially include the country)."""
    place = escape(in_country(countries[code]))
    found = {"yes": [], "unlisted": [], "no": [], "unknown": []}
    order = list(CATEGORY_LABELS)
    for slug in sorted(offers, key=lambda s: (order.index(offers[s]["category"]), offers[s]["name"].lower())):
        if state_of(offers[slug], today) == "open":
            found[country_status(offers[slug], code, lists)].append(slug)
    told = "".join(
        f'<h3><a href="../offer/{slug}.html">{escape(offers[slug]["name"])}</a></h3>{report_items(mine, countries)}'
        for slug in sorted(reports) if (mine := [r for r in reports[slug] if r["country"] == code]))
    parts = [f"<section><h2>Reports from {place}</h2>" + (
        told or "<p>Nobody has reported a plan from here yet. If you tried one, open its page and press "
                "Works for me or Didn’t work.</p>") + "</section>"]
    if found["yes"]:
        parts.append(f"<section><h2>Officially available in {place}</h2>"
                     f"<p>The company lists the country, or says the offer is worldwide.</p>{country_table(found['yes'], offers)}</section>")
    if found["unlisted"]:
        parts.append(f"<section><h2>No ban listed for {place}</h2>"
                     f"<p>The company names the countries it leaves out, and this isn’t one of them.</p>{country_table(found['unlisted'], offers)}</section>")
    if found["no"]:
        links = "".join(f'<li><a href="../offer/{s}.html">{escape(offers[s]["name"])}</a></li>' for s in found["no"])
        parts.append(f'<section><h2>Not offered in {place}</h2><ul class="plain columns">{links}</ul></section>')
    body = f"""
<article class="offer">
  <p class="back"><a href="./">All countries</a></p>
  <h1>Free developer offers in {place}</h1>
  <p class="lead">Officially available: {len(found["yes"]):,}. No ban listed: {len(found["unlisted"]):,}. Not offered: {len(found["no"]):,}. For the other {len(found["unknown"]):,} open offers, the company doesn’t say.</p>
  <p class="actions"><a class="btn btn-primary" href="../?country={code}">Search all offers for this country</a><a class="btn" href="{REPO}/blob/main/CONTRIBUTING.md#report-your-country">How to send a report</a></p>
  {"".join(parts)}
</article>"""
    return body, len(found["yes"])


def country_index(counts, countries):
    links = "".join(f'<li><a href="{country_file(countries[c])}">{escape(countries[c])}</a> <span class="n">{counts[c]:,}</span></li>'
                    for c in sorted(countries, key=lambda c: country_file(countries[c])))
    return f"""
<article class="offer">
  <h1>Free developer offers by country</h1>
  <p class="lead">The number is how many open offers officially include the country.</p>
  <section><ul class="plain columns">{links}</ul></section>
</article>"""


def all_offers(offers, today):
    """Every open offer by name, for browsers without JavaScript and for search engines."""
    parts = []
    for category, label in CATEGORY_LABELS.items():
        names = {s: o["name"] for s, o in offers.items() if o["category"] == category and state_of(o, today) == "open"}
        if names:
            links = "".join(f'<li><a href="offer/{s}.html">{escape(names[s])}</a></li>'
                            for s in sorted(names, key=lambda s: names[s].lower()))
            parts.append(f'<section><h2>{label}</h2><ul class="plain columns">{links}</ul></section>')
    return f"""
<article class="offer">
  <h1>All free developer offers</h1>
  <p class="lead">Every open offer by type and name. To filter by country, card or audience, <a href="./">search the list</a>.</p>
  {"".join(parts)}
</article>"""


def read_site(name):
    return Template((ROOT / "site" / name).read_text("utf-8"))


@functools.cache
def version():
    """Changes with the style and the script, so that no browser mixes an old one with a new page."""
    return hashlib.sha256(b"".join((ROOT / "site" / name).read_bytes() for name in ("style.css", "app.js"))).hexdigest()[:8]


def page(main, title, description, path, countries, today):
    return read_site("page.html").substitute(
        main=main, title=escape(title), description=escape(description), url=SITE + path, site=SITE,
        root="../" if "/" in path else "", repo=REPO, stale_days=STALE_DAYS, built=today.isoformat(),
        version=version(), countries=options(countries),
    )


def render_index(offers, order, lists, countries, today):
    states = Counter(state_of(o, today) for o in offers.values())
    rows = "".join(row(s, offers[s], lists, countries, today) for s in order[:FIRST_ROWS])
    used = {o["category"] for o in offers.values()}
    main = read_site("index.html").substitute(
        rows=rows, countries=options(countries), kinds=options(KIND_LABELS), audiences=options(WHO_LABELS),
        categories=options({k: v for k, v in CATEGORY_LABELS.items() if k in used}),
        open_count=f"{states['open']:,}", gone_count=states["closed"] + states["not-real"],
    )
    return page(main, "devperks-map: free developer and AI offers by country",
                "Free plans, credits, student and open-source offers for developers, with the countries where "
                "they work and a last-checked date on every one.", "", countries, today)


def main():
    offers, reports, lists, problems = load_all()
    if problems:
        print("\n".join(problems))
        print("\nNot built: fix these first")
        return 1
    today = dt.datetime.now(dt.timezone.utc).date()
    seen_file = ROOT / "gone.json"
    seen = json.loads(seen_file.read_text("utf-8")) if seen_file.exists() else {}
    mark_gone(offers, seen)
    countries = load_countries()
    dist = ROOT / "dist"
    for folder in ("offer", "country"):
        shutil.rmtree(dist / folder, ignore_errors=True)
        (dist / folder).mkdir(parents=True)

    def write(path, text):
        (dist / path).write_text(text, "utf-8", newline="\n")

    order = in_list_order(offers, today, load_well_known())
    write("index.html", render_index(offers, order, lists, countries, today))
    write("list.json", json.dumps([list_entry(s, offers[s], reports.get(s, []), lists, countries, today) for s in order],
                                  ensure_ascii=False, separators=(",", ":")))
    write("all.html", page(all_offers(offers, today), "All free developer offers by type",
                           "Every open free plan, credit and program for developers on one page, by type and name.",
                           "all.html", countries, today))
    for slug, offer in offers.items():
        path = f"offer/{slug}.html"
        body = offer_page(slug, offers, reports.get(slug, []), lists, countries, today)
        write(path, page(body, f'{offer["name"]}: card, limits and countries', offer["what"], path, countries, today))
    counts = {}
    for code, name in countries.items():
        path = f"country/{country_file(name)}"
        body, counts[code] = country_page(code, offers, reports, lists, countries, today)
        write(path, page(body, f"Free developer offers in {in_country(name)}",
                         f"Free plans, credits and student offers for developers in {in_country(name)}, with card rules, "
                         "official sources and a last-checked date.", path, countries, today))
    write("country/index.html", page(country_index(counts, countries), "Free developer offers by country",
                                     "Pick a country to see which free developer offers officially include it.",
                                     "country/", countries, today))
    write("404.html", page(f'<article class="offer"><h1>Page not found</h1><p><a href="{SITE}">See all offers</a></p></article>',
                           "Page not found", "This page does not exist.", "", countries, today)
          .replace("<head>", f'<head>\n<base href="{SITE}">'))
    write("offers.csv", "\ufeff" + offers_csv(offers, today))
    write("offers.json", json.dumps({
        "built": today.isoformat(), "offers": {s: {**o, "state": state_of(o, today)} for s, o in offers.items()},
        "reports": reports, "country_lists": lists}, ensure_ascii=False))
    # The next nightly check picks this up from the site.
    write("gone.json", json.dumps(seen))
    urls = "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in [
        "", "all.html", "country/", *(f"country/{country_file(n)}" for n in countries.values()), *(f"offer/{s}.html" for s in offers)])
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    for asset in (ROOT / "site").iterdir():
        if asset.suffix != ".html":
            shutil.copyfile(asset, dist / asset.name)
    print(f"Built dist/ with {len(offers)} offers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
