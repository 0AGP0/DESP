#!/usr/bin/env python3
"""Test doğum istemcisi ve geçerli kişi yazısı. Üretim zar/şablon kullanmaz."""
from __future__ import annotations

import json

VALID_BIRTH = {
    "portrait": "Sakin, geç yatan, işini kendi temposunda yürüten biri.",
    "values_text": ["ölçülülüğü önemser", "özgürlüğüne düşkün"],
    "passions": ["gece yürüyüşü", "eski plaklar"],
    "age": 29,
    "sleep_need_min": 430,
    "axes": {
        "orderliness": 0.42,
        "sociability": 0.38,
        "impulsivity": 0.51,
        "risk_tolerance": 0.33,
        "spending_drive": 0.40,
        "work_drive": 0.61,
        "resilience": 0.57,
        "chronotype": 0.78,
    },
}


# İkinci ve sonraki test doğumları aynı kişi olmasın; kapı klonu reddeder.
_PEER_BIRTHS = (
    {
        "passions": ["seramik", "kuş gözlemi"],
        "axes": {
            "orderliness": 0.86, "sociability": 0.88, "impulsivity": 0.18,
            "risk_tolerance": 0.81, "spending_drive": 0.84, "work_drive": 0.22,
            "resilience": 0.19, "chronotype": 0.21,
        },
    },
    {
        "passions": ["ahşap oyma", "gece pazarı"],
        "axes": {
            "orderliness": 0.17, "sociability": 0.21, "impulsivity": 0.84,
            "risk_tolerance": 0.19, "spending_drive": 0.16, "work_drive": 0.87,
            "resilience": 0.83, "chronotype": 0.86,
        },
    },
    {
        "passions": ["radyo tamiri", "dağ yürüyüşü"],
        "axes": {
            "orderliness": 0.79, "sociability": 0.16, "impulsivity": 0.81,
            "risk_tolerance": 0.85, "spending_drive": 0.18, "work_drive": 0.24,
            "resilience": 0.88, "chronotype": 0.14,
        },
    },
    {
        "passions": ["ipek boyama", "satranç"],
        "axes": {
            "orderliness": 0.23, "sociability": 0.82, "impulsivity": 0.19,
            "risk_tolerance": 0.22, "spending_drive": 0.88, "work_drive": 0.81,
            "resilience": 0.17, "chronotype": 0.79,
        },
    },
    {
        "passions": ["cam üfleme", "bisiklet"],
        "axes": {
            "orderliness": 0.91, "sociability": 0.27, "impulsivity": 0.14,
            "risk_tolerance": 0.88, "spending_drive": 0.21, "work_drive": 0.16,
            "resilience": 0.24, "chronotype": 0.83,
        },
    },
    {
        "passions": ["mürekkep yapımı", "koro"],
        "axes": {
            "orderliness": 0.12, "sociability": 0.74, "impulsivity": 0.89,
            "risk_tolerance": 0.13, "spending_drive": 0.77, "work_drive": 0.91,
            "resilience": 0.86, "chronotype": 0.28,
        },
    },
)


def birth_for_agent(agent_id: str | None, base: dict | None = None) -> dict:
    """İlk slot VALID kalır; sonraki slotlar ayrı hobi ve eksen alır."""
    person = dict(base or VALID_BIRTH)
    aid = str(agent_id or "")
    if not aid or aid.endswith("-01") or aid == "desp-cast-01":
        return person
    digits = "".join(ch for ch in aid if ch.isdigit())
    idx = (int(digits[-2:]) - 2) % len(_PEER_BIRTHS) if digits else 0
    extra = _PEER_BIRTHS[idx]
    person["passions"] = list(extra["passions"])
    person["axes"] = dict(extra["axes"])
    return person


class BirthClient:
    """Yalnız doğum JSON'u döner; diğer kategoriler boş nesne."""

    def __init__(self, person: dict | None = None) -> None:
        self.person = dict(person or VALID_BIRTH)

    def complete(self, system, user, category="general"):
        if category == "birth":
            try:
                payload = json.loads(user)
            except (TypeError, ValueError):
                payload = {}
            person = birth_for_agent(payload.get("agent_id"), self.person)
            return json.dumps(person, ensure_ascii=False)
        return "{}"
