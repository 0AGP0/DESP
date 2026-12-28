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


class BirthClient:
    """Yalnız doğum JSON'u döner; diğer kategoriler boş nesne."""

    def __init__(self, person: dict | None = None) -> None:
        self.person = dict(person or VALID_BIRTH)

    def complete(self, system, user, category="general"):
        if category == "birth":
            return json.dumps(self.person, ensure_ascii=False)
        return "{}"
