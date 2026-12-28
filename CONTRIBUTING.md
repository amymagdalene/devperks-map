# Contributing

Reports, offers and country lists can all be done on github.com. GitHub makes the fork and the pull request for you. For code, see [Work on the code](#work-on-the-code).

## Report your country

Only report an offer you tried yourself. "Didn't work" is as useful as "Works".

1. Find the offer on the [site](https://brishabkc24.github.io/devperks-map/) and press **Works for me** or **Didn't work**.
2. Fill in the form. GitHub opens with the file ready.
3. Press **Commit changes**, then **Create pull request**.

The file is `reports/<offer>/<country code>-<your username>.yml`:

```yaml
works: yes
date: 2026-12-26
note: It asked for a student ID and was approved in two days
```

Say in the note what happened: what it asked for, how long approval took, or the error you got. Your username and country become public. Leave out emails, ID numbers and anything else private.

## Add an offer

Press **Add an offer** on the site, or create `offers/<name-of-the-offer>.yml`:

```yaml
name: Heroku for GitHub Students
provider: Heroku
category: hosting
kind: credit
status: open
what: $13 a month in platform credit
duration: 24 months
who: [students]
conditions: Age 18 or older with the GitHub Student Developer Pack.
card: yes
official_countries: unknown
source: https://www.heroku.com/github-students/
last_checked: 2026-12-26
```

| Field | Use |
|---|---|
| `category` | `ai` (apps and coding), `ai-api` (models and AI APIs), `cloud`, `hosting`, `database`, `backend` (storage, forms, CMS, payments, queues), `apis` (maps and data), `email` (email, SMS, push, chat), `security` (secrets, scanning, VPN, sign-in), `monitoring` (uptime, logs, errors, analytics), `testing` (tests and code quality), `devops` (code hosting, CI, packages), `tools` (editors and utilities), `teamwork` (planning, notes, chat), `design`, `learning` or `domains` |
| `kind` | `free-plan` (ongoing), `credit` (money or units to spend), `trial` (at least 30 days) or `program` (you apply or prove who you are) |
| `status` | `open`, `closed` or `not-real` |
| `who` | A list from `everyone`, `students`, `teachers`, `researchers`, `maintainers`, `startups`, `nonprofits` |
| `card` | `yes`, `no`, or `unknown` when the official page does not say |
| `official_countries` | `all`, `unknown`, a list such as `[NP, IN]`, or the name of a file in [`country-lists/`](country-lists) |
| `excluded_countries` | Optional. Countries the official page rules out. Visitors from other countries then see "No ban listed" |
| `limits` | Optional. Quotas, rate limits, seats, sleep rules |
| `how` | Optional. How to claim it, in a step or two |
| `after` | Optional. What happens at the end or over the limit |
| `trains_on_data` | Optional, for AI products. `yes`, `no` or `unknown` |
| `ends` | Optional. The last day to claim it |
| `source` | The company's own page, not a blog post or a referral link |
| `last_checked` | The day you read that page |

Country codes are in [`data/countries.json`](data/countries.json). If a value has a colon followed by a space, put it in double quotes.

No offer in mind? The issue "Possible new offers" lists finds that nobody has checked yet. Comment with the one you take, read the company's own page, and add it if it fits [what gets merged](#what-gets-merged).

## Add an official country list

When a company publishes the countries it serves, save the list once in `country-lists/` and point offers to it. Every visitor from those countries then sees "Officially yes".

```yaml
name: Gemini API available regions
source: https://ai.google.dev/gemini-api/docs/available-regions
last_checked: 2026-12-26
countries: [AF, AL, DZ]
```

## Recheck an offer

Offers not checked for 90 days appear under **Needs a recheck**. Read the official page, correct what changed and update `last_checked`.

## Work on the code

1. Pick an [open issue](https://github.com/brishabkc24/devperks-map/issues). If it is for one person, check that nobody has commented on it or opened a pull request for it.
2. Comment on it before you start, so two people don't do the same work. The first person to comment gets it.
3. Make the change, then run what the check on your pull request runs:

```
pip install -r requirements.txt
python -m unittest discover tests
python check.py
python build.py
```

4. Write `Fixes #` and the issue number in the pull request, unless the issue says it stays open for many people.

## What gets merged

- Offers a developer can use for free: a free plan, credit, or a free period of at least one month
- An official source for every offer
- No referral links, paid placements, shared accounts or ways around a company's rules
- No reports for offers you have not tried

A check runs on every pull request and says which line to fix.
