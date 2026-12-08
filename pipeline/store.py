"""SQLite state. The proposal key is the idempotency boundary: once a key has been
approved or rejected it is never re-queued, no matter how many times the pipeline runs."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3

from .config import DATA_DIR, DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT, locations INTEGER, accounts INTEGER,
  proposed INTEGER, new INTEGER, skipped_decided INTEGER, superseded INTEGER,
  site_claimed INTEGER, data_complete INTEGER, dropped INTEGER
);
CREATE TABLE IF NOT EXISTS dropped (
  run_id INTEGER, target TEXT, slug TEXT, finding TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS proposals (
  key TEXT PRIMARY KEY,
  run_id INTEGER, kind TEXT, target TEXT, location_slug TEXT,
  title TEXT, summary TEXT, confidence TEXT, priority INTEGER, impact TEXT,
  evidence TEXT, actions TEXT,
  status TEXT DEFAULT 'pending',   -- pending | approved | rejected | failed | superseded
  created_at TEXT, decided_at TEXT, reviewer_note TEXT, result TEXT
);
"""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        con.execute("ALTER TABLE proposals ADD COLUMN reopened_at TEXT")
    except sqlite3.OperationalError:
        pass  # already there
    return con


def record_run(con, proposals, n_locations, n_accounts, dropped=(), site_claimed=None,
               data_complete=True) -> dict:
    cur = con.execute("INSERT INTO runs(started_at, locations, accounts, site_claimed, data_complete, dropped)"
                      " VALUES (?,?,?,?,?,?)", (now(), n_locations, n_accounts, site_claimed, int(data_complete),
                                                 len(dropped)))
    run_id = cur.lastrowid
    for d in dropped:
        con.execute("INSERT INTO dropped VALUES (?,?,?,?,?)", (run_id, d["target"], d["slug"], d["finding"], d["reason"]))
    existing = {r["key"]: r["status"] for r in con.execute("SELECT key, status FROM proposals")}
    keys_now = {p.key for p in proposals}
    new = skipped = 0
    for p in proposals:
        if p.key in existing:
            if existing[p.key] == "superseded":  # needed again after going away: re-open it
                con.execute("UPDATE proposals SET status='pending', run_id=? WHERE key=?", (run_id, p.key))
                new += 1
            else:
                skipped += 1  # pending stays pending; approved/rejected/failed are never re-queued
            continue
        con.execute(
            "INSERT INTO proposals(key, run_id, kind, target, location_slug, title, summary, confidence, priority,"
            " impact, evidence, actions, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?)",
            (p.key, run_id, p.kind, p.target, p.location_slug, p.title, p.summary, p.confidence, p.priority, p.impact,
             json.dumps(p.evidence), json.dumps(p.actions), now()))
        new += 1
    # Pending items the CRM no longer supports (someone fixed it by hand, data moved) are retired.
    superseded = 0
    for key, status in existing.items():
        if status == "pending" and key not in keys_now:
            con.execute("UPDATE proposals SET status='superseded' WHERE key=?", (key,))
            superseded += 1
    con.execute("UPDATE runs SET proposed=?, new=?, skipped_decided=?, superseded=? WHERE run_id=?",
                (len(proposals), new, skipped, superseded, run_id))
    con.commit()
    return {"run_id": run_id, "proposed": len(proposals), "new": new,
            "already_known": skipped, "superseded": superseded, "dropped": len(dropped),
            "data_complete": data_complete}
