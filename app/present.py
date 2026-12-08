"""Turns a stored proposal into what a reviewer needs to decide fast:
what's wrong, what the fix is, why this fix (evidence checklist + rule), what rejecting costs,
a side-by-side comparison with only the wrong cells lit, and plain-language steps for Approve.

Pure presentation: works on any stored proposal, never changes keys or actions.
"""
from __future__ import annotations

from pipeline.matcher import PARENT_SUFFIX
from pipeline.normalize import is_po_box


def short_parent(name: str) -> str:
    return (name or "").replace(f" {PARENT_SUFFIX}", "").replace(PARENT_SUFFIX, "").strip() or "No parent"


def money(n) -> str:
    return f"${(n or 0):,}"


def explain(r: dict) -> dict:
    e, k = r["evidence"], r["kind"]
    acct = e.get("crm_account") or e.get("duplicate_account") or {}
    web = e.get("website") if isinstance(e.get("website"), dict) else None
    parent = short_parent(acct.get("parent", ""))
    signals = e.get("match_signals", [])
    addr_ok = any("street address" in s for s in signals)
    phone_ok = any(s == "phone matches" for s in signals)
    where = (", ".join(web["found_on"]) if web else "")
    checks: list[str] = []
    if web:
        checks.append(f"Bellhaven lists it on their own site ({where})")
    if addr_ok:
        checks.append("Same street address as the CRM account (abbreviations normalized)")
    if phone_ok:
        checks.append("Same phone number")
    bc = e.get("billing_check")

    if k == "chow":
        problems = [("Wrong owner", f"CRM says {parent}; Bellhaven runs it now"),
                    ("Billing history", f"{money(bc['lifetime_revenue'])} billed, {money(bc['outstanding_ar'])} still unpaid")]
        fix = "Open a new Bellhaven account and link the old one to it. The old account stays exactly as it is."
        checks += [f"Has billed {money(bc['lifetime_revenue'])}", f"Still owes {money(bc['outstanding_ar'])}"]
        rule = "Billing rule: an account that has billed and still owes money keeps its owner. The new owner gets a new account, linked to it."
        risk = (f"Reps keep sending contracts to {parent}. Moving the old account instead would cut billing off "
                f"from {money(bc['outstanding_ar'])} it's still collecting.")
    elif k == "reparent":
        problems = [("Wrong parent", f"CRM says {parent}; Bellhaven runs it now")]
        if e.get("field_changes"):
            problems.append(("Stale details", ", ".join(_flabel(f) for f in e["field_changes"] if f != "parent_id")))
        fix = "Move this account under Bellhaven and keep its history."
        checks.append(f"Unpaid balance is {money(bc['outstanding_ar'])}, so the account can move as-is")
        rule = "Billing rule: with nothing billed or nothing owed, move the existing account to its new owner."
        risk = f"Sales treats it as {parent if parent != 'No parent' else 'independent'} and skips Bellhaven's corporate sign-off."
    elif k == "create":
        problems = [("Missing from CRM", "Bellhaven operates it; no account exists at this address")]
        fix = "Create the account under Bellhaven with the website's details."
        nm = e.get("near_misses", [])
        checks.append("No CRM account at this street address")
        for a in nm:
            checks.append(f"Ruled out {a['name']} ({short_parent(a['parent'])}): {a['why_not']}")
        rule = "Matching rule: no account at the address, and no same-city account with the same phone or name, means a new facility."
        risk = "Reps can't see the facility, so nobody sells to it or fills its shifts."
    elif k == "duplicate" and e.get("surviving_account"):
        s = e["surviving_account"]
        problems = [("Duplicate record", f"Same facility as {s['name']}")]
        fix = f"Merge into {s['name']} ({short_parent(s['parent'])}): mark this copy Inactive and point it to the one that stays."
        if acct.get("contacts"):
            n = acct["contacts"]
            fix += f" Move its {n} contact{'s' if n != 1 else ''} over."
        checks.append(f"The one that stays {_why_survivor(acct, s)}")
        rule = "One facility, one active record. Extra copies go Inactive and point to the record that stays."
        risk = "Calls, contacts and history split across two records, and reps can work the wrong one."
    elif k == "duplicate":  # sold, no billing lock
        cur = e.get("current_owner_evidence", {})
        problems = [("Left Bellhaven", f"Not on their site; {short_parent(cur.get('parent'))} has the address")]
        fix = f"Mark this stale copy Inactive, pointing to {cur.get('name')}."
        checks += ["The website check found every listed facility, so this one is really gone", f"{cur.get('name')} is at the same address"]
        rule = "Billing rule: nothing owed, so the old record becomes a duplicate of the new owner's account."
        risk = "Reps call Bellhaven corporate about a facility Bellhaven no longer runs."
    elif k == "sold":
        cur = e.get("current_owner_evidence", {})
        problems = [("Left Bellhaven", f"Now {cur.get('name')} under {short_parent(cur.get('parent'))}"),
                    ("Billing history", f"{money(bc['outstanding_ar'])} still unpaid on this account")]
        fix = f"Keep this account as-is; link it to {cur.get('name')} as the current account."
        checks += ["The website check found every listed facility, so this one is really gone",
                   f"{cur.get('name')} already exists at the same address",
                   f"Still owes {money(bc['outstanding_ar'])}"]
        rule = "Billing rule: keep the old account for collections and link it to the new owner's account, which already exists."
        risk = "Reps keep calling Bellhaven about it, and billing loses track of who owns the unpaid balance."
    elif k == "orphan":
        problems = [("No longer listed", "Not on Bellhaven's site, but still linked to Bellhaven in the CRM")]
        fix = "Mark it Needs Review and remove the Bellhaven link. A note records that it used to be Bellhaven's."
        checks += ["The website check found every listed facility, so this one is really gone",
                   "No other company has an account at this address",
                   f"Unpaid balance is {money(acct.get('outstanding_ar'))}, so the link can change"]
        rule = "Unknown new owner: don't guess. Flag it for a person, and stop pointing reps at the wrong company."
        risk = "Reps keep sending contracts to Bellhaven for a facility it no longer appears to run."
    else:  # update
        fc = e.get("field_changes", {})
        problems = [(_flabel(f), f"{c['from'] or 'blank'} → {c['to']}") for f, c in fc.items()]
        fix = "Match the CRM to Bellhaven's published details."
        if e.get("phone_basis"):
            checks.append(e["phone_basis"])
        street = fc.get("billing_street")
        if street and is_po_box(street["from"]):
            call = ("The CRM holds a PO box in the billing address. That can be correct even though the building "
                    "is elsewhere. Approve only if invoices should go to the street address.")
            rule = "The website shows where the building is. It doesn't say where invoices go."
            risk = "Nothing breaks. The CRM keeps the PO box, and the account still matches by phone and name."
            return {"problems": problems, "fix": "Replace the PO box with the website's street address.",
                    "checks": checks, "rule": rule, "risk": risk, "call": call}
        rule = "Names and addresses follow Bellhaven's website. Phone numbers change only when a second source agrees."
        risk = "Reps work from outdated details, and the next run has a harder time matching."
    return {"problems": problems, "fix": fix, "checks": checks, "rule": rule, "risk": risk}


def _why_survivor(loser: dict, s: dict) -> str:
    if "Bellhaven" in s.get("parent", "") and "Bellhaven" not in loser.get("parent", ""):
        return "is already under Bellhaven"
    if s.get("lifetime_revenue", 0) > loser.get("lifetime_revenue", 0):
        return "has the billing history"
    if s.get("contacts", 0) > loser.get("contacts", 0):
        return "has the contacts"
    return "has the matching phone number" if s.get("phone") else "is the older record"


FIELD = {"billing_street": "Street", "billing_city": "City", "billing_state": "State", "billing_zip": "Zip",
         "care_type": "Care type", "parent_id": "Parent", "name": "Name", "phone": "Phone", "status": "Status"}


def _flabel(f):
    return FIELD.get(f, f)


def compare(r: dict) -> dict:
    """Side-by-side rows. state: 'bad' (wrong, lit raspberry), 'ok' (matches), '' (context)."""
    e, k = r["evidence"], r["kind"]
    web = e.get("website") if isinstance(e.get("website"), dict) else None
    fc = e.get("field_changes", {})
    if k == "duplicate" and e.get("surviving_account"):
        L, R = e["duplicate_account"], e["surviving_account"]
        return {"left": "This copy", "right": "The one that stays", "website_side": "", "rows": [
            ("Account", L["name"], R["name"], ""), ("Parent", short_parent(L["parent"]), short_parent(R["parent"]),
                                                    "bad" if L["parent"] != R["parent"] else "ok"),
            ("Address", L["address"], R["address"], "ok"), ("Status", L["status"], R["status"], ""),
            ("Billed · unpaid", f"{money(L['lifetime_revenue'])} · {money(L['outstanding_ar'])}",
             f"{money(R['lifetime_revenue'])} · {money(R['outstanding_ar'])}", ""),
            ("Contacts", str(L["contacts"]), str(R["contacts"]), "")]}
    crm = e.get("crm_account")
    if k in ("sold", "orphan") or (k == "duplicate" and e.get("current_owner_evidence")):
        cur = e.get("current_owner_evidence")
        return {"left": "CRM today", "right": "Current owner's account" if cur else "Website",
                "website_side": "" if cur else "right", "rows": [
            ("Account", crm["name"], cur["name"] if cur else "Not listed", "bad" if not cur else ""),
            ("Parent", short_parent(crm["parent"]), short_parent(cur["parent"]) if cur else "Unknown", "bad"),
            ("Address", crm["address"], cur["address"] if cur else "—", "ok" if cur else ""),
            ("Billed · unpaid", f"{money(crm['lifetime_revenue'])} · {money(crm['outstanding_ar'])}",
             f"{money(cur['lifetime_revenue'])} · {money(cur['outstanding_ar'])}" if cur else "—", "")]}
    if k == "create":
        nm = (e.get("near_misses") or [None])[0]
        return {"left": "Website", "right": "Closest CRM account (ruled out)" if nm else "CRM",
                "website_side": "left", "rows": [
            ("Name", web["name"], nm["name"] if nm else "No account", "bad"),
            ("Parent", "Bellhaven", short_parent(nm["parent"]) if nm else "—", "bad" if nm else ""),
            ("Address", web["address"], nm["address"] if nm else "—", "bad" if nm else ""),
            ("Phone", web["phone"], nm["phone"] if nm else "—", "bad" if nm else ""),
            ("Care", ", ".join(web["care_offerings"]), nm["care_type"] if nm else "—", "")]}
    if not (web and crm):
        return {"left": "Website", "right": "CRM today", "website_side": "left", "rows": []}

    def st(*fields):
        return "bad" if any(f in fc for f in fields) else "ok"
    parent_bad = "Bellhaven" not in crm["parent"]
    return {"left": "Bellhaven's website", "right": "CRM today", "website_side": "left", "rows": [
        ("Name", web["name"], crm["name"], st("name")),
        ("Parent", "Bellhaven", short_parent(crm["parent"]), "bad" if parent_bad else "ok"),
        ("Address", web["address"], crm["address"], st("billing_street", "billing_city", "billing_state", "billing_zip")),
        ("Phone", web["phone"], crm["phone"], st("phone")),
        ("Care", ", ".join(web["care_offerings"]), crm["care_type"], st("care_type")),
        ("Billed · unpaid", "", f"{money(crm['lifetime_revenue'])} · {money(crm['outstanding_ar'])}",
         "money" if crm["outstanding_ar"] else "")]}


def steps(r: dict, names: dict[str, str]) -> list[str]:
    out = []
    for op in r["actions"]:
        f = op.get("fields", {})
        nm = names.get(op.get("account_id"), op.get("account_id"))
        if op["op"] == "create":
            out.append(f"Create “{f['name']}” under {short_parent(names.get(f.get('parent_id'), 'Bellhaven'))} "
                       f"at {f.get('billing_street')}, {f.get('billing_city')}")
        elif op["op"] == "patch_contact":
            out.append(f"Move contact {op['contact_id']} to {names.get(f['account_id'], f['account_id'])}")
        elif set(f) == {"chow_current_account"}:
            tgt = "the new account" if f["chow_current_account"] == "$new" else names.get(f["chow_current_account"], f["chow_current_account"])
            out.append(f"On “{nm}”, set the change-of-ownership link to {tgt}. Nothing else on it changes")
        else:
            bits = []
            for key, v in f.items():
                if key == "note":
                    continue
                if key == "parent_id":
                    bits.append("parent → " + (short_parent(names.get(v, v)) if v else "none"))
                elif key == "duplicate_of_account":
                    bits.append(f"duplicate of “{names.get(v, v)}”")
                else:
                    bits.append(f"{_flabel(key).lower()} → {v}")
            out.append(f"Update “{nm}”: " + ", ".join(bits) + (" (+ tagged audit note)" if "note" in f else ""))
    return out


def title(r: dict) -> str:
    """Plain-language card title, built from evidence so stored titles never need to change."""
    e, k = r["evidence"], r["kind"]
    a = e.get("crm_account") or {}
    web = e.get("website") if isinstance(e.get("website"), dict) else {}
    if k == "chow":
        return f"{a.get('name')}: {short_parent(a.get('parent'))} → Bellhaven"
    if k == "reparent":
        rn = f" (renamed {web.get('name')})" if web and web.get("name") != a.get("name") else ""
        return f"{a.get('name')}: {short_parent(a.get('parent'))} → Bellhaven{rn}"
    if k == "create":
        return f"{web.get('name')}, {web.get('address', '').split(', ')[-2] if web else ''}"
    if k == "duplicate" and e.get("surviving_account"):
        d, s = e["duplicate_account"], e["surviving_account"]
        if d["name"] == s["name"]:
            return f"{d['name']}: two records, one facility ({d['address'].split(',')[0]} / {s['address'].split(',')[0]})"
        return f"{d['name']} ({short_parent(d['parent'])}) is a copy of {s['name']}"
    if k in ("sold", "duplicate"):
        cur = e.get("current_owner_evidence", {})
        return f"{a.get('name')} → {cur.get('name')} ({short_parent(cur.get('parent'))})"
    if k == "orphan":
        return f"{a.get('name')}, {a.get('address', '').split(', ')[-2]}"
    fc = e.get("field_changes", {})
    if k == "correction":
        return f"{a.get('name')}: phone restored to the CRM's original number"
    return f"{a.get('name')}: update " + ", ".join(_flabel(f).lower() for f in fc)


def outcome(o: str) -> str:
    return {"CHOW": "Change of ownership", "re-parent in place": "Move the account as-is",
            "CHOW to the existing account": "Link to the new owner's account",
            "mark as duplicate": "Mark as a duplicate"}.get(o, o)


def basis(r: dict) -> str:
    """What the confidence is actually about: how sure we are these records are the same facility."""
    e, k = r["evidence"], r["kind"]
    sig = e.get("match_signals", [])
    if k == "create":
        return "no CRM account at this address"
    if k in ("orphan", "sold") or (k == "duplicate" and e.get("current_owner_evidence")):
        return "website check found every listed facility"
    has_addr = any("street address" in s for s in sig)
    has_phone = "phone matches" in sig
    if has_addr and has_phone:
        return "same facility: address + phone match"
    if has_addr:
        return "same facility: address match"
    return "same facility: phone + name match, check address"
