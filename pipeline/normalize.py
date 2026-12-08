"""Normalization helpers used for matching. Everything here is pure and testable."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

ABBREV = {
    "rd": "road", "st": "street", "ave": "avenue", "av": "avenue", "dr": "drive",
    "blvd": "boulevard", "ln": "lane", "pk": "pike", "pke": "pike", "ct": "court",
    "hwy": "highway", "pkwy": "parkway", "cir": "circle", "pl": "place", "ter": "terrace",
    "n": "north", "s": "south", "e": "east", "w": "west",
    "nw": "northwest", "ne": "northeast", "sw": "southwest", "se": "southeast",
}

# Website care offerings -> CRM care_type picklist
CARE_MAP = {
    "assisted living": "Assisted Living",
    "memory support": "Memory Care",
    "memory care": "Memory Care",
    "short-term rehabilitation & nursing": "Skilled Nursing",
    "skilled nursing": "Skilled Nursing",
    "independent living": "Independent Living",
}

NAME_STOP = {"bellhaven", "of", "at", "the", "and", "senior", "living", "care", "center",
             "centre", "nursing", "rehabilitation", "rehab", "healthcare", "health"}


def tokens(s: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]", " ", (s or "").lower().replace("&", " and ")).split()


def norm_street(s: str) -> str:
    return " ".join(ABBREV.get(t, t) for t in tokens(s))


def is_po_box(s: str) -> bool:
    return bool(re.match(r"^\s*p\.?\s*o\.?\s*box\b", (s or "").lower()))


def digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def name_sim(a: str, b: str) -> float:
    """Similarity of two facility names, 0..1, after expanding abbreviations."""
    na, nb = norm_street(a), norm_street(b)
    return SequenceMatcher(None, na, nb).ratio()


def distinctive_overlap(a: str, b: str) -> float:
    """Share of distinctive name words (not 'Bellhaven', 'care', etc.) in common."""
    ta = {t for t in tokens(a) if t not in NAME_STOP}
    tb = {t for t in tokens(b) if t not in NAME_STOP}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def crm_care_types(offerings: list[str]) -> list[str]:
    out = []
    for o in offerings:
        m = CARE_MAP.get(o.strip().lower())
        if m and m not in out:
            out.append(m)
    return out
