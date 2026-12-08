"""Match website locations to CRM accounts and turn the differences into proposals.

A proposal is a self-contained, reviewable unit: a title, the evidence a reviewer
needs, and an ordered list of CRM operations that run only after approval.

Operation shapes (executed by pipeline.apply):
  {"op": "patch",  "account_id": ID, "fields": {...}, "expect": {...}}
  {"op": "create", "ref": "new", "fields": {...}}
  {"op": "patch",  "account_id": ID, "fields": {"chow_current_account": "$new"}}
  {"op": "patch_contact", "contact_id": ID, "fields": {"account_id": ID}}
"expect" holds the before-values we diffed against; apply refuses to write if
the CRM has changed since the proposal was made.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field

from .normalize import (crm_care_types, digits, distinctive_overlap, is_po_box,
                        name_sim, norm_street)

PARENT_SUFFIX = "(Parent Account)"
TAG = "bellhaven-sync"


@dataclass
class Proposal:
    kind: str            # update | reparent | chow | create | duplicate | orphan | sold
    target: str          # account id or location slug
    title: str
    summary: str
    evidence: dict
    actions: list[dict]
    location_slug: str = ""
    confidence: str = "high"
    priority: int = 3          # 1 = wrong/missing owner ... 4 = phone numbers
    impact: str = ""           # one line: why this matters to sales/billing
    key: str = field(default="")

    def finalize(self) -> "Proposal":
        # Key ignores note text (it carries a date) so the same change hashes the same every day.
        sig = [{k: v for k, v in a.items() if k != "fields"} | {
            "fields": {fk: fv for fk, fv in a.get("fields", {}).items() if fk != "note"}}
            for a in self.actions]
        h = hashlib.sha1(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:12]
        self.key = f"{self.kind}:{self.target}:{h}"
        return self


def _note(existing: str, msg: str, today: str, tag: str = "") -> str:
    line = f"[{TAG} {today}]{' #' + tag if tag else ''} {msg}"
    return f"{existing.rstrip()}\n{line}" if existing.strip() else line


def _is_parent(a: dict) -> bool:
    return a["name"].endswith(PARENT_SUFFIX)


def _addr(a: dict) -> str:
    return f"{a['billing_street']}, {a['billing_city']}, {a['billing_state']} {a['billing_zip']}".strip(", ")


def _acct_view(a: dict, contacts: int = 0) -> dict:
    return {
        "account_id": a["account_id"], "name": a["name"], "parent": a["parent_name"] or "(none)",
        "address": _addr(a), "phone": a["phone"], "care_type": a["care_type"], "status": a["status"],
        "lifetime_revenue": a["lifetime_revenue"], "outstanding_ar": a["outstanding_ar"],
        "contacts": contacts, "note": a["note"],
    }


def _loc_view(l: dict) -> dict:
    return {
        "name": l["name"], "address": f"{l['street']}, {l['city']}, {l['state']} {l['zip']}",
        "phone": l["phone"], "care_offerings": l["care_offerings"], "url": l["url"],
        "found_on": l["found_on"],
    }


def score(l: dict, a: dict) -> dict:
    same_city = a["billing_city"].strip().lower() == l["city"].lower() and a["billing_state"] == l["state"]
    same_zip = a["billing_zip"][:5] == l["zip"][:5]
    addr = norm_street(a["billing_street"]) == norm_street(l["street"]) and (same_zip or same_city)
    phone = digits(a["phone"]) == digits(l["phone"]) != ""
    nsim = name_sim(a["name"], l["name"])
    return {"address": addr, "phone": phone, "same_city": same_city, "same_zip": same_zip,
            "name_similarity": round(nsim, 2),
            "distinct_name_overlap": round(distinctive_overlap(a["name"], l["name"]), 2)}


def is_match(s: dict) -> bool:
    # Street address is the identity of a facility; names change on every acquisition.
    # Without an address match we need the same city plus an independent signal.
    return s["address"] or (s["same_city"] and (s["phone"] or s["name_similarity"] >= 0.9))


def is_near_miss(s: dict) -> bool:
    return not is_match(s) and (s["same_city"] or s["name_similarity"] >= 0.85)


def match_reasons(s: dict) -> list[str]:
    r = []
    if s["address"]:
        r.append("street address matches (after normalizing abbreviations)")
    if s["phone"]:
        r.append("phone matches")
    if s["same_city"]:
        r.append("same city/state")
    if not s["same_zip"]:
        r.append("zip differs")
    r.append(f"name similarity {s['name_similarity']:.0%}")
    return r


def build_proposals(locations: list[dict], accounts: list[dict], contacts: list[dict],
                    about_text: str = "", today: str | None = None,
                    allow_orphans: bool = True) -> tuple[list[Proposal], list[dict], list[dict]]:
    today = today or dt.date.today().isoformat()
    by_id = {a["account_id"]: a for a in accounts}
    contacts_by_acct: dict[str, list[dict]] = {}
    for c in contacts:
        contacts_by_acct.setdefault(c["account_id"], []).append(c)
    ncontacts = lambda aid: len(contacts_by_acct.get(aid, []))  # noqa: E731

    parents = {a["account_id"]: a for a in accounts if _is_parent(a)}
    bh = next(a for a in parents.values() if a["name"].startswith("Bellhaven"))
    BH = bh["account_id"]
    # Parents Bellhaven says it acquired (named on the About page) get extra trust as survivors.
    acquired = {pid for pid, p in parents.items()
                if pid != BH and p["name"].replace(PARENT_SUFFIX, "").split()[0].lower() in about_text.lower()}

    # Accounts already resolved by an earlier decision are history, not candidates.
    def resolved(a):
        return bool(a["duplicate_of_account"]) or bool(a["chow_current_account"])

    live = [a for a in accounts if not _is_parent(a) and not resolved(a)]

    proposals: list[Proposal] = []
    matches: list[dict] = []
    dropped: list[dict] = []   # findings judged not worth a reviewer's time, each with a reason
    claimed: set[str] = set()

    for l in locations:
        scored = [(a, score(l, a)) for a in live]
        hits = [(a, s) for a, s in scored if is_match(s)]
        near = [(a, s) for a, s in scored if is_near_miss(s)]
        lv = _loc_view(l)
        care_allowed = crm_care_types(l["care_offerings"])

        if not hits:
            fields = {
                "name": l["name"], "parent_id": BH, "billing_street": l["street"],
                "billing_city": l["city"], "billing_state": l["state"], "billing_zip": l["zip"],
                "phone": l["phone"], "care_type": care_allowed[0] if care_allowed else "",
                "status": "Active",
                "note": _note("", f"Created from Bellhaven website listing {l['url']}", today, tag="create"),
            }
            proposals.append(Proposal(
                kind="create", target=l["slug"], location_slug=l["slug"],
                title=f"Create account: {l['name']}",
                summary=f"{l['name']} is on the Bellhaven website but has no CRM account at "
                        f"{l['street']}, {l['city']}. Create it under Bellhaven.",
                evidence={"website": lv, "near_misses": [
                    {**_acct_view(a, ncontacts(a["account_id"])), "why_not": _why_not(s)} for a, s in near]},
                actions=[{"op": "create", "ref": "new", "fields": fields}],
            ).finalize())
            matches.append({"slug": l["slug"], "result": "new", "account_id": None})
            continue

        # Pick a survivor when several accounts describe the same facility.
        def rank(pair):
            a, s = pair
            return (a["parent_id"] == BH, a["lifetime_revenue"] > 0, ncontacts(a["account_id"]),
                    s["phone"], a["parent_id"] in acquired, s["name_similarity"],
                    # stable tiebreak: lowest id
                    tuple(-ord(ch) for ch in a["account_id"]))
        hits.sort(key=rank, reverse=True)
        survivor, ss = hits[0]
        claimed.update(a["account_id"] for a, _ in hits)
        sid = survivor["account_id"]
        matches.append({"slug": l["slug"], "result": "matched", "account_id": sid,
                        "duplicates": [a["account_id"] for a, _ in hits[1:]]})

        # Desired field values from the website.
        diff: dict[str, tuple] = {}
        if survivor["name"] != l["name"]:
            diff["name"] = (survivor["name"], l["name"])
        if norm_street(survivor["billing_street"]) != norm_street(l["street"]) or is_po_box(survivor["billing_street"]):
            diff["billing_street"] = (survivor["billing_street"], l["street"])
        if survivor["billing_city"].strip().lower() != l["city"].lower():
            diff["billing_city"] = (survivor["billing_city"], l["city"])
        if survivor["billing_state"] != l["state"]:
            diff["billing_state"] = (survivor["billing_state"], l["state"])
        if survivor["billing_zip"][:5] != l["zip"][:5]:
            diff["billing_zip"] = (survivor["billing_zip"], l["zip"])
        # Phone numbers need two sources. A facility website usually lists a main or marketing line,
        # while a rep may have saved a direct line, so the website alone can't say which is better.
        # Change it only when the CRM has none, or when one of the account's own contacts has the
        # website's number. Every other difference is logged for someone to verify.
        if digits(survivor["phone"]) != digits(l["phone"]):
            contact_phones = {digits(c.get("phone")): c for c in contacts_by_acct.get(sid, []) if c.get("phone")}
            backer = contact_phones.get(digits(l["phone"]))
            if not digits(survivor["phone"]):
                diff["phone"] = (survivor["phone"], l["phone"])
                phone_basis = "The CRM has no phone number; the website's fills the gap."
            elif backer:
                diff["phone"] = (survivor["phone"], l["phone"])
                phone_basis = f"The website number matches {backer['name']} ({backer['title']}), a contact on this account."
            else:
                phone_basis = None
                dropped.append({"target": sid, "slug": l["slug"],
                                "finding": f"Phone to verify: CRM has {survivor['phone']}, website lists {l['phone']}",
                                "reason": "One source isn't enough to replace a number a rep may have saved. Website lines are "
                                          "often main or marketing lines. Confirm with a call, a contact record or a licensing registry."})
        else:
            phone_basis = None
        if care_allowed and survivor["care_type"] not in care_allowed:
            diff["care_type"] = (survivor["care_type"], care_allowed[0])
        if survivor["status"] != "Active":
            diff["status"] = (survivor["status"], "Active")
        needs_reparent = survivor["parent_id"] != BH
        if survivor["billing_street"] != l["street"] and "billing_street" not in diff:
            dropped.append({"target": sid, "slug": l["slug"], "finding": f"street formatted '{survivor['billing_street']}' vs website '{l['street']}'",
                            "reason": "Same address after normalizing abbreviations; rewriting it adds review noise, no value."})
        if len(care_allowed) > 1 and survivor["care_type"] in care_allowed:
            dropped.append({"target": sid, "slug": l["slug"], "finding": f"website lists {', '.join(l['care_offerings'])}; CRM holds one care_type",
                            "reason": f"CRM care_type is single-value and '{survivor['care_type']}' is one of the offerings; nothing wrong to fix."})

        evidence = {
            "website": lv,
            "crm_account": _acct_view(survivor, ncontacts(sid)),
            "match_signals": match_reasons(ss),
            "field_changes": {k: {"from": v[0], "to": v[1]} for k, v in diff.items()},
            "phone_basis": phone_basis if "phone" in diff else None,
            "other_accounts_at_this_facility": [_acct_view(a, ncontacts(a["account_id"])) for a, _ in hits[1:]],
        }

        if needs_reparent:
            billing_lock = survivor["lifetime_revenue"] > 0 and survivor["outstanding_ar"] > 0
            evidence["billing_check"] = {
                "lifetime_revenue": survivor["lifetime_revenue"],
                "outstanding_ar": survivor["outstanding_ar"],
                "rule": "revenue > 0 AND AR > 0 -> CHOW (keep old account, create new); otherwise re-parent in place",
                "outcome": "CHOW" if billing_lock else "re-parent in place",
            }
            old_parent = survivor["parent_name"] or "(no parent)"
            if billing_lock:
                fields = {
                    "name": l["name"], "parent_id": BH, "billing_street": l["street"],
                    "billing_city": l["city"], "billing_state": l["state"], "billing_zip": l["zip"],
                    "phone": l["phone"], "care_type": care_allowed[0] if care_allowed else survivor["care_type"],
                    "status": "Active",
                    "note": _note("", f"CHOW: facility moved from {old_parent} to Bellhaven. Prior account "
                                      f"{sid} kept for billing (AR ${survivor['outstanding_ar']:,}).", today, tag="chow"),
                }
                proposals.append(Proposal(
                    kind="chow", target=sid, location_slug=l["slug"],
                    title=f"Change of ownership: {survivor['name']} → {l['name']} (Bellhaven)",
                    summary=f"Listed by Bellhaven but parented to {old_parent}. It has billing history "
                            f"(${survivor['lifetime_revenue']:,} revenue, ${survivor['outstanding_ar']:,} AR), so the "
                            f"old account stays untouched; create a new Bellhaven account and link it via chow_current_account.",
                    evidence=evidence,
                    actions=[
                        {"op": "create", "ref": "new", "fields": fields},
                        {"op": "patch", "account_id": sid, "fields": {"chow_current_account": "$new"},
                         "expect": {"parent_id": survivor["parent_id"], "chow_current_account": ""}},
                    ],
                ).finalize())
            else:
                fields = {k: v[1] for k, v in diff.items()} | {"parent_id": BH}
                fields["note"] = _note(survivor["note"], f"Re-parented from {old_parent} to Bellhaven"
                                       + (f"; renamed from '{survivor['name']}'" if "name" in diff else "")
                                       + " per Bellhaven website.", today, tag="reparent")
                proposals.append(Proposal(
                    kind="reparent", target=sid, location_slug=l["slug"],
                    title=f"Move to Bellhaven: {survivor['name']}" + (f" → {l['name']}" if "name" in diff else ""),
                    summary=f"Listed on the Bellhaven website but parented to {old_parent}. No billing lock "
                            f"(revenue ${survivor['lifetime_revenue']:,}, AR ${survivor['outstanding_ar']:,}), so re-parent in place.",
                    evidence=evidence,
                    actions=[{"op": "patch", "account_id": sid, "fields": fields,
                              "expect": {"parent_id": survivor["parent_id"]} | {k: v[0] for k, v in diff.items()}}],
                ).finalize())
        elif diff:
            fields = {k: v[1] for k, v in diff.items()}
            fields["note"] = _note(survivor["note"], "Updated " + ", ".join(diff) + " to match Bellhaven website.", today, tag="update")
            proposals.append(Proposal(
                kind="update", target=sid, location_slug=l["slug"],
                title=f"Update {survivor['name']}: " + ", ".join(diff),
                summary="Matched to the website listing; CRM fields are stale: "
                        + "; ".join(f"{k} '{v[0]}' → '{v[1]}'" for k, v in diff.items()),
                evidence=evidence,
                confidence="high" if ss["address"] else "medium",
                actions=[{"op": "patch", "account_id": sid, "fields": fields,
                          "expect": {k: v[0] for k, v in diff.items()}}],
            ).finalize())

        for loser, ls in hits[1:]:
            lid = loser["account_id"]
            acts = [{"op": "patch", "account_id": lid,
                     "fields": {"status": "Inactive", "duplicate_of_account": sid,
                                "note": _note(loser["note"], f"Duplicate of {sid} ({l['name']}); same facility "
                                              f"at {l['street']}, {l['city']}.", today, tag="duplicate")},
                     "expect": {"duplicate_of_account": "", "status": loser["status"]}}]
            moved = contacts_by_acct.get(lid, [])
            acts += [{"op": "patch_contact", "contact_id": c["contact_id"], "fields": {"account_id": sid}}
                     for c in moved]
            ev = {"website": lv, "duplicate_account": _acct_view(loser, len(moved)),
                  "surviving_account": _acct_view(survivor, ncontacts(sid)),
                  "match_signals": match_reasons(ls),
                  "why_this_survivor": "Ranked by: already under Bellhaven, billing history, contacts, "
                                       "phone match, under an acquired parent, name similarity."}
            if loser["lifetime_revenue"] > 0 and loser["outstanding_ar"] > 0:
                ev["warning"] = "Duplicate has open AR; confirm with billing before inactivating."
            proposals.append(Proposal(
                kind="duplicate", target=lid, location_slug=l["slug"],
                title=f"Mark duplicate: {loser['name']} ({lid}) → {survivor['name']} ({sid})",
                summary=f"Same facility as {sid} ({l['name']}). Mark Inactive with duplicate_of_account"
                        + (f" and move {len(moved)} contact(s) to the survivor." if moved else "."),
                evidence=ev, actions=acts,
                confidence="high" if ls["address"] else "medium",
            ).finalize())

    # Bellhaven-parented accounts the website no longer lists.
    for a in live:
        if a["parent_id"] != BH or a["account_id"] in claimed:
            continue
        aid = a["account_id"]
        if not allow_orphans:
            dropped.append({"target": aid, "slug": "", "finding": f"{a['name']} not seen on website this run",
                            "reason": "Scrape came back short of the site's own community count; not proposing removals from partial data."})
            continue
        same_site = [b for b in live if b["account_id"] != aid and b["parent_id"] and b["parent_id"] != BH
                     and norm_street(b["billing_street"]) == norm_street(a["billing_street"])
                     and b["billing_zip"][:5] == a["billing_zip"][:5]]
        ev = {"crm_account": _acct_view(a, ncontacts(aid)),
              "website": f"Not listed among {len(locations)} communities on the Bellhaven website (directory + homepage)."}
        if same_site:
            cur = same_site[0]
            ev["current_owner_evidence"] = _acct_view(cur, ncontacts(cur["account_id"]))
            billing_lock = a["lifetime_revenue"] > 0 and a["outstanding_ar"] > 0
            ev["billing_check"] = {"lifetime_revenue": a["lifetime_revenue"], "outstanding_ar": a["outstanding_ar"],
                                   "outcome": "CHOW to the existing account" if billing_lock else "mark as duplicate"}
            if billing_lock:
                proposals.append(Proposal(
                    kind="sold", target=aid,
                    title=f"Sold: {a['name']} → {cur['name']} ({cur['parent_name']})",
                    summary=f"Gone from the Bellhaven site, and {cur['parent_name']} already has an account at the same "
                            f"address. Billing lock (AR ${a['outstanding_ar']:,}), so leave this account as-is and point "
                            f"chow_current_account at {cur['account_id']}. No new account needed; one already exists.",
                    evidence=ev,
                    actions=[{"op": "patch", "account_id": aid, "fields": {"chow_current_account": cur["account_id"]},
                              "expect": {"chow_current_account": "", "parent_id": BH}}],
                ).finalize())
            else:
                proposals.append(Proposal(
                    kind="duplicate", target=aid,
                    title=f"Sold, stale copy: {a['name']} → {cur['name']} ({cur['parent_name']})",
                    summary=f"Gone from the Bellhaven site; {cur['parent_name']} has an account at the same address. "
                            "No billing lock, so mark this copy Inactive as a duplicate of the current-owner account.",
                    evidence=ev,
                    actions=[{"op": "patch", "account_id": aid, "fields": {
                        "status": "Inactive", "duplicate_of_account": cur["account_id"],
                        "note": _note(a["note"], f"No longer a Bellhaven community; facility now under "
                                      f"{cur['parent_name']} as {cur['account_id']}.", today, tag="sold")},
                        "expect": {"duplicate_of_account": "", "parent_id": BH}}],
                ).finalize())
        else:
            billing_lock = a["lifetime_revenue"] > 0 and a["outstanding_ar"] > 0
            fields = {"status": "Needs Review",
                      "note": _note(a["note"], "Not on the Bellhaven website as of this date; current owner unknown. "
                                    + ("Parent kept because of open AR." if billing_lock
                                       else "Removed Bellhaven parent link; was Bellhaven Senior Living."), today, tag="not-listed")}
            if not billing_lock:
                fields["parent_id"] = ""
            proposals.append(Proposal(
                kind="orphan", target=aid,
                title=f"No longer on Bellhaven site: {a['name']}",
                summary="Under the Bellhaven parent but not listed on the website, and no other CRM account shows a new "
                        "owner. Flag Needs Review" + (" (parent kept: open AR)." if billing_lock
                                                       else " and remove the Bellhaven parent link so sales doesn't route it through Bellhaven corporate."),
                evidence=ev, confidence="medium",
                actions=[{"op": "patch", "account_id": aid, "fields": fields,
                          "expect": {"parent_id": BH, "status": a["status"]}}],
            ).finalize())

    _prioritize(proposals, BH)
    return proposals, matches, dropped


def _prioritize(proposals: list[Proposal], BH: str) -> None:
    """Wrong or missing owner first (with unpaid balances at the top), then duplicates and departures, then details."""
    for p in proposals:
        ev = p.evidence
        if p.kind in ("chow", "sold"):
            a = ev.get("crm_account", {})
            p.priority, p.impact = 1, (f"Wrong owner on an account with ${a.get('outstanding_ar', 0):,} unpaid. "
                                       "Sales and billing both depend on this link.")
        elif p.kind in ("reparent", "create"):
            p.priority, p.impact = 1, "Not linked to the company that owns it, so outreach skips Bellhaven's corporate office."
        elif p.kind == "duplicate":
            p.priority, p.impact = 2, "Two records for one facility: activity and contacts end up split between them."
        elif p.kind == "orphan":
            p.priority, p.impact = 2, "Linked to Bellhaven with no sign Bellhaven still runs it; reps would contact the wrong corporate office."
        else:
            changed = set(ev.get("field_changes", {}))
            if changed & {"name", "billing_street", "billing_city", "billing_state", "billing_zip", "care_type", "status"}:
                p.priority, p.impact = 3, "Outdated name or address makes the account hard to find and to match next time."
            else:
                p.priority, p.impact = 4, "Phone number confirmed by a second source on a correctly linked account."


def _why_not(s: dict) -> str:
    bits = []
    if not s["address"]:
        bits.append("different street address")
    if not s["same_city"]:
        bits.append("different city/state")
    if not s["phone"]:
        bits.append("different phone")
    return ", ".join(bits) + f"; name similarity {s['name_similarity']:.0%}"
