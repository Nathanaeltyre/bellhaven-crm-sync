import json
from pathlib import Path

from bs4 import BeautifulSoup

from app import review
from pipeline import store
from pipeline.matcher import build_proposals

FIXTURES = Path(__file__).parent / "fixtures"


def test_administrator_row_in_queue_and_sweep(tmp_path, monkeypatch):
    locations = json.loads((FIXTURES / "locations.json").read_text())
    accounts = json.loads((FIXTURES / "accounts.json").read_text())
    contacts = json.loads((FIXTURES / "contacts.json").read_text())
    proposals, _, _ = build_proposals(locations, accounts, contacts)
    legacy = next(p for p in proposals if p.kind == "create")
    del legacy.evidence["website"]["administrator"]
    saved_names = {loc["slug"]: loc["administrator"] for loc in locations}
    for loc in locations:
        if loc["slug"] != legacy.location_slug:
            loc["administrator"] = "Newer scraped name"
    (tmp_path / "locations.json").write_text(json.dumps(locations))
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(review, "DATA_DIR", tmp_path)
    monkeypatch.setattr(review, "crm_accounts", lambda: accounts)
    with store.connect() as con:
        store.record_run(con, proposals, len(locations), len(accounts))

    proposals_by_key = {p.key: p for p in proposals}
    client = review.app.test_client()
    for route in ("/", "/sweep"):
        response = client.get(route)
        assert response.status_code == 200
        cards = BeautifulSoup(response.data, "html.parser").select("article.card")
        assert len(cards) == (len(proposals) if route == "/" else 1)
        for card in cards:
            proposal = proposals_by_key[card["id"]]
            name = saved_names.get(proposal.location_slug, "—")
            label = card.find("td", class_="k", string="Administrator")
            cells = label.parent.find_all("td")[1:]
            values = [cell.get_text(strip=True) for cell in cells]
            assert not label.parent.get("class")
            if proposal.kind in {"duplicate", "sold"}:
                assert cells[0]["colspan"] == "2"
                assert values == [f"{name} (website)" if name != "—" else name]
            else:
                assert values == [name, "—"]
