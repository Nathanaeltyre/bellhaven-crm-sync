"""Local review app. Nothing writes to the CRM except the Approve button.

    CRM_API_TOKEN=... python -m app.review      # http://127.0.0.1:5050

Views
  /           Queue, grouped by priority (roots + money first), with the portfolio signals on top
  /sweep      One decision at a time, highest priority first. Keys: A approve, R reject, S skip
  /portfolio  The corrected CRM as a hierarchy: Bellhaven -> facilities by state -> folded history
  /log        Decision log (D001...), exportable as markdown at /log.md
  /dropped    Findings the pipeline judged not worth a reviewer's time, each with its reason
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from flask import Flask, Response, abort, redirect, render_template_string, request, url_for

from pipeline import signals, store
from pipeline.apply import apply_actions
from pipeline.config import API_TOKEN, DATA_DIR, ROOT, SITE_BASE
from pipeline.crm import CRM

app = Flask(__name__)
CRM_BROWSER = f"{SITE_BASE}/crm/{API_TOKEN}/accounts"

KIND_LABEL = {"chow": "Change of ownership", "sold": "Sold · CHOW", "reparent": "Re-parent",
              "duplicate": "Duplicate", "create": "New account", "orphan": "Stray", "update": "Field update"}
TIER = {1: ("P1", "Roots + money", "Wrong or missing parent links. Sales routing and billing depend on these."),
        2: ("P2", "Split and stray records", "Copies and leftovers that send reps to the wrong record or corporate office."),
        3: ("P3", "Identity", "Stale names and addresses that make accounts hard to find and re-match."),
        4: ("P4", "Contact details", "Stale phone numbers on correctly linked accounts.")}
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
    sig = signals.compute(crm_accounts(), locs, rows(), last)
    return dict(last=last, counts=counts, signals=sig, KIND_LABEL=KIND_LABEL, TIER=TIER, FIELD_LABEL=FIELD_LABEL,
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
        lines += [f"## {r['d']} · {r['status'].upper()} · {r['title']}",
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
        return redirect(f"{back}{sep}msg=Rejected: {row['title']}")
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
    return redirect(f"{back}{sep}msg=Approved and written to the CRM: {row['title']}")


@app.post("/run")
def run_pipeline():
    out = subprocess.run([sys.executable, "-m", "pipeline.run"], cwd=ROOT, capture_output=True, text=True,
                         env=os.environ.copy())
    if out.returncode:
        return redirect(url_for("index", err=out.stderr[-400:]))
    s = json.loads(out.stdout)
    _cache.clear()
    return redirect(url_for("index", msg=f"Run #{s['run_id']}: {s['new']} new · {s['already_known']} already known "
                                         f"· {s['superseded']} superseded · {s['dropped']} dropped"))


BASE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Bellhaven sync</title>
<style>
:root{--ink:#17201d;--mute:#5f6b66;--line:#e2e7e4;--bg:#f5f7f6;--card:#fff;
--mint:#2f9e7a;--mint-bg:#e3f5ee;--red:#c2412d;--red-bg:#fbe7e2;--amber:#a86a0c;--amber-bg:#fdf1dc;--deep:#183a31}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 -apple-system,"Segoe UI",Inter,sans-serif;color:var(--ink);background:var(--bg)}
h1,h2,h3,p,.tile .d{text-wrap:balance}
header{background:var(--deep);color:#fff;padding:10px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header .brand{font-weight:700;font-size:15px;letter-spacing:.01em}header .brand span{color:#8fe3c4}
header nav{display:flex;gap:2px;flex:1}header nav a{color:#cfe3dc;text-decoration:none;padding:5px 10px;border-radius:4px;font-size:13px}
header nav a.on,header nav a:hover{background:rgba(255,255,255,.12);color:#fff}
header .meta{font-size:12px;color:#a9c4ba}header button{background:#8fe3c4;color:var(--deep);border:0;border-radius:4px;padding:6px 12px;font-weight:700;cursor:pointer}
.signals{display:grid;grid-template-columns:1.7fr 1.3fr repeat(5,1fr);gap:8px;padding:12px 20px 4px}
.tile{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:6px;padding:8px 12px;min-width:0}
.tile .l{font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--mute);font-weight:600}
.tile .v{font-size:22px;font-weight:700;line-height:1.2;font-variant-numeric:tabular-nums}.tile .d{font-size:12px;color:var(--mute)}
.tile.roots .v{font-size:28px}.tile.healthy{border-left-color:var(--mint)}.tile.healthy .v{color:var(--mint)}
.tile.error{border-left-color:var(--red)}.tile.error .v{color:var(--red)}.tile.money{border-left-color:var(--amber)}.tile.money .v{color:var(--amber)}
.bar{height:5px;background:var(--red-bg);border-radius:3px;margin-top:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--mint)}
main{padding:4px 20px 40px}.flash{margin:8px 0;padding:8px 12px;border-radius:4px;background:var(--mint-bg)}.flash.err{background:var(--red-bg)}
.tabs{display:flex;gap:4px;margin:8px 0}.tabs a{padding:4px 10px;border-radius:12px;text-decoration:none;color:var(--mute);font-size:13px;border:1px solid var(--line);background:#fff}
.tabs a.on{background:var(--deep);color:#fff;border-color:var(--deep)}
.tier{display:flex;gap:10px;align-items:baseline;margin:16px 0 4px;border-bottom:2px solid var(--line);padding-bottom:4px;flex-wrap:wrap}
.tier b{font-size:13px;background:var(--deep);color:#fff;border-radius:3px;padding:1px 6px}.tier h2{margin:0;font-size:15px}.tier span{color:var(--mute);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;margin:8px 0;padding:12px 14px}
.top{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.top h3{font-size:15px;margin:0;flex:1;min-width:260px}
.pill{font-size:11px;font-weight:700;padding:2px 8px;border-radius:10px;background:#eef1ef;color:var(--mute);white-space:nowrap}
.k-chow,.k-sold{background:var(--amber-bg);color:var(--amber)}.k-duplicate,.k-orphan{background:var(--red-bg);color:var(--red)}
.k-create,.k-reparent{background:var(--mint-bg);color:var(--mint)}
.s-approved{background:var(--mint-bg);color:var(--mint)}.s-rejected{background:#eceeed;color:#555}.s-failed{background:var(--red-bg);color:var(--red)}
.summary{margin:6px 0 2px}.impact{font-size:12.5px;color:var(--deep);margin:0 0 4px}.why{font-size:12px;color:var(--mute);margin:0 0 8px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:8px}
.box{border:1px solid var(--line);border-radius:4px;padding:8px 10px;font-size:13px}.box h4{margin:0 0 4px;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--mute)}
.box dl{display:grid;grid-template-columns:max-content 1fr;gap:1px 10px;margin:0}.box dt{color:var(--mute)}.box dd{margin:0;word-break:break-word}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-top:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}th{color:var(--mute);font-weight:500}
.from{color:var(--red);text-decoration:line-through}.to{color:var(--mint);font-weight:700}
.billing{background:var(--amber-bg);border-color:#f0dcb2}.warn{color:var(--red);font-weight:700}
.ops{font-size:12px;color:var(--mute);margin:6px 0 0;padding-left:18px}
.actions{display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap}.actions input{flex:1;min-width:200px;padding:6px 8px;border:1px solid var(--line);border-radius:4px}
button.ok{background:var(--mint);color:#fff;border:0;border-radius:4px;padding:7px 16px;font-weight:700;cursor:pointer}
button.no{background:#fff;color:var(--red);border:1px solid var(--red);border-radius:4px;padding:6px 14px;font-weight:700;cursor:pointer}
.flow{columns:3 360px;column-gap:10px;background:#fff;border:1px solid var(--line);border-radius:6px;padding:6px 12px}
.flow .st{break-after:avoid;font-size:11px;font-weight:700;letter-spacing:.07em;color:var(--mute);margin:8px 0 2px;padding-bottom:2px;border-bottom:2px solid var(--deep)}
.fac{break-inside:avoid;display:flex;gap:8px;padding:5px 0;border-bottom:1px solid var(--line);font-size:13px}
.dot{flex:none;width:9px;height:9px;border-radius:50%;margin-top:5px}.dot.healthy{background:var(--mint)}.dot.pending{background:var(--amber)}.dot.error{background:var(--red)}
a{color:var(--mint)}code{font-size:12px}kbd{font-size:11px;border:1px solid var(--line);border-radius:3px;padding:0 4px;background:#fafafa}
@media(max-width:1100px){.signals{grid-template-columns:repeat(2,1fr)}}
</style></head><body>
<header><div class="brand">Bellhaven <span>↔</span> CRM</div>
<nav><a href="/" class="{{'on' if view=='queue'}}">Queue</a><a href="/sweep" class="{{'on' if view=='sweep'}}">Sweep</a>
<a href="/portfolio" class="{{'on' if view=='portfolio'}}">Portfolio</a><a href="/log" class="{{'on' if view=='log'}}">Decision log</a>
<a href="/dropped" class="{{'on' if view=='dropped'}}">Dropped ({{counts.dropped}})</a><a href="{{crm}}" target="_blank">CRM ↗</a></nav>
<div class="meta">{% if last %}Run #{{last.run_id}} · {{last.started_at[:16].replace('T',' ')}} UTC{% endif %}</div>
<form method="post" action="/run"><button>Run pipeline</button></form></header>
<section class="signals">{% for s in signals %}<div class="tile {{s.key}} {{s.state}}"><div class="l">{{s.label}}</div><div class="v">{{s.value}}</div>
{% if s.pct is defined %}<div class="bar"><i style="width:{{s.pct}}%"></i></div>{% endif %}<div class="d">{{s.detail}}</div></div>{% endfor %}</section>
{% macro card(r, back='/') %}{% set e=r.evidence %}
<div class="card" id="{{r.key}}">
 <div class="top"><span class="pill">P{{r.priority}}</span><span class="pill k-{{r.kind}}">{{KIND_LABEL.get(r.kind,r.kind)}}</span><h3>{{r.title}}</h3>
  <span class="pill">{{r.confidence}} confidence</span>{% if r.status!='pending' %}<span class="pill s-{{r.status}}">{{r.status}}</span>{% endif %}</div>
 <p class="summary">{{r.summary}}</p>{% if r.impact %}<p class="impact">{{r.impact}}</p>{% endif %}
 {% if e.match_signals %}<p class="why"><b>Why matched:</b> {{e.match_signals|join(' · ')}}{% if e.why_this_survivor %}. {{e.why_this_survivor}}{% endif %}</p>{% endif %}
 <div class="grid">
  {% if e.website is mapping %}<div class="box"><h4>Website (source of truth)</h4><dl>
   <dt>Name</dt><dd><a href="{{e.website.url}}" target="_blank">{{e.website.name}}</a></dd><dt>Address</dt><dd>{{e.website.address}}</dd>
   <dt>Phone</dt><dd>{{e.website.phone}}</dd><dt>Care</dt><dd>{{e.website.care_offerings|join(', ')}}</dd><dt>Found on</dt><dd>{{e.website.found_on|join(', ')}}</dd></dl></div>
  {% elif e.website %}<div class="box"><h4>Website</h4>{{e.website}}</div>{% endif %}
  {% for label,k in [('CRM account','crm_account'),('Duplicate account','duplicate_account'),('Surviving account','surviving_account'),('Current owner, same address','current_owner_evidence')] %}
  {% if e[k] %}{% set a=e[k] %}<div class="box"><h4>{{label}}</h4><dl>
   <dt>Account</dt><dd><a href="{{crm}}/{{a.account_id}}" target="_blank">{{a.name}}</a> <code>{{a.account_id}}</code></dd>
   <dt>Parent</dt><dd>{{a.parent}}</dd><dt>Address</dt><dd>{{a.address}}</dd><dt>Phone</dt><dd>{{a.phone}}</dd>
   <dt>Care · status</dt><dd>{{a.care_type}} · {{a.status}}</dd><dt>Revenue · AR</dt><dd>${{'{:,}'.format(a.lifetime_revenue)}} · ${{'{:,}'.format(a.outstanding_ar)}}</dd>
   <dt>Contacts</dt><dd>{{a.contacts}}</dd>{% if a.note %}<dt>Note</dt><dd>{{a.note}}</dd>{% endif %}</dl></div>{% endif %}{% endfor %}
  {% if e.field_changes %}<div class="box"><h4>{{ "Website vs old account (old stays as-is)" if r.kind=="chow" else "Field changes" }}</h4><table>{% for f,c in e.field_changes.items() %}
   <tr><th>{{FIELD_LABEL.get(f,f)}}</th><td><span class="from">{{c['from'] or '∅'}}</span> → <span class="to">{{c['to']}}</span></td></tr>{% endfor %}</table></div>{% endif %}
  {% if e.billing_check %}<div class="box billing"><h4>Billing SOP check</h4><dl>
   <dt>Revenue</dt><dd>${{'{:,}'.format(e.billing_check.lifetime_revenue)}}</dd><dt>Outstanding AR</dt><dd>${{'{:,}'.format(e.billing_check.outstanding_ar)}}</dd>
   <dt>Outcome</dt><dd><b>{{e.billing_check.outcome}}</b></dd></dl></div>{% endif %}
  {% if e.other_accounts_at_this_facility %}<div class="box"><h4>Other accounts at this facility</h4>
   {% for a in e.other_accounts_at_this_facility %}<div><a href="{{crm}}/{{a.account_id}}" target="_blank">{{a.name}}</a> · {{a.parent}}</div>{% endfor %}<div class="why">Each gets its own duplicate proposal.</div></div>{% endif %}
  {% if e.near_misses is defined %}<div class="box"><h4>Closest CRM accounts, ruled out</h4>
   {% for a in e.near_misses %}<div><a href="{{crm}}/{{a.account_id}}" target="_blank">{{a.name}}</a> · {{a.parent}} · {{a.address}}<br><small>{{a.why_not}}</small></div>{% else %}None in the same city or with a similar name.{% endfor %}</div>{% endif %}
 </div>
 {% if e.warning %}<div class="warn">{{e.warning}}</div>{% endif %}
 <ul class="ops">{% for op in r.actions %}<li><b>{{op.op}}</b>{% if op.account_id %} {{op.account_id}}{% endif %}{% if op.contact_id %} contact {{op.contact_id}}{% endif %}:
   {% for k,v in op.fields.items() if k!='note' %}{{FIELD_LABEL.get(k,k)}}=<code>{{ '(the new account above)' if v=='$new' else (v if v!='' else '∅') }}</code>{{', ' if not loop.last}}{% endfor %}{% if op.fields.note %} + tagged note{% endif %}</li>{% endfor %}</ul>
 {% if r.status in ('pending','failed') %}
 <form method="post" action="/decide/{{r.key}}" class="actions"><input type="hidden" name="back" value="{{back}}"><input name="note" placeholder="Reviewer note (optional, goes in the decision log)">
  <button class="ok" name="decision" value="approve">Approve &amp; write</button><button class="no" name="decision" value="reject">Reject</button></form>
 {% if r.result and r.result.error %}<div class="warn">{{r.result.error}}</div>{% endif %}
 {% else %}<p class="why">Decided {{r.decided_at}}{% if r.reviewer_note %} · “{{r.reviewer_note}}”{% endif %}</p>{% endif %}
</div>{% endmacro %}
<main>{% if msg %}<div class="flash">{{msg}}</div>{% endif %}{% if err %}<div class="flash err">{{err}}</div>{% endif %}
{BODY}</main>
</body></html>"""

QUEUE = r"""<div class="tabs">{% for t,l in [('pending','Pending'),('approved','Approved'),('rejected','Rejected'),('failed','Failed'),('superseded','Superseded'),('all','All')] %}
<a href="/?tab={{t}}" class="{{'on' if tab==t}}">{{l}}{% if t!='all' %} {{counts.get(t,0)}}{% endif %}</a>{% endfor %}</div>
{% if not groups %}<div class="card">Nothing here.{% if tab=='pending' %} The queue is clear.{% endif %}</div>{% endif %}
{% for tier, items in groups|dictsort %}<div class="tier"><b>{{TIER[tier][0]}}</b><h2>{{TIER[tier][1]}}</h2><span>{{TIER[tier][2]}} · {{items|length}}</span></div>
{% for r in items %}{{ card(r, '/?tab=' ~ tab) }}{% endfor %}{% endfor %}"""

SWEEP = r"""{% if item %}<div class="tier"><b>{{i+1}} of {{total}}</b><h2>{{TIER[item.priority][1]}}</h2>
<span>One decision at a time, highest priority first · <kbd>A</kbd> approve · <kbd>R</kbd> reject · <kbd>S</kbd> skip</span></div>
{{ card(item, '/sweep?i=' ~ i) }}
<script>document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;const f=document.querySelector('form.actions');
if(e.key==='a'&&f){f.querySelector('button.ok').click()}if(e.key==='r'&&f){f.querySelector('button.no').click()}
if(e.key==='s'){location='/sweep?i={{ (i+1) % total }}'}});</script>
{% else %}<div class="card">Sweep complete. Nothing is waiting on a decision. <a href="/portfolio">See the corrected portfolio →</a></div>{% endif %}"""

PORTFOLIO = r"""<div class="tier"><b>Parent</b><h2>{{p.parent.name}}</h2>
<span>{{p.count}} active facilities · ${{'{:,}'.format(p.revenue)}} lifetime revenue · ${{'{:,}'.format(p.ar)}} open AR ·
<a href="{{crm}}/{{p.parent.account_id}}" target="_blank">{{p.parent.account_id}}</a></span></div>
<div class="flow">{% for st, fs in p.by_state|dictsort %}<div class="st">{{st}} · {{fs|length}}</div>
{% for f in fs %}<div class="fac"><span class="dot {{f.health}}" title="{{f.health}}"></span><div>
<a href="{{crm}}/{{f.account_id}}" target="_blank"><b>{{f.name}}</b></a>{% for t in f.tags %} <span class="pill {{ 'k-chow' if 'CHOW' in t else 'k-create' }}">{{t}}</span>{% endfor %}
<br><small>{{f.billing_city}} · {{f.care_type}}{% if f.outstanding_ar %} · <span style="color:var(--amber)">${{'{:,}'.format(f.outstanding_ar)}} AR</span>{% endif %}</small>
{% for pd in f.pending %}<br><small style="color:var(--amber)">pending: {{pd}}</small>{% endfor %}
{% for h in f.history %}<br><small style="color:var(--mute)">↳ folded {{h.why}}: <a href="{{crm}}/{{h.account_id}}" target="_blank">{{h.name}}</a> ({{h.parent_name.replace(' (Parent Account)','') or 'no parent'}}, {{h.status}})</small>{% endfor %}
</div></div>{% endfor %}{% endfor %}</div>
{% if p.departed %}<div class="tier"><b>Out</b><h2>Left the Bellhaven portfolio</h2><span>Kept for history; not routed through Bellhaven corporate.</span></div>
<div class="card"><table>{% for a in p.departed %}<tr><td><span class="pill k-orphan">{{ 'sold' if a.now else 'stray' }}</span></td>
<td><a href="{{crm}}/{{a.account_id}}" target="_blank">{{a.name}}</a> · {{a.billing_city}}, {{a.billing_state}}</td>
<td>{% if a.now %}now <a href="{{crm}}/{{a.now.account_id}}" target="_blank">{{a.now.name}}</a> under {{a.now.parent_name.replace(' (Parent Account)','')}}{% else %}{{a.status}}: owner unknown, flagged for review{% endif %}</td>
<td>${{'{:,}'.format(a.outstanding_ar)}} AR</td></tr>{% endfor %}</table></div>{% endif %}"""

LOG = r"""<div class="tier"><b>{{items|length}}</b><h2>Decision log</h2><span>Every approve and reject, in order. <a href="/log.md">Export markdown</a></span></div>
{% for r in items|reverse %}<div class="card" style="padding:8px 12px"><div class="top"><span class="pill">{{r.d}}</span><span class="pill s-{{r.status}}">{{r.status}}</span>
<span class="pill k-{{r.kind}}">{{KIND_LABEL.get(r.kind)}}</span><h3 style="font-size:14px">{{r.title}}</h3><span class="why">{{r.decided_at}}</span></div>
{% if r.reviewer_note %}<p class="why" style="margin:4px 0 0">“{{r.reviewer_note}}”</p>{% endif %}</div>{% else %}<div class="card">No decisions yet.</div>{% endfor %}"""

DROPPED = r"""<div class="tier"><b>{{items|length}}</b><h2>Dropped findings</h2><span>Noticed, judged not worth a reviewer's time, logged with the reason so the call is auditable.</span></div>
<div class="card"><table><tr><th>Finding</th><th>Why it was dropped</th><th>Account</th></tr>
{% for d in items %}<tr><td>{{d.finding}}</td><td>{{d.reason}}</td><td>{% if d.target %}<a href="{{crm}}/{{d.target}}" target="_blank">{{d.target}}</a>{% endif %}</td></tr>{% endfor %}</table></div>"""

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)), debug=False)
