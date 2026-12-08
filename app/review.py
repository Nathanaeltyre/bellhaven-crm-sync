"""Local review app. Nothing writes to the CRM except the Approve button.

    CRM_API_TOKEN=... python -m app.review      # http://127.0.0.1:5050

Views
  /           Queue, grouped by priority (wrong or missing owner first), with the summary numbers on top
  /sweep      One decision at a time, highest priority first. Keys: A approve, R reject, S skip
  /portfolio  The corrected CRM: Bellhaven -> facilities by state -> records merged into each
  /log        Decision log (D001...), exportable as markdown at /log.md
  /dropped    Differences that don't need a decision, each with its reason
Approved field changes can be undone from the Approved tab (restores the CRM, reopens the decision).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from flask import Flask, Response, abort, redirect, render_template_string, request, url_for

from pipeline import signals, store
from app import present
from app.templates import BASE, DROPPED, LOG, PORTFOLIO, QUEUE, SWEEP
from pipeline.apply import _same, apply_actions
from pipeline.config import API_TOKEN, DATA_DIR, ROOT, SITE_BASE
from pipeline.crm import CRM

app = Flask(__name__)
CRM_BROWSER = f"{SITE_BASE}/crm/{API_TOKEN}/accounts"

KIND_LABEL = {"chow": "Change of ownership", "sold": "Sold to another company", "reparent": "Move to Bellhaven",
              "duplicate": "Duplicate", "create": "New account", "orphan": "No longer listed", "update": "Update details",
              "correction": "Correction"}
TIER = {1: ("Priority 1", "Wrong or missing owner", "Sales routing and billing both depend on these links."),
        2: ("Priority 2", "Duplicates and departures", "Extra copies, and accounts Bellhaven no longer lists."),
        3: ("Priority 3", "Outdated names and addresses", "Harder to find, and harder to match on the next run."),
        4: ("Priority 4", "Phone numbers", "Only when a second source confirms the new number.")}
FIELD_LABEL = {"billing_street": "Street", "billing_city": "City", "billing_state": "State", "billing_zip": "Zip",
               "care_type": "Care type", "parent_id": "Parent", "name": "Name", "phone": "Phone", "status": "Status",
               "note": "Note", "chow_current_account": "CHOW → current", "duplicate_of_account": "Duplicate of",
               "account_id": "Account"}

_cache: dict = {}


def crm_accounts(fresh=False):
    if fresh or time.time() - _cache.get("t", 0) > 20:
        _cache.update(t=time.time(), a=CRM().accounts())
    return _cache["a"]


def rows(status=None):
    con = store.connect()
    q = "SELECT * FROM proposals" + (" WHERE status=?" if status else "")
    out = signals.loads([dict(r) for r in con.execute(q, (status,) if status else ())])
    out.sort(key=lambda r: (r["priority"] or 9, r["kind"], r["title"]))
    return out


def ctx(**kw):
    con = store.connect()
    last = con.execute("SELECT * FROM runs ORDER BY run_id DESC LIMIT 1").fetchone()
    last = dict(last) if last else None
    counts = {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM proposals GROUP BY status")}
    counts["dropped"] = con.execute("SELECT COUNT(*) FROM dropped WHERE run_id=?",
                                    (last["run_id"] if last else 0,)).fetchone()[0]
    locs = json.loads((DATA_DIR / "locations.json").read_text()) if (DATA_DIR / "locations.json").exists() else []
    administrators = {loc["slug"]: loc.get("administrator") for loc in locs}
    accts = crm_accounts()
    sig = signals.compute(accts, locs, rows(), last)
    names = {a["account_id"]: a["name"] for a in accts}
    return dict(last=last, counts=counts, signals=sig, names=names, administrators=administrators, explain=present.explain,
                compare=present.compare, steps=present.steps, short_parent=present.short_parent, title=present.title, outcome=present.outcome, basis=present.basis, undoable=undoable, KIND_LABEL=KIND_LABEL, TIER=TIER, FIELD_LABEL=FIELD_LABEL,
                crm=CRM_BROWSER, msg=request.args.get("msg"), err=request.args.get("err"), **kw)


def page(body, **kw):
    return render_template_string(BASE.replace("{BODY}", body), **ctx(**kw))


@app.route("/")
def index():
    tab = request.args.get("tab", "pending")
    items = rows(None if tab == "all" else tab)
    groups = {}
    for r in items:
        groups.setdefault(r["priority"] or 4, []).append(r)
    return page(QUEUE, tab=tab, groups=groups, view="queue")


@app.route("/sweep")
def sweep():
    items = rows("pending")
    i = min(int(request.args.get("i", 0)), max(len(items) - 1, 0))
    return page(SWEEP, item=items[i] if items else None, i=i, total=len(items), view="sweep")


@app.route("/portfolio")
def portfolio():
    return page(PORTFOLIO, p=signals.portfolio(crm_accounts(fresh=True), rows()), view="portfolio")


def decided():
    out = [r for r in rows() if r["status"] in ("approved", "rejected")]
    out.sort(key=lambda r: r["decided_at"] or "")
    for n, r in enumerate(out, 1):
        r["d"] = f"D{n:03d}"
    return out


@app.route("/log")
def log():
    return page(LOG, items=decided(), view="log")


@app.route("/log.md")
def log_md():
    lines = ["# Bellhaven sync: decision log", ""]
    for r in decided():
        lines += [f"## {r['d']} · {r['status'].upper()} · {present.title(r)}",
                  f"- Decided: {r['decided_at']}  ", f"- Kind: {KIND_LABEL.get(r['kind'])} (P{r['priority']})  ",
                  f"- Why: {r['summary']}  "]
        if r["reviewer_note"]:
            lines.append(f"- Reviewer note: {r['reviewer_note']}  ")
        lines.append("")
    return Response("\n".join(lines), mimetype="text/markdown")


@app.route("/dropped")
def dropped():
    con = store.connect()
    last = con.execute("SELECT MAX(run_id) FROM runs").fetchone()[0]
    items = [dict(r) for r in con.execute("SELECT * FROM dropped WHERE run_id=?", (last,))]
    return page(DROPPED, items=items, view="dropped")


@app.post("/decide/<path:key>")
def decide(key):
    back = request.form.get("back") or url_for("index")
    con = store.connect()
    row = con.execute("SELECT * FROM proposals WHERE key=?", (key,)).fetchone()
    if not row:
        abort(404)
    sep = "&" if "?" in back else "?"
    if row["status"] not in ("pending", "failed"):
        return redirect(f"{back}{sep}err=Already decided.")
    note = request.form.get("note", "").strip()
    if request.form["decision"] == "reject":
        con.execute("UPDATE proposals SET status='rejected', decided_at=?, reviewer_note=? WHERE key=?",
                    (store.now(), note, key))
        con.commit()
        return redirect(f"{back}{sep}msg=Rejected. Logged with your note.")
    try:
        result = apply_actions(CRM(), json.loads(row["actions"]))
    except Exception as e:  # surfaced, never swallowed; the item stays retryable
        con.execute("UPDATE proposals SET status='failed', result=? WHERE key=?", (json.dumps({"error": str(e)}), key))
        con.commit()
        return redirect(f"{back}{sep}err=Failed: {e}")
    con.execute("UPDATE proposals SET status='approved', decided_at=?, reviewer_note=?, result=? WHERE key=?",
                (store.now(), note, json.dumps(result), key))
    con.commit()
    _cache.clear()
    return redirect(f"{back}{sep}msg=Approved. The change is in the CRM now.")


def undoable(r) -> bool:
    """Only plain field changes can be undone: every step recorded what it replaced."""
    return r["status"] == "approved" and all(a["op"] == "patch" and a.get("expect") for a in r["actions"])


@app.post("/undo/<path:key>")
def undo(key):
    """Put the CRM back exactly as it was before an approval, and return the decision to the queue."""
    con = store.connect()
    row = con.execute("SELECT * FROM proposals WHERE key=?", (key,)).fetchone()
    if not row:
        abort(404)
    r = signals.loads([dict(row)])[0]
    if not undoable(r):
        return redirect(url_for("index", tab="approved", err="This one can't be undone automatically."))
    crm, writes = CRM(), []
    for a in r["actions"]:
        cur = crm.get_account(a["account_id"])
        if any(not _same(k, cur.get(k), v) for k, v in a["fields"].items()):
            return redirect(url_for("index", tab="approved", err="The CRM changed after this approval; undo it by hand."))
        before = dict(a["expect"])
        if "note" in a["fields"]:  # the note we added was the last line; restore what was there
            before["note"] = a["fields"]["note"].rpartition("\n")[0]
        writes.append((a["account_id"], before))
    for account_id, before in writes:
        crm.patch_account(account_id, before)
    con.execute("UPDATE proposals SET status='pending', decided_at=NULL, reviewer_note=NULL, result=NULL,"
                " reopened_at=? WHERE key=?", (store.now(), key))
    con.commit()
    _cache.clear()
    return redirect(url_for("index", msg="Undone. The CRM is back to what it was, and the decision is open again."))


@app.post("/run")
def run_pipeline():
    out = subprocess.run([sys.executable, "-m", "pipeline.run"], cwd=ROOT, capture_output=True, text=True,
                         env=os.environ.copy())
    if out.returncode:
        return redirect(url_for("index", err=out.stderr[-400:]))
    s = json.loads(out.stdout)
    _cache.clear()
    return redirect(url_for("index", msg=f"Run #{s['run_id']} done: {s['new']} new to review, {s['already_known']} already decided or waiting, "
                                         f"{s['superseded']} no longer needed, {s['dropped']} skipped"))



if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)), debug=False)
