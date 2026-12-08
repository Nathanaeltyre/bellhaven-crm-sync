"""Portfolio signals and the corrected-CRM hierarchy, computed from live CRM state.

Order of importance: first, is every facility linked to the company that actually owns it?
Second, how much unpaid balance sits on accounts that are changing owner? Then everything else.
Seven numbers at most, so the top of the screen answers "is this data right?" at a glance.
"""
from __future__ import annotations

import json

from .matcher import PARENT_SUFFIX, is_match, score


def _bh(accounts):
    return next(a for a in accounts if a["name"].startswith("Bellhaven") and a["name"].endswith(PARENT_SUFFIX))


def compute(accounts: list[dict], locations: list[dict], proposals: list[dict], last_run: dict | None) -> list[dict]:
    BH = _bh(accounts)["account_id"]
    live = [a for a in accounts if not a["name"].endswith(PARENT_SUFFIX)
            and not a["duplicate_of_account"] and not a["chow_current_account"]]
    pending = [p for p in proposals if p["status"] == "pending"]

    def pend(*kinds):
        return [p for p in pending if p["kind"] in kinds]

    rooted = covered = 0
    for l in locations:
        hits = [a for a in live if is_match(score(l, a))]
        covered += bool(hits)
        rooted += any(a["parent_id"] == BH and a["status"] == "Active" for a in hits)
    n = len(locations) or 1

    ar_risk = sum(p["evidence"].get("crm_account", {}).get("outstanding_ar", 0) for p in pend("chow", "sold"))
    ar_safe = sum(a["outstanding_ar"] for a in accounts if a["chow_current_account"])
    dupes, unlisted = pend("duplicate"), pend("orphan", "sold")
    outdated = [p for p in pending if p["priority"] in (3, 4)]

    def state(ok, warn=False):
        return "healthy" if ok else ("money" if warn else "error")

    claimed = (last_run or {}).get("site_claimed")
    scraped = (last_run or {}).get("locations")
    complete = bool((last_run or {}).get("data_complete", 1))
    return [
        {"key": "owner", "label": "Correct owner", "value": f"{rooted}/{len(locations)}",
         "detail": "listed facilities linked to Bellhaven", "state": state(rooted == len(locations)),
         "pct": round(100 * rooted / n)},
        {"key": "money", "label": "Billing at risk" if ar_risk else "Billing protected", "value": f"${ar_risk:,}" if ar_risk else f"${ar_safe:,}",
         "detail": "unpaid balance on owner changes" if ar_risk else "unpaid balance kept on old accounts",
         "state": "money" if ar_risk else "healthy"},
        {"key": "coverage", "label": "In the CRM", "value": f"{covered}/{len(locations)}",
         "detail": "listed facilities with an account", "state": state(covered == len(locations))},
        {"key": "dupes", "label": "Duplicates", "value": str(len(dupes)), "detail": "extra copies to merge",
         "state": state(not dupes)},
        {"key": "unlisted", "label": "No longer listed", "value": str(len(unlisted)), "detail": "Bellhaven accounts not on its site",
         "state": state(not unlisted)},
        {"key": "outdated", "label": "Outdated details", "value": str(len(outdated)), "detail": "names, addresses or phone numbers",
         "state": state(not outdated, warn=True)},
        {"key": "data", "label": "Website check", "value": f"{scraped}/{claimed}" if claimed else str(scraped or "-"),
         "detail": "found vs. the site's own count" + ("" if complete else "; removals paused"),
         "state": state(complete)},
    ]


def portfolio(accounts: list[dict], proposals: list[dict]) -> dict:
    """The corrected CRM as a hierarchy: parent -> facilities (by state) -> records merged into each."""
    by_id = {a["account_id"]: a for a in accounts}
    bh = _bh(accounts)
    BH = bh["account_id"]
    pending_targets: dict[str, list[dict]] = {}
    lineage: dict[str, list[str]] = {}
    for p in proposals:
        acts = p["actions"]
        if p["status"] == "pending":
            for a in acts:
                if a.get("account_id"):
                    pending_targets.setdefault(a["account_id"], []).append(p)
        if p["status"] == "approved" and p["kind"] == "reparent":
            frm = p["evidence"]["crm_account"]["parent"].replace(f" {PARENT_SUFFIX}", "")
            lineage.setdefault(p["target"], []).append(
                "Linked to Bellhaven (had no parent)" if frm in ("(none)", "") else f"Moved from {frm}")
        if p["status"] == "approved" and p["kind"] == "create" and p.get("result"):
            for r in p["result"]:
                if r.get("account_id"):
                    lineage.setdefault(r["account_id"], []).append("New account")

    merged: dict[str, list[dict]] = {}
    for a in accounts:
        if a["duplicate_of_account"]:
            merged.setdefault(a["duplicate_of_account"], []).append({**a, "why": "duplicate"})
        if a["chow_current_account"]:
            merged.setdefault(a["chow_current_account"], []).append({**a, "why": "previous owner's account"})

    facilities = []
    for a in accounts:
        if a["parent_id"] != BH or a["duplicate_of_account"] or a["chow_current_account"]:
            continue
        tags = list(lineage.get(a["account_id"], []))
        for old in merged.get(a["account_id"], []):
            if old["why"] == "previous owner's account":
                tags.append(f"Ownership change from {old['parent_name'].replace(' ' + PARENT_SUFFIX, '') or 'no parent'}")
        health = ("pending" if a["account_id"] in pending_targets
                  else "error" if a["status"] != "Active" else "healthy")
        facilities.append({**a, "tags": tags, "health": health,
                           "pending": pending_targets.get(a["account_id"], []),
                           "history": merged.get(a["account_id"], [])})
    by_state: dict[str, list[dict]] = {}
    for f in sorted(facilities, key=lambda f: (f["billing_state"], f["billing_city"])):
        by_state.setdefault(f["billing_state"] or "-", []).append(f)

    # Facilities that left the portfolio, with where they went.
    departed = []
    for a in accounts:
        cur = by_id.get(a["chow_current_account"]) or by_id.get(a["duplicate_of_account"])
        if a["parent_id"] == BH and cur and cur["parent_id"] != BH:
            departed.append({**a, "now": cur})
        elif ("#stray" in (a["note"] or "") or "#not-listed" in (a["note"] or "")) and a["parent_id"] != BH:
            departed.append({**a, "now": None})
    return {"parent": bh, "by_state": by_state, "count": len(facilities),
            "ar": sum(f["outstanding_ar"] for f in facilities),
            "revenue": sum(f["lifetime_revenue"] for f in facilities), "departed": departed}


def loads(rows):
    for r in rows:
        for k in ("evidence", "actions", "result"):
            if isinstance(r.get(k), str):
                r[k] = json.loads(r[k]) if r[k] else None
    return rows
