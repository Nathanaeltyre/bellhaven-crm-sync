"""Offline tests against a snapshot of the sandbox CRM + website (tests/fixtures)."""
import json
from pathlib import Path

import pytest

from pipeline import store
from pipeline.matcher import build_proposals
from pipeline.normalize import norm_street

FX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def result():
    locs = json.loads((FX / "locations.json").read_text())
    accts = json.loads((FX / "accounts.json").read_text())
    contacts = json.loads((FX / "contacts.json").read_text())
    about = (FX / "about.html").read_text()
    props, matches, _ = build_proposals(locs, accts, contacts, about_text=about, today="2026-12-07")
    return {p.target: p for p in props}, props, matches


def test_address_normalization():
    assert norm_street("4850 NW Sylvania Ave") == norm_street("4850 Northwest Sylvania Avenue")
    assert norm_street("3313 Wilmington Pk") == norm_street("3313 Wilmington Pike")


def test_chow_when_revenue_and_ar(result):
    by, _, _ = result
    p = by["001A34WFSUYHCRBLFT"]  # Marietta: Cedar Trail, $51,250 rev, $3,800 AR
    assert p.kind == "chow"
    assert p.actions[0]["op"] == "create" and p.actions[0]["fields"]["parent_id"] == "0015QAPLGS3FVYEEEM"
    # The old account only gets the CHOW pointer: nothing else about it changes.
    assert p.actions[1]["fields"] == {"chow_current_account": "$new"}


def test_reparent_in_place_when_no_ar(result):
    by, _, _ = result
    assert by["001LGFPBJY4N9MB6KL"].kind == "reparent"  # Lima: revenue but $0 AR
    assert by["001UKEFGADQ8YCZ4YM"].kind == "reparent"  # Findlay: unparented, homepage-only listing


def test_same_name_decoys_are_not_matched(result):
    by, _, _ = result
    assert by["amberly-manor"].kind == "create"          # CRM's Amberly Manor is in Colorado Springs
    assert by["bellhaven-at-union-square"].kind == "create"  # Juniper's Union Square is a different street


def test_duplicates_point_at_bellhaven_survivor(result):
    by, _, _ = result
    for loser in ("0011AB44D05WLA9HTX", "00159PL81N38KM4FHM"):  # Monroe copies under Cedar Trail / Harborview
        f = by[loser].actions[0]["fields"]
        assert f["status"] == "Inactive" and f["duplicate_of_account"] == "001U1750VLVJAGG1S5"


def test_sold_facility_chows_to_existing_owner_account(result):
    by, _, _ = result
    p = by["001SXSF4ELF0Z2LGDM"]  # Sandusky: AR open, Millstone already has the site
    assert p.kind == "sold"
    assert p.actions == [{"op": "patch", "account_id": "001SXSF4ELF0Z2LGDM",
                          "fields": {"chow_current_account": "0017JP8Z1UQ763BVK3"},
                          "expect": {"chow_current_account": "", "parent_id": "0015QAPLGS3FVYEEEM"}}]


def test_every_location_resolved(result):
    _, _, matches = result
    assert len(matches) == 35


def test_rerun_does_not_requeue_decided(result, tmp_path, monkeypatch):
    _, props, _ = result
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    con = store.connect()
    first = store.record_run(con, props, 35, 121)
    assert first["new"] == len(props)
    con.execute("UPDATE proposals SET status='rejected' WHERE key=?", (props[0].key,))
    con.commit()
    second = store.record_run(con, props, 35, 121)
    assert second["new"] == 0
    assert con.execute("SELECT status FROM proposals WHERE key=?", (props[0].key,)).fetchone()[0] == "rejected"


def test_keys_stable_across_days():
    locs = json.loads((FX / "locations.json").read_text())
    accts = json.loads((FX / "accounts.json").read_text())
    a, _, _ = build_proposals(locs, accts, [], today="2026-12-07")
    b, _, _ = build_proposals(locs, accts, [], today="2026-12-08")
    assert [p.key for p in a] == [p.key for p in b]


def test_partial_scrape_never_proposes_removals():
    locs = json.loads((FX / "locations.json").read_text())[:20]  # simulate a broken scrape
    accts = json.loads((FX / "accounts.json").read_text())
    props, _, dropped = build_proposals(locs, accts, [], allow_orphans=False)
    assert not [p for p in props if p.kind in ("orphan", "sold")]
    assert any("short" in d["reason"] for d in dropped)


def test_wrong_owner_comes_first(result):
    _, props, _ = result
    first = sorted(props, key=lambda p: p.priority)[0]
    assert first.priority == 1 and first.kind in ("chow", "sold", "reparent", "create")


def test_website_alone_never_overwrites_a_phone(result):
    by, props, _ = result
    for p in props:
        if p.kind in ("update", "reparent"):
            assert "phone" not in p.evidence["field_changes"], p.title
    assert "001JQER1RMYKNRLNME" not in by  # Goshen: phone was its only difference


def test_phone_changes_when_a_contact_confirms_it():
    locs = json.loads((FX / "locations.json").read_text())
    accts = json.loads((FX / "accounts.json").read_text())
    goshen = next(l for l in locs if l["slug"] == "bellhaven-of-goshen")
    contacts = [{"contact_id": "c1", "account_id": "001JQER1RMYKNRLNME", "name": "Pat Doe",
                 "title": "Administrator", "phone": goshen["phone"]}]
    props, _, _ = build_proposals(locs, accts, contacts)
    p = next(p for p in props if p.target == "001JQER1RMYKNRLNME")
    assert p.evidence["field_changes"]["phone"]["to"] == goshen["phone"]
    assert "Pat Doe" in p.evidence["phone_basis"]
