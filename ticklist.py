"""Shared by ended.py and finds.py: a GitHub issue whose ticks survive the next update."""
import re

LINE = re.compile(r"- \[([ xX])\] (.+), found (\d{4}-\d\d-\d\d)")


def read(body):
    """{text: (ticked, day found)} from the issue as it is now."""
    found = {}
    for line in body.splitlines():
        if match := LINE.fullmatch(line.strip()):
            found[match[2]] = (match[1] != " ", match[3])
    return found


def line(text, ticked, day):
    return f"- [{'x' if ticked else ' '}] {text}, found {day}"


def safe(text, length=160):
    """Text from another site, with nothing in it that Markdown or GitHub would act on."""
    text = " ".join(text.split())
    if len(text) > length:
        text = text[:length].rstrip() + "…"
    text = re.sub(r"([\\`*_\[\]<>|~])", r"\\\1", text)
    # Without the invisible space, "@name" would notify a person and "#1" would link an issue.
    return re.sub(r"([@#])(?=\w)", "\\1\u200b", text)
