"""Execute an approved proposal against the CRM. Only the review app calls this."""
from __future__ import annotations

import json

from .crm import CRM
from .normalize import digits, norm_street


def _same(field: str, current, expected) -> bool:
    if field == "billing_street":
        return norm_street(current or "") == norm_street(expected or "")
    if field == "phone":
        return digits(current) == digits(expected)
    return (current or "") == (expected or "")


def apply_actions(crm: CRM, actions: list[dict]) -> list[dict]:
    """Run ops in order. Refuses to write if the CRM drifted from what the reviewer saw."""
    # Pre-flight every precondition before the first write, so a stale proposal changes nothing.
    for a in actions:
        if a["op"] == "patch" and a.get("expect"):
            cur = crm.get_account(a["account_id"])
            drift = {k: {"expected": v, "now": cur.get(k)} for k, v in a["expect"].items() if not _same(k, cur.get(k), v)}
            if drift:
                raise RuntimeError(f"CRM changed since this was proposed ({a['account_id']}): {json.dumps(drift)}. "
                                   "Re-run the pipeline to get a fresh proposal.")

    refs: dict[str, str] = {}
    log = []
    for a in actions:
        if a["op"] == "create":
            f = a["fields"]
            # Idempotent create: if a previous attempt already made it, reuse it.
            existing = [x for x in crm.accounts()
                        if x["name"] == f["name"] and x["parent_id"] == f.get("parent_id")
                        and norm_street(x["billing_street"]) == norm_street(f.get("billing_street", ""))]
            if existing:
                refs[a["ref"]] = existing[0]["account_id"]
                log.append({"op": "create", "reused": existing[0]["account_id"]})
                continue
            res = crm.create_account(f)
            new_id = res.get("account_id") or res.get("data", {}).get("account_id")
            refs[a["ref"]] = new_id
            log.append({"op": "create", "account_id": new_id, "name": f["name"]})
        elif a["op"] == "patch":
            fields = {k: (refs[v[1:]] if isinstance(v, str) and v.startswith("$") else v)
                      for k, v in a["fields"].items()}
            crm.patch_account(a["account_id"], fields)
            log.append({"op": "patch", "account_id": a["account_id"], "fields": fields})
        elif a["op"] == "patch_contact":
            crm.patch_contact(a["contact_id"], a["fields"])
            log.append({"op": "patch_contact", "contact_id": a["contact_id"], "fields": a["fields"]})
    return log
