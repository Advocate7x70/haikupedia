#!/usr/bin/env python3
"""Generate feed.xml from index.html.

Run from the repository root:

    python3 scripts/build_feed.py

The daily haiku workflow only edits index.html. This script (and the
GitHub Action that calls it) keeps the RSS feed in sync. JSON-LD on the
homepage is WebSite-only and is not generated here.

Item anchors match script.js: data-slug if present, otherwise a slug of
the title, de-duplicated against existing element ids. Item links point at
the static per-haiku pages (haiku/<slug>/, see scripts/build_pages.py);
page slugs come from page_slug() below. pubDate for
current haikus comes from git history (the first "Add haiku:" commit for
that title). Archive entries use "originally posted Month Day, Year".
"""

from __future__ import annotations

import html as htmlmod
import re
import subprocess
import unicodedata
from datetime import datetime, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

SITE = "https://haikupedia.net/"
FEED_URL = SITE + "feed.xml"
REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = REPO_ROOT / "index.html"
FEED_PATH = REPO_ROOT / "feed.xml"
FEED_LIMIT = 20

# Matches script.js slugify()
_COMBINING = re.compile(r"[\u0300-\u036f]")
_NON_SLUG = re.compile(r"[^a-z0-9]+")
_POSTED = re.compile(
    r"originally posted\s+"
    r"(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+(\d{1,2}),\s+(\d{4})",
    re.I,
)
_ADD_ONE = re.compile(r"^Add haiku:\s*(.+)$", re.I)
_ADD_BATCH = re.compile(r"^Add\b.+\bhaikus:\s*(.+)$", re.I)
_INITIAL = re.compile(r"^Initial site\b", re.I)
_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = _COMBINING.sub("", s)
    s = s.replace("&", " and ")
    s = _NON_SLUG.sub("-", s).strip("-")
    return s or "haiku"


_APOS = re.compile(r"['‘’ʼ]")


def page_slug(card: dict) -> str:
    """Static page slug for a card (haiku/<slug>/). Must match pageSlug() in script.js.

    The lowercase, hyphenated title with apostrophes dropped
    (Amundsen's South Pole expedition -> amundsens-south-pole-expedition),
    or the card's data-page attribute if it has one.
    """
    override = card.get("data-page")
    if override:
        return slugify(override)
    return slugify(_APOS.sub("", card["title"]))


def assign_page_slugs(current: list[dict], archive: list[dict]) -> None:
    """Set card["slug"] for every card; abort on a collision."""
    seen: dict[str, str] = {}
    for card in current + archive:
        slug = page_slug(card)
        if slug in seen:
            raise SystemExit(
                f"duplicate page slug {slug!r}: {seen[slug]!r} and {card['title']!r} "
                '(add data-page="..." to one of them)'
            )
        seen[slug] = card["title"]
        card["slug"] = slug


def xml_text(s: str) -> str:
    return escape(s, {"'": "&apos;", '"': "&quot;"})


def rfc822(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return format_datetime(dt.astimezone(timezone.utc))


class PageParser(HTMLParser):
    """Pull haiku cards out of #haiku-list and #archive-list, plus all element ids."""

    LIST_IDS = {"haiku-list", "archive-list"}
    FIELDS = {"title", "lines", "source", "byline", "explainer"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.current: list[dict] = []
        self.archive: list[dict] = []
        self._list: str | None = None
        self._list_depth = 0
        self._depth = 0
        self._card: dict | None = None
        self._card_depth = 0
        self._field: str | None = None
        self._field_depth = 0
        self._parts: list[str] = []
        self._in_drawing = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = {k: (v or "") for k, v in attrs}
        if "id" in ad and ad["id"]:
            self.ids.add(ad["id"])
        if tag == "div":
            self._depth += 1

        if self._list is None and tag == "div" and ad.get("id") in self.LIST_IDS:
            self._list = ad["id"]
            self._list_depth = self._depth
            return

        if self._list is None:
            return

        if self._card is not None and self._field == "source" and tag == "a" and not self._card["source_url"]:
            self._card["source_url"] = ad.get("href", "")

        classes = ad.get("class", "").split()
        if self._card is None and tag == "div" and "haiku" in classes:
            self._card = {
                "list": self._list,
                "data-slug": ad.get("data-slug") or "",
                "data-page": ad.get("data-page") or "",
                "title": "",
                "lines": "",
                "source": "",
                "byline": "",
                "explainer": "",
                "source_url": "",
                "drawing": None,
            }
            self._card_depth = self._depth
            return

        if self._card is not None and tag == "img" and self._in_drawing:
            self._card["drawing"] = {
                "src": ad.get("src", ""),
                "width": ad.get("width", ""),
                "height": ad.get("height", ""),
                "alt": ad.get("alt", ""),
            }

        if self._card is not None and tag == "div" and "drawing" in classes:
            self._in_drawing = True

        if self._card is not None and self._field is None and tag == "div" and ad.get("class") in self.FIELDS:
            self._field = ad["class"]
            self._field_depth = self._depth
            self._parts = []

    def handle_endtag(self, tag: str) -> None:
        if self._field is not None and tag == "div" and self._depth == self._field_depth:
            text = "".join(self._parts)
            # Preserve line breaks in .lines (they're in the HTML source as newlines
            # between text, which the parser emits as data). Collapse only runs of
            # spaces/tabs, then trim outer whitespace.
            if self._field == "lines":
                text = re.sub(r"[ \t]+", " ", text)
                text = re.sub(r" ?\n ?", "\n", text).strip()
            else:
                text = re.sub(r"\s+", " ", text).strip()
            self._card[self._field] = text
            self._field = None
            self._parts = []

        if self._in_drawing and tag == "div":
            self._in_drawing = False

        if self._card is not None and tag == "div" and self._depth == self._card_depth:
            bucket = self.current if self._card["list"] == "haiku-list" else self.archive
            bucket.append(self._card)
            self._card = None

        if self._list is not None and tag == "div" and self._depth == self._list_depth:
            self._list = None

        if tag == "div":
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._field is not None:
            self._parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if self._field is not None:
            self._parts.append(htmlmod.unescape(f"&{name};"))

    def handle_charref(self, name: str) -> None:
        if self._field is not None:
            self._parts.append(htmlmod.unescape(f"&#{name};"))


def parse_page(html: str) -> tuple[list[dict], list[dict], set[str]]:
    parser = PageParser()
    parser.feed(html)
    parser.close()
    return parser.current, parser.archive, parser.ids


def assign_ids(cards: list[dict], existing_ids: set[str]) -> None:
    used = set(existing_ids)
    for card in cards:
        ident = card["data-slug"] or slugify(card["title"])
        base = ident
        n = 2
        while ident in used:
            ident = f"{base}-{n}"
            n += 1
        used.add(ident)
        card["id"] = ident


def parse_archive_date(source: str) -> datetime | None:
    m = _POSTED.search(source)
    if not m:
        return None
    month = _MONTHS[m.group(1).lower()]
    day = int(m.group(2))
    year = int(m.group(3))
    return datetime(year, month, day, 12, 0, 0, tzinfo=timezone.utc)


def _titles_from_message(subject: str) -> list[str]:
    subject = subject.strip()
    m = _ADD_ONE.match(subject)
    if m:
        return [m.group(1).strip()]
    m = _ADD_BATCH.match(subject)
    if m:
        rest = re.sub(r",?\s+and\s+", ", ", m.group(1))
        return [p.strip() for p in rest.split(",") if p.strip()]
    return []


def _title_key(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip().casefold()


def load_git_dates(repo: Path) -> tuple[dict[str, datetime], datetime | None]:
    """Map haiku title -> first-add commit date. Also return the Initial site date."""
    try:
        out = subprocess.check_output(
            ["git", "log", "--format=%cI%x09%s", "--", "index.html"],
            cwd=repo,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {}, None

    # git log is newest-first; walk oldest-first so the earliest add wins.
    rows = []
    initial = None
    for line in out.splitlines():
        if "\t" not in line:
            continue
        iso, subject = line.split("\t", 1)
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        rows.append((dt, subject))
        if initial is None and _INITIAL.match(subject):
            initial = dt

    dates: dict[str, datetime] = {}
    for dt, subject in reversed(rows):
        for title in _titles_from_message(subject):
            key = _title_key(title)
            if key not in dates:
                dates[key] = dt
    return dates, initial


def build_items(
    current: list[dict],
    archive: list[dict],
    git_dates: dict[str, datetime],
    initial: datetime | None,
) -> list[dict]:
    items: list[dict] = []
    for card in current:
        dt = git_dates.get(_title_key(card["title"])) or initial
        items.append({**card, "pub": dt})
        if len(items) >= FEED_LIMIT:
            return items
    for card in archive:
        items.append({**card, "pub": parse_archive_date(card.get("source", ""))})
        if len(items) >= FEED_LIMIT:
            break
    return items


def render_feed(items: list[dict], built: datetime) -> str:
    last_build = rfc822(built)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- Generated by scripts/build_feed.py; do not edit by hand. -->",
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>Haikupedia</title>",
        f"    <link>{SITE}</link>",
        "    <description>Wikipedia articles summarized as funny 5-7-5 haiku. "
        "The encyclopedia anyone can finish reading.</description>",
        "    <language>en-us</language>",
        f'    <atom:link href="{FEED_URL}" rel="self" type="application/rss+xml"/>',
        f"    <lastBuildDate>{last_build}</lastBuildDate>",
    ]
    for item in items:
        url = f"{SITE}haiku/{item['slug']}/"
        desc = item["lines"]
        if item.get("explainer"):
            desc = desc + "\n\n" + item["explainer"]
        lines.append("    <item>")
        lines.append(f"      <title>{xml_text(item['title'])}</title>")
        lines.append(f"      <description>{xml_text(desc)}</description>")
        lines.append(f"      <link>{xml_text(url)}</link>")
        lines.append(f'      <guid isPermaLink="true">{xml_text(url)}</guid>')
        if item.get("pub"):
            lines.append(f"      <pubDate>{rfc822(item['pub'])}</pubDate>")
        lines.append("    </item>")
    lines.append("  </channel>")
    lines.append("</rss>")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    html = INDEX_PATH.read_text(encoding="utf-8")
    current, archive, existing_ids = parse_page(html)
    if not current and not archive:
        raise SystemExit("no haikus found in index.html")
    # script.js assigns ids to #haiku-list cards first, then #archive-list
    assign_ids(current + archive, existing_ids)
    assign_page_slugs(current, archive)
    git_dates, initial = load_git_dates(REPO_ROOT)
    items = build_items(current, archive, git_dates, initial)
    # lastBuildDate is the newest item pubDate when known, else now — but
    # "now" would change the file on every workflow run and cause a loop of
    # pointless commits. Prefer a deterministic stamp from the items.
    built = None
    for item in items:
        if item.get("pub") and (built is None or item["pub"] > built):
            built = item["pub"]
    if built is None:
        built = datetime(2026, 12, 1, tzinfo=timezone.utc)
    xml = render_feed(items, built)
    if FEED_PATH.exists() and FEED_PATH.read_text(encoding="utf-8") == xml:
        print(f"unchanged {FEED_PATH.relative_to(REPO_ROOT)} ({len(items)} items)")
        return 0
    FEED_PATH.write_text(xml, encoding="utf-8")
    print(f"wrote {FEED_PATH.relative_to(REPO_ROOT)} ({len(items)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
