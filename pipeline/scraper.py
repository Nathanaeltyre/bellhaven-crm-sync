"""Scrape every Bellhaven community from the public website.

Discovery is deliberately broader than the paginated directory: the homepage
and About page also link to community pages (e.g. a newly announced location
that isn't in the directory yet). We collect every /communities/<slug> link
we can find, then fetch each detail page for the authoritative fields.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict, field
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .config import SITE_BASE

SLUG_RE = re.compile(r"^/communities/([a-z0-9-]+)/?$")
ADDR_RE = re.compile(r"^(?P<city>.+?),\s*(?P<state>[A-Z]{2})\s+(?P<zip>\d{5})(?:-\d{4})?$")


@dataclass
class Location:
    slug: str
    url: str
    name: str
    street: str
    city: str
    state: str
    zip: str
    care_offerings: list[str] = field(default_factory=list)
    phone: str = ""
    administrator: str = ""
    found_on: list[str] = field(default_factory=list)  # which pages linked to it

    def to_dict(self) -> dict:
        return asdict(self)


def _get(session: requests.Session, path: str) -> BeautifulSoup:
    resp = session.get(urljoin(SITE_BASE, path), timeout=30)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def _community_links(soup: BeautifulSoup) -> set[str]:
    slugs = set()
    for a in soup.find_all("a", href=True):
        m = SLUG_RE.match(a["href"].split("?")[0].split("#")[0])
        if m:
            slugs.add(m.group(1))
    return slugs


def discover_slugs(session: requests.Session) -> dict[str, list[str]]:
    """Return {slug: [pages it was linked from]}."""
    found: dict[str, list[str]] = {}

    def add(slugs, source):
        for s in slugs:
            found.setdefault(s, []).append(source)

    # Paginated directory: follow page links until a page adds nothing new.
    page = 1
    while True:
        soup = _get(session, f"/communities?page={page}")
        slugs = _community_links(soup)
        new = slugs - set(found)
        add(slugs, f"directory p{page}")
        if not slugs or (page > 1 and not new):
            break
        page += 1
        if page > 50:  # safety valve
            break

    # Non-directory pages that can announce communities.
    for path in ("/", "/about"):
        add(_community_links(_get(session, path)), path)
    return found


def parse_detail(soup: BeautifulSoup, slug: str) -> Location:
    name = soup.find("h1").get_text(strip=True)
    fields: dict[str, object] = {}
    dl = soup.find("dl", class_="detail")
    for dt in dl.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        key = dt.get_text(strip=True).lower()
        if key == "address":
            lines = [s.strip() for s in dd.get_text("\n").split("\n") if s.strip()]
            fields["street"] = lines[0]
            m = ADDR_RE.match(lines[-1])
            if not m:
                raise ValueError(f"{slug}: can't parse address line {lines[-1]!r}")
            fields.update(m.groupdict())
        elif key.startswith("care"):
            fields["care_offerings"] = [b.get_text(strip=True) for b in dd.find_all("span")]
        elif key == "phone":
            fields["phone"] = dd.get_text(strip=True)
        elif key == "administrator":
            fields["administrator"] = dd.get_text(strip=True)
    return Location(
        slug=slug,
        url=urljoin(SITE_BASE, f"/communities/{slug}"),
        name=name,
        street=fields.get("street", ""),
        city=fields.get("city", ""),
        state=fields.get("state", ""),
        zip=fields.get("zip", ""),
        care_offerings=fields.get("care_offerings", []),
        phone=fields.get("phone", ""),
        administrator=fields.get("administrator", ""),
    )


def scrape() -> list[Location]:
    session = requests.Session()
    found = discover_slugs(session)
    locations = []
    for slug in sorted(found):
        loc = parse_detail(_get(session, f"/communities/{slug}"), slug)
        loc.found_on = found[slug]
        locations.append(loc)
    return locations


if __name__ == "__main__":
    import json

    locs = scrape()
    print(json.dumps([l.to_dict() for l in locs], indent=2))
    print(f"{len(locs)} locations")
