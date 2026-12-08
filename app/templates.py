"""Templates for the review app. Dark mode in Clipboard Health's palette.

Color carries meaning, never decoration:
  yellow  #FAFA64  Clipboard's signature. Reserved for the recommended action and progress: "do this".
  raspberry        What's wrong. Every error, wrong cell and rejection cost.
  mint             Healthy and fixed. The target state, evidence that checks out.
  amber            Money: revenue, AR, the billing SOP.
  cream on burgundy-black  everything else, so the four signals above stay loud.
"""

BASE = r"""<!doctype html><html><head><meta charset="utf-8"><title>Bellhaven ownership sync</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Work+Sans:wght@400;500;600;700&family=Lora:wght@500;600&display=swap" rel="stylesheet">
<style>
:root{
 --bg:#120a0b;--s1:#1b1112;--s2:#241617;--s3:#2e1c1d;--line:#3b2627;--line2:#4a3132;
 --ink:#f3ecdd;--mute:#b3a493;--faint:#7f7064;
 --yellow:#fafa64;--on-yellow:#1a1011;
 --rasp:#f0567a;--rasp-deep:#ca3051;--rasp-bg:rgba(202,48,81,.16);
 --mint:#5ed3a6;--mint-bg:rgba(94,211,166,.12);
 --amber:#f2a65a;--amber-bg:rgba(242,166,90,.13);
 --r:10px;--sp:12px;
}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;font:14px/1.5 "Work Sans",system-ui,sans-serif;color:var(--ink);background:var(--bg);-webkit-font-smoothing:antialiased}
h1,h2,h3,h4{text-wrap:balance;margin:0}p,li,td,small,span{text-wrap:pretty}
a{color:var(--ink);text-decoration:underline;text-decoration-color:var(--line2);text-underline-offset:3px}a:hover{text-decoration-color:var(--yellow)}
code{font:12px ui-monospace,Menlo,monospace;color:var(--mute)}
kbd{font:600 11px "Work Sans";border:1px solid var(--line2);border-bottom-width:2px;border-radius:4px;padding:0 5px;color:var(--mute)}
.serif{font-family:Lora,Georgia,serif}
.tile .v,.sop b,.parent b,.logrow .d,.sweephead h2{font-variant-numeric:lining-nums tabular-nums}

/* header */
header{position:sticky;top:0;z-index:5;background:rgba(18,10,11,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);
 display:flex;align-items:center;gap:22px;padding:12px 24px}
.brand{display:flex;align-items:baseline;gap:10px;white-space:nowrap}
.brand b{font:600 18px Lora,serif;color:var(--yellow)}.brand span{font-size:12px;color:var(--mute)}
header nav{display:flex;gap:2px;flex:1}
header nav a{text-decoration:none;color:var(--mute);padding:6px 11px;border-radius:7px;font-weight:500;white-space:nowrap}
header nav a:hover{color:var(--ink);background:var(--s2)}header nav a.on{color:var(--ink);background:var(--s3)}
header nav a .n{font-size:11px;color:var(--faint);margin-left:3px}
.runmeta{font-size:12px;color:var(--faint);white-space:nowrap}
.btn{font:600 13px "Work Sans";border-radius:8px;padding:8px 14px;cursor:pointer;border:1px solid var(--line2);background:var(--s2);color:var(--ink)}
.btn:hover{border-color:var(--mute)}

/* signals */
.signals{display:grid;grid-template-columns:1.9fr 1.35fr repeat(5,1fr);gap:10px;padding:16px 24px 6px}
.tile{background:var(--s1);border:1px solid var(--line);border-radius:var(--r);padding:11px 14px;min-width:0;position:relative;overflow:hidden}
.tile:before{content:"";position:absolute;inset:0 auto 0 0;width:3px;background:var(--line2)}
.tile.healthy:before{background:var(--mint)}.tile.error:before{background:var(--rasp)}.tile.money:before{background:var(--amber)}
.tile .l{font-size:11px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);white-space:nowrap}
.tile .v{font:600 24px "Work Sans",sans-serif;letter-spacing:-.01em;line-height:1.25;font-variant-numeric:tabular-nums;white-space:nowrap}
.tile.owner .v{font-size:32px}
.tile.healthy .v{color:var(--mint)}.tile.error .v{color:var(--rasp)}.tile.money .v{color:var(--amber)}
.tile .d{font-size:12px;color:var(--mute);line-height:1.35;text-wrap:balance}
.bar{height:6px;background:var(--rasp-bg);border-radius:4px;margin:6px 0 5px;overflow:hidden}.bar i{display:block;height:100%;background:var(--mint);border-radius:4px}

main{padding:6px 24px 48px}
.flash{margin:10px 0;padding:10px 14px;border-radius:8px;background:var(--mint-bg);border:1px solid rgba(94,211,166,.35)}
.flash.err{background:var(--rasp-bg);border-color:rgba(240,86,122,.4)}
.tabs{display:flex;gap:6px;margin:12px 0 4px;flex-wrap:wrap}
.tabs a{text-decoration:none;padding:5px 12px;border-radius:20px;border:1px solid var(--line);color:var(--mute);font-size:13px;font-weight:500}
.tabs a.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.tier{display:flex;align-items:baseline;gap:12px;margin:22px 0 8px;flex-wrap:wrap}
.tier .badge{font:700 12px "Work Sans";background:var(--yellow);color:var(--on-yellow);border-radius:5px;padding:2px 7px}
.tier h2{font:600 19px Lora,serif}.tier span{color:var(--mute);font-size:13px}

/* decision card */
.card{background:var(--s1);border:1px solid var(--line);border-radius:14px;margin:0 0 14px;overflow:hidden}
.card.decided{opacity:.82}
.chead{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.chead h3{font:600 17px Lora,serif;flex:1;min-width:300px}
.pill{font:600 11px "Work Sans";letter-spacing:.02em;padding:3px 9px;border-radius:20px;white-space:nowrap;background:var(--s3);color:var(--mute)}
.pill.p1{background:var(--rasp-bg);color:var(--rasp)}.pill.money{background:var(--amber-bg);color:var(--amber)}
.pill.ok{background:var(--mint-bg);color:var(--mint)}.pill.bad{background:var(--rasp-bg);color:var(--rasp)}
.rec{display:inline-flex;align-items:center;gap:7px;font:700 12px "Work Sans";color:var(--on-yellow);background:var(--yellow);border-radius:20px;padding:4px 11px;white-space:nowrap}
.rec small{font-weight:600;opacity:.7}
.rec.call{background:var(--amber-bg);color:var(--amber);border:1px solid rgba(242,166,90,.4)}
.callbox{background:var(--amber-bg);border:1px solid rgba(242,166,90,.35);border-radius:10px;padding:10px 13px}.callbox .lbl{color:var(--amber)}.callbox p{margin:0;text-wrap:balance}
.approve.plain{background:var(--s3);color:var(--ink);border:1px solid var(--line2)}.approve.plain:hover{box-shadow:none;border-color:var(--mute)}
.undo{font:600 12px "Work Sans";background:transparent;color:var(--mute);border:1px solid var(--line2);border-radius:8px;padding:6px 11px;cursor:pointer;margin-left:10px}.undo:hover{color:var(--ink);border-color:var(--mute)}
.cbody{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.12fr)}
.decide{padding:16px 18px;border-right:1px solid var(--line);display:flex;flex-direction:column;gap:12px}
.lbl{font-size:11px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;margin-bottom:5px}
.wrong{background:var(--rasp-bg);border:1px solid rgba(240,86,122,.35);border-radius:10px;padding:10px 13px}
.wrong .lbl{color:var(--rasp)}.wrong .prob{display:flex;gap:9px;align-items:baseline;margin:3px 0}
.wrong .prob b{color:var(--rasp);white-space:nowrap}.wrong .prob span{color:var(--ink)}
.x{display:inline-grid;place-items:center;width:17px;height:17px;border-radius:50%;background:var(--rasp-deep);color:#fff;font-size:11px;font-weight:700;flex:none;transform:translateY(2px)}
.fix{background:var(--mint-bg);border:1px solid rgba(94,211,166,.3);border-radius:10px;padding:10px 13px}
.fix .lbl{color:var(--mint)}.fix p{margin:0;font-weight:500}
.why .lbl{color:var(--mute)}.why ul{list-style:none;margin:0;padding:0;display:grid;gap:4px}
.why li{display:flex;gap:9px;align-items:baseline;font-size:13.5px}
.ck{display:inline-grid;place-items:center;width:17px;height:17px;border-radius:50%;background:var(--mint-bg);color:var(--mint);font-size:11px;font-weight:700;flex:none;transform:translateY(2px)}
.rule{text-wrap:balance;margin-top:8px;border-left:3px solid var(--yellow);padding:4px 10px;font-size:13px;color:var(--ink);background:var(--s2);border-radius:0 6px 6px 0}
.risk{font-size:13px;color:var(--mute);display:flex;gap:9px;align-items:baseline}
.risk b{color:var(--rasp);white-space:nowrap}.risk span,.fix p,.wrong .prob span{text-wrap:balance}
.evidence{padding:16px 18px;display:flex;flex-direction:column;gap:12px}
table.cmp{width:100%;border-collapse:separate;border-spacing:0;font-size:13.5px}
.cmp th{font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);text-align:left;padding:0 10px 6px}
.cmp td{padding:7px 10px;border-top:1px solid var(--line);vertical-align:top}
.cmp td.k{color:var(--faint);width:92px;white-space:nowrap;padding-left:0}
.cmp tr.bad td.r{background:var(--rasp-bg);color:var(--rasp);font-weight:600;box-shadow:inset 3px 0 0 var(--rasp)}
.cmp tr.bad td.lft{color:var(--mint);font-weight:600}
.cmp tr.ok td.r:after{content:" ✓";color:var(--mint);font-weight:700}
.cmp tr.money td.r{color:var(--amber);font-weight:600}
.sop{display:grid;grid-template-columns:repeat(3,auto) 1fr;gap:0 18px;align-items:baseline;background:var(--amber-bg);border:1px solid rgba(242,166,90,.35);border-radius:10px;padding:10px 13px}
.sop .lbl{grid-column:1/-1;color:var(--amber)}.sop div small{display:block;color:var(--mute);font-size:11.5px}
.sop div b{font:600 17px "Work Sans",sans-serif;color:var(--amber)}.sop .out{justify-self:end;text-align:right}
.sop .out b{color:var(--ink);font-family:"Work Sans";font-size:14px}
.links{font-size:12.5px;color:var(--mute);display:flex;gap:14px;flex-wrap:wrap}
.cfoot{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:18px;align-items:end;padding:14px 18px;border-top:1px solid var(--line);background:var(--s2)}
.cfoot ol{margin:0;padding-left:18px;font-size:13px;color:var(--mute)}.cfoot ol li{margin:1px 0}
.cfoot .lbl{color:var(--mute)}
.act{display:flex;flex-direction:column;gap:8px;align-items:stretch;min-width:330px}
.act input{background:var(--bg);border:1px solid var(--line2);color:var(--ink);border-radius:8px;padding:8px 10px;font:13px "Work Sans"}
.act input::placeholder{color:var(--faint)}
.act .row{display:flex;gap:8px}
.approve{flex:1;font:700 14px "Work Sans";background:var(--yellow);color:var(--on-yellow);border:0;border-radius:9px;padding:11px 16px;cursor:pointer;box-shadow:0 0 0 0 rgba(250,250,100,.0);transition:box-shadow .15s,transform .05s}
.approve:hover{box-shadow:0 0 0 4px rgba(250,250,100,.18)}.approve:active{transform:translateY(1px)}
.reject{font:600 13px "Work Sans";background:transparent;color:var(--mute);border:1px solid var(--line2);border-radius:9px;padding:10px 14px;cursor:pointer}
.reject:hover{color:var(--rasp);border-color:var(--rasp)}
.decidedline{font-size:13px;color:var(--mute)}
.err{color:var(--rasp);font-weight:600;font-size:13px}

/* sweep */
.sweephead{display:flex;align-items:center;gap:16px;margin:18px 0 12px}
.sweephead h2{font:600 22px Lora,serif;white-space:nowrap}
.prog{flex:1;height:8px;background:var(--s3);border-radius:6px;overflow:hidden}.prog i{display:block;height:100%;background:var(--yellow);border-radius:6px}
.sweephead .hint{font-size:12.5px;color:var(--mute);white-space:nowrap}

/* portfolio */
.parent{display:flex;align-items:center;gap:22px;flex-wrap:wrap;background:var(--s1);border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin:16px 0 12px}
.parent h2{font:600 22px Lora,serif}.parent .kv{display:flex;gap:26px;flex-wrap:wrap}
.parent .kv div small{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--mute)}
.parent .kv div b{font:600 20px "Work Sans",sans-serif}
.legend{display:flex;gap:16px;font-size:12.5px;color:var(--mute);margin-left:auto}
.flow{columns:3 360px;column-gap:14px}
.stblock{break-inside:avoid-column}
.st{break-after:avoid;display:flex;justify-content:space-between;font-size:11px;font-weight:700;letter-spacing:.09em;color:var(--yellow);
 border-bottom:1px solid var(--line2);padding:12px 2px 5px}
.fac{break-inside:avoid;display:grid;grid-template-columns:10px minmax(0,1fr);gap:10px;padding:8px 2px;border-bottom:1px solid var(--line)}
.fac .nm{font-weight:600}.fac .meta{font-size:12.5px;color:var(--mute)}.fac .meta .ar{color:var(--amber);font-weight:600}
.fac .tags{display:flex;gap:5px;flex-wrap:wrap;margin-top:3px}
.fac .hist{font-size:12px;color:var(--faint);margin-top:2px}.fac .pend{font-size:12px;color:var(--amber);margin-top:2px}
.dot{width:9px;height:9px;border-radius:50%;margin-top:7px}.dot.healthy{background:var(--mint)}.dot.pending{background:var(--amber)}.dot.error{background:var(--rasp)}
table.plain{width:100%;border-collapse:collapse;font-size:13.5px}.plain td,.plain th{padding:8px 10px;border-top:1px solid var(--line);text-align:left;vertical-align:top}
.plain th{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);font-weight:700;border-top:0}
.panel{background:var(--s1);border:1px solid var(--line);border-radius:14px;padding:8px 16px}
.logrow{display:grid;grid-template-columns:56px 86px minmax(0,1fr) auto;gap:12px;align-items:baseline;padding:10px 4px;border-top:1px solid var(--line)}
.logrow:first-child{border-top:0}.logrow .d{font:600 14px Lora,serif;color:var(--yellow)}
.logrow .t{font-weight:500}.logrow .t small{display:block;color:var(--mute);font-weight:400}.logrow .w{font-size:12px;color:var(--faint);white-space:nowrap}
@media(max-width:1180px){.signals{grid-template-columns:repeat(4,1fr)}.cbody{grid-template-columns:1fr}.decide{border-right:0;border-bottom:1px solid var(--line)}
 .cfoot{grid-template-columns:1fr}.act{min-width:0}header{flex-wrap:wrap}}
</style></head><body>
<header><div class="brand"><b>Bellhaven</b><span>Every facility, correctly owned.</span></div>
<nav><a href="/" class="{{'on' if view=='queue'}}">Queue<span class="n">{{counts.get('pending',0)}}</span></a>
<a href="/sweep" class="{{'on' if view=='sweep'}}">One at a time</a><a href="/portfolio" class="{{'on' if view=='portfolio'}}">Corrected CRM</a>
<a href="/log" class="{{'on' if view=='log'}}">Decision log<span class="n">{{counts.get('approved',0)+counts.get('rejected',0)}}</span></a>
<a href="/dropped" class="{{'on' if view=='dropped'}}">Skipped<span class="n">{{counts.dropped}}</span></a><a href="{{crm}}" target="_blank">CRM ↗</a></nav>
<span class="runmeta">{% if last %}Run #{{last.run_id}} · {{last.started_at[5:16].replace('T',' ')}} UTC{% endif %}</span>
<form method="post" action="/run" style="margin:0"><button class="btn">Run pipeline</button></form></header>
<section class="signals">{% for s in signals %}<div class="tile {{s.key}} {{s.state}}"><div class="l">{{s.label}}</div><div class="v">{{s.value}}</div>
{% if s.pct is defined %}<div class="bar"><i style="width:{{s.pct}}%"></i></div>{% endif %}<div class="d">{{s.detail}}</div></div>{% endfor %}</section>
{% macro card(r, back='/') %}{% set e=r.evidence %}{% set x=explain(r) %}{% set c=compare(r) %}
<article class="card {{'decided' if r.status not in ('pending','failed')}}" id="{{r.key}}">
 <div class="chead"><span class="pill {{'p1' if r.priority==1}}">Priority {{r.priority}}</span><span class="pill {{'money' if r.kind in ('chow','sold') else ''}}">{{KIND_LABEL.get(r.kind,r.kind)}}</span>
  <h3>{{title(r)}}</h3>
  {% if r.status in ('pending','failed') and x.call %}<span class="rec call">Your call <small>· {{ basis(r) }}</small></span>
  {% elif r.status in ('pending','failed') %}<span class="rec">Recommended: Approve <small>· {{ basis(r) }}</small></span>
  {% else %}<span class="pill {{'ok' if r.status=='approved' else ('bad' if r.status=='rejected' else '')}}">{{ 'No longer needed' if r.status=='superseded' else r.status|capitalize }}</span>{% endif %}</div>
 <div class="cbody">
  <div class="decide">
   <div class="wrong"><div class="lbl">{{ 'What differs' if x.call else "What's wrong" }}</div>{% for lbl, d in x.problems %}<div class="prob"><span class="x">✕</span><b>{{lbl}}</b><span>{{d}}</span></div>{% endfor %}</div>
   <div class="fix"><div class="lbl">{{ 'The proposed change' if x.call else 'The fix' }}</div><p>{{x.fix}}</p></div>
   {% if x.call %}<div class="callbox"><div class="lbl">Before you approve</div><p>{{x.call}}</p></div>{% endif %}
   <div class="why"><div class="lbl">{{ 'What we know' if x.call else 'Why this fix' }}</div><ul>{% for ck in x.checks %}<li><span class="ck">✓</span><span>{{ck}}</span></li>{% endfor %}</ul>
    <div class="rule">{{x.rule}}</div></div>
   <div class="risk"><b>If you reject</b><span>{{x.risk}}</span></div>
  </div>
  <div class="evidence">
   {% set administrator = e.website.administrator if e.website is mapping and e.website.administrator is defined else administrators.get(r.location_slug) %}
   <table class="cmp"><tr><th></th><th>{{c.left}}</th><th>{{c.right}}</th></tr>
    {% for k, L, R, st in c.rows %}<tr class="{{st}}"><td class="k">{{k}}</td><td class="lft">{{L}}</td><td class="r">{{R}}</td></tr>{% endfor %}
    <tr><td class="k">Administrator</td>
     {% if c.website_side == 'left' %}<td class="lft">{{administrator or '—'}}</td><td class="r">—</td>
     {% elif c.website_side == 'right' %}<td class="lft">—</td><td class="r">{{administrator or '—'}}</td>
     {% else %}<td colspan="2">{{ (administrator ~ ' (website)') if administrator else '—' }}</td>{% endif %}
    </tr>
   </table>
   {% if e.billing_check %}<div class="sop"><div class="lbl">Billing rule check</div>
    <div><small>Billed to date</small><b>${{'{:,}'.format(e.billing_check.lifetime_revenue)}}</b></div>
    <div><small>Still unpaid</small><b>${{'{:,}'.format(e.billing_check.outstanding_ar)}}</b></div><div></div>
    <div class="out"><small>Outcome</small><b>{{ outcome(e.billing_check.outcome) }}</b></div></div>{% endif %}
   <div class="links">{% if e.website is mapping %}<a href="{{e.website.url}}" target="_blank">Website listing ↗</a>{% endif %}
    {% for k in ['crm_account','duplicate_account','surviving_account','current_owner_evidence'] %}{% if e[k] %}<a href="{{crm}}/{{e[k].account_id}}" target="_blank">{{e[k].name}} in CRM ↗</a>{% endif %}{% endfor %}
    {% if e.match_signals %}<span>Match: {{e.match_signals|join(' · ')}}</span>{% endif %}</div>
  </div>
 </div>
 <div class="cfoot">
  <div><div class="lbl">What Approve will do</div><ol>{% for s in steps(r, names) %}<li>{{s}}</li>{% endfor %}</ol></div>
  {% if r.status in ('pending','failed') %}
  <form method="post" action="/decide/{{r.key}}" class="act"><input type="hidden" name="back" value="{{back}}">
   <input name="note" placeholder="Note for the decision log (optional)">
   <div class="row"><button class="approve {{'plain' if x.call}}" name="decision" value="approve">{{ 'Approve' if x.call else 'Approve recommended fix' }}</button>
   <button class="reject" name="decision" value="reject">Reject</button></div>
   {% if r.result and r.result.error %}<div class="err">{{r.result.error}}</div>{% endif %}
   {% if r.reopened_at %}<div class="decidedline">Reopened {{r.reopened_at[:10]}}: an earlier approval was undone.</div>{% endif %}</form>
  {% elif not r.decided_at %}<div class="decidedline">No longer needed: the latest run doesn't propose this.</div>
  {% else %}<div class="decidedline">{{r.status|capitalize}} {{r.decided_at[:16].replace('T',' ')}} UTC{% if r.reviewer_note %} · “{{r.reviewer_note}}”{% endif %}
   {% if undoable(r) %}<form method="post" action="/undo/{{r.key}}" style="display:inline"><button class="undo">Undo and reopen</button></form>{% endif %}</div>{% endif %}
 </div>
</article>{% endmacro %}
<main>{% if msg %}<div class="flash">{{msg}}</div>{% endif %}{% if err %}<div class="flash err">{{err}}</div>{% endif %}
{BODY}</main></body></html>"""

QUEUE = r"""<div class="tabs">{% for t,l in [('pending','Pending'),('approved','Approved'),('rejected','Rejected'),('failed','Failed'),('superseded','No longer needed'),('all','All')] %}
<a href="/?tab={{t}}" class="{{'on' if tab==t}}">{{l}}{% if t!='all' %} · {{counts.get(t,0)}}{% endif %}</a>{% endfor %}</div>
{% if not groups %}<div class="panel" style="padding:18px">{% if tab=='pending' %}Queue clear. Every proposal has a decision. <a href="/portfolio">See the corrected portfolio →</a>{% else %}Nothing here.{% endif %}</div>{% endif %}
{% for tier, items in groups|dictsort %}<div class="tier"><span class="badge">{{TIER[tier][0]}}</span><h2>{{TIER[tier][1]}}</h2><span>{{TIER[tier][2]}} · {{items|length}}</span></div>
{% for r in items %}{{ card(r, '/?tab=' ~ tab) }}{% endfor %}{% endfor %}"""

SWEEP = r"""{% set done = counts.get('approved',0)+counts.get('rejected',0) %}{% if item %}<div class="sweephead"><h2>{{total}} left</h2><div class="prog"><i style="width:{{ (100*done/(done+total))|round }}%"></i></div>
<span class="hint">{{done}} of {{done+total}} decided</span>
<span class="hint" style="margin-left:6px"><kbd>A</kbd> approve · <kbd>R</kbd> reject · <kbd>S</kbd> skip</span></div>
{{ card(item, '/sweep?i=' ~ i) }}
<script>document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;const f=document.querySelector('form.act');
if(e.key==='a'&&f){f.querySelector('.approve').click()}if(e.key==='r'&&f){f.querySelector('.reject').click()}
if(e.key==='s'){location='/sweep?i={{ (i+1) % total }}'}});</script>
{% else %}<div class="sweephead"><h2>Sweep complete</h2><div class="prog"><i style="width:100%"></i></div></div>
<div class="panel" style="padding:18px">Nothing is waiting on a decision. <a href="/portfolio">See the corrected portfolio →</a></div>{% endif %}"""

PORTFOLIO = r"""<div class="parent"><div><h2>{{p.parent.name|replace(' (Parent Account)','')}}</h2><small style="color:var(--mute)">Parent account · <a href="{{crm}}/{{p.parent.account_id}}" target="_blank">{{p.parent.account_id}}</a></small></div>
<div class="kv"><div><small>Facilities</small><b>{{p.count}}</b></div><div><small>Billed to date</small><b>${{'{:,}'.format(p.revenue)}}</b></div>
<div><small>Still unpaid</small><b style="color:var(--amber)">${{'{:,}'.format(p.ar)}}</b></div></div>
<div class="legend"><span><span class="dot healthy" style="display:inline-block;margin:0 5px 0 0"></span>matches the website</span><span><span class="dot pending" style="display:inline-block;margin:0 5px 0 0"></span>waiting on a decision</span><span><span class="dot error" style="display:inline-block;margin:0 5px 0 0"></span>needs attention</span></div></div>
<div class="flow">{% for st, fs in p.by_state|dictsort %}<div class="st"><span>{{st}}</span><span>{{fs|length}}</span></div>
{% for f in fs %}<div class="fac"><span class="dot {{f.health}}"></span><div>
<a class="nm" href="{{crm}}/{{f.account_id}}" target="_blank">{{f.name}}</a>
<div class="meta">{{f.billing_city}} · {{f.care_type}}{% if f.outstanding_ar %} · <span class="ar">${{'{:,}'.format(f.outstanding_ar)}} unpaid</span>{% endif %}</div>
{% if f.tags %}<div class="tags">{% for t in f.tags %}<span class="pill {{ 'money' if 'Ownership' in t else 'ok' }}">{{t}}</span>{% endfor %}</div>{% endif %}
{% for pd in f.pending %}<div class="pend">Waiting on a decision: {{ title(pd) }}</div>{% endfor %}
{% for h in f.history %}<div class="hist">↳ Merged {{h.why}}: <a href="{{crm}}/{{h.account_id}}" target="_blank">{{h.name}}</a> · {{short_parent(h.parent_name)}} · {{h.status}}</div>{% endfor %}
</div></div>{% endfor %}{% endfor %}</div>
{% if p.departed %}<div class="tier"><span class="badge" style="background:var(--rasp-deep);color:#fff">Out</span><h2>No longer Bellhaven's</h2><span>Kept for history and billing, and no longer linked to Bellhaven.</span></div>
<div class="panel"><table class="plain"><tr><th></th><th>Facility</th><th>Where it went</th><th>Still unpaid</th></tr>{% for a in p.departed %}<tr>
<td><span class="pill bad">{{ 'Sold' if a.now else 'Not listed' }}</span></td><td><a href="{{crm}}/{{a.account_id}}" target="_blank">{{a.name}}</a><br><small style="color:var(--mute)">{{a.billing_city}}, {{a.billing_state}}</small></td>
<td>{% if a.now %}Now <a href="{{crm}}/{{a.now.account_id}}" target="_blank">{{a.now.name}}</a> under {{short_parent(a.now.parent_name)}}{% else %}{{a.status}}: new owner unknown, flagged for a person to check{% endif %}</td>
<td style="color:var(--amber);font-weight:600">${{'{:,}'.format(a.outstanding_ar)}}</td></tr>{% endfor %}</table></div>{% endif %}"""

LOG = r"""<div class="tier"><span class="badge">{{items|length}}</span><h2>Decision log</h2><span>Every approve and reject, oldest first. <a href="/log.md">Export markdown</a></span></div>
<div class="panel">{% for r in items %}<div class="logrow"><span class="d">{{r.d}}</span><span class="pill {{'ok' if r.status=='approved' else 'bad'}}">{{r.status|capitalize}}</span>
<span class="t">{{title(r)}}{% if r.reopened_at %} (reopened, then decided again){% endif %}{% if r.reviewer_note %}<small>“{{r.reviewer_note}}”</small>{% endif %}</span><span class="w">{{r.decided_at[5:16].replace('T',' ')}} UTC</span></div>
{% else %}<div style="padding:12px 0">No decisions yet.</div>{% endfor %}</div>"""

DROPPED = r"""<div class="tier"><span class="badge">{{items|length}}</span><h2>Skipped findings</h2><span>Differences that don't need a decision, each with the reason, so anyone can check the call.</span></div>
<div class="panel"><table class="plain"><tr><th>Finding</th><th>Why it was dropped</th><th>Account</th></tr>
{% for d in items %}<tr><td>{{d.finding}}</td><td style="color:var(--mute)">{{d.reason}}</td><td>{% if d.target %}<a href="{{crm}}/{{d.target}}" target="_blank">{{names.get(d.target, d.target)}}</a>{% endif %}</td></tr>{% endfor %}</table></div>"""
