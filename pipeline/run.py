"""Daily entry point: scrape -> read CRM -> match -> queue proposals. Never writes to the CRM.

    python -m pipeline.run            # queue proposals
    python -m pipeline.run --dry-run  # print proposals, touch nothing
    python -m pipeline.run --strict   # for cron: non-zero exit if the website came back incomplete
"""
from __future__ import annotations

import argparse
import json
import re

import requests

from .config import DATA_DIR, SITE_BASE
from .crm import CRM
from .matcher import build_proposals
from .scraper import scrape
from . import store


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 3 if the website came back incomplete (for cron)")
    args = ap.parse_args()

    locations = [l.to_dict() for l in scrape()]
    about = requests.get(f"{SITE_BASE}/about", timeout=30).text
    home = requests.get(f"{SITE_BASE}/", timeout=30).text

    # Make sure the data actually arrived before trusting its absences. The site states its own
    # community count; a short scrape (layout change, timeout, bad page) must never turn into
    # "these facilities left Bellhaven". Presence-based proposals still flow; removals wait.
    m = re.search(r"serve\s+(\d+)\s+communities", home)
    site_claimed = int(m.group(1)) if m else None
    data_complete = site_claimed is None or len(locations) >= site_claimed
    crm = CRM()
    accounts, contacts = crm.accounts(), crm.contacts()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "locations.json").write_text(json.dumps(locations, indent=2))

    proposals, matches, dropped = build_proposals(locations, accounts, contacts, about_text=about,
                                                  allow_orphans=data_complete)
    if args.dry_run:
        for p in sorted(proposals, key=lambda p: p.priority):
            print(f"P{p.priority} [{p.kind:9}] {p.title}\n            {p.summary}")
        for d in dropped:
            print(f"DROP {d['finding']} -- {d['reason']}")
        print(f"\n{len(locations)} scraped / {site_claimed} claimed, {len(accounts)} accounts, "
              f"{len(proposals)} proposals, {len(dropped)} dropped")
        return

    con = store.connect()
    stats = store.record_run(con, proposals, len(locations), len(accounts), dropped, site_claimed, data_complete)
    print(json.dumps({"locations": len(locations), "accounts": len(accounts), **stats}, indent=2))
    if args.strict and not data_complete:
        raise SystemExit(3)


if __name__ == "__main__":
    main()
