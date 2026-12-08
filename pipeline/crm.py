"""Thin client for the CRM sandbox API."""
from __future__ import annotations

import requests

from .config import API_BASE, API_TOKEN

MUTABLE = {
    "name", "parent_id", "status", "note", "care_type", "phone", "billing_street",
    "billing_city", "billing_state", "billing_zip", "chow_current_account", "duplicate_of_account",
}


class CRM:
    def __init__(self, token: str = API_TOKEN, base: str = API_BASE):
        if not token:
            raise RuntimeError("Set CRM_API_TOKEN")
        self.base = base.rstrip("/")
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}"})

    def _req(self, method, path, **kw):
        r = self.s.request(method, f"{self.base}{path}", timeout=30, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text}")
        return r.json()

    def _all(self, path, **params):
        out, page = [], 1
        while True:
            r = self._req("GET", path, params={**params, "page": page, "page_size": 100})
            out += r["data"]
            if not r["data"] or len(out) >= r["total"]:
                return out
            page += 1

    def accounts(self) -> list[dict]:
        return self._all("/accounts")

    def contacts(self) -> list[dict]:
        return self._all("/contacts")

    def get_account(self, account_id: str) -> dict:
        return self._req("GET", f"/accounts/{account_id}")

    def patch_account(self, account_id: str, fields: dict) -> dict:
        bad = set(fields) - MUTABLE
        if bad:
            raise ValueError(f"not mutable: {bad}")
        return self._req("PATCH", f"/accounts/{account_id}", json=fields)

    def create_account(self, fields: dict) -> dict:
        return self._req("POST", "/accounts", json=fields)

    def patch_contact(self, contact_id: str, fields: dict) -> dict:
        return self._req("PATCH", f"/contacts/{contact_id}", json=fields)
