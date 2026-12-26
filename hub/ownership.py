"""Desp sahiplenme: claim linki, isim kapısı, izleyici ve cihaz sırrı.

Kurulum istisnası (K9): tek sefer isim + bağlama; sonrası salt okunur.
"""
from __future__ import annotations

import re
import secrets
import unicodedata

NAME_MIN = 2
NAME_MAX = 16
# Harf (TR dahil), boşluk, tire, kesme
_NAME_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿĞğİıŞşÇçÖöÜü][A-Za-zÀ-ÖØ-öø-ÿĞğİıŞşÇçÖöÜü'\- ]{0,14}[A-Za-zÀ-ÖØ-öø-ÿĞğİıŞşÇçÖöÜü]$|^[A-Za-zÀ-ÖØ-öø-ÿĞğİıŞşÇçÖöÜü]{2}$")


def new_token(nbytes: int = 18) -> str:
    return secrets.token_urlsafe(nbytes)


def normalize_name(raw: str) -> str:
    s = unicodedata.normalize("NFC", (raw or "").strip())
    s = re.sub(r"\s+", " ", s)
    return s


def validate_name(raw: str) -> tuple[str | None, str | None]:
    """Döner (isim, hata). Hata Türkçe ürün mesajı."""
    name = normalize_name(raw)
    if len(name) < NAME_MIN:
        return None, "İsim en az 2 karakter olmalı."
    if len(name) > NAME_MAX:
        return None, "İsim en fazla 16 karakter olmalı."
    if not _NAME_RE.match(name):
        return None, "İsim yalnız harf, boşluk, tire veya kesme içerebilir."
    return name, None


def new_portal_pin() -> str:
    """4 haneli sayısal PIN (kart / SoftAP eşleştirme)."""
    return f"{secrets.randbelow(9000) + 1000}"


def normalize_setup_code(raw: str) -> str:
    return re.sub(r"\D", "", (raw or "").strip())


def new_setup_code(used: set[str] | None = None) -> str:
    """Cihaz OLED ekranında gösterilecek benzersiz 4 haneli kurulum kodu."""
    taken = set(used or ())
    for _ in range(256):
        code = f"{secrets.randbelow(9000) + 1000}"
        if code not in taken:
            return code
    for n in range(1000, 10000):
        code = str(n)
        if code not in taken:
            return code
    return f"{secrets.randbelow(9000) + 1000}"


def normalize_portal_user(raw: str) -> str:
    return re.sub(r"\s+", "", (raw or "").strip().lower())


def normalize_login_key(raw: str) -> str:
    """Türkçe büyük/küçük harf duyarsız giriş anahtarı (İ→i, I→ı)."""
    s = unicodedata.normalize("NFC", (raw or "").strip())
    s = s.replace("İ", "i").replace("I", "ı").casefold()
    return re.sub(r"\s+", " ", s)


def normalize_portal_pin(raw: str) -> str:
    return re.sub(r"\D", "", (raw or "").strip())


def empty_slot(
    agent_id: str,
    claim_token: str | None = None,
    *,
    portal_user: str | None = None,
    portal_pin: str | None = None,
    reserved: bool = False,
) -> dict:
    """Hayatı başlamamış ürün slotu (+ önceden tanımlı portal hesabı)."""
    return {
        "agent_id": agent_id,
        "name": "",
        "archetype": "",
        "blurb": "",
        "traits": {},
        "digest": "",
        "life_started": False,
        "claim_token": claim_token or new_token(),
        "viewer_token": None,
        "device_id": None,
        "device_secret": None,
        "setup_code": None,
        "reserved": bool(reserved),
        "pending_device_id": None,
        "portal_user": normalize_portal_user(portal_user or ""),
        "portal_pin": normalize_portal_pin(portal_pin or "") or new_portal_pin(),
    }


def ensure_member_fields(row: dict, *, life_started_default: bool) -> dict:
    """Eski cast satırlarını sahiplenme alanlarıyla tamamlar (test fixture → yaşam açık)."""
    out = dict(row)
    out.setdefault("digest", "")
    if "life_started" not in out:
        out["life_started"] = bool(life_started_default and (out.get("name") or "").strip())
    if not out.get("claim_token"):
        out["claim_token"] = new_token()
    out.setdefault("viewer_token", None)
    out.setdefault("device_id", None)
    out.setdefault("device_secret", None)
    out.setdefault("setup_code", None)
    out["reserved"] = bool(out.get("reserved", False))
    out.setdefault("pending_device_id", None)
    if out.get("life_started"):
        out["setup_code"] = None
        if not out.get("viewer_token"):
            out["viewer_token"] = new_token()
    # Portal: yoksa üret (eski cast yükseltme); admin sonradan değiştirebilir
    if not normalize_portal_user(str(out.get("portal_user") or "")):
        # desp-cast-03 → u03
        m = re.search(r"(\d+)$", str(out.get("agent_id") or ""))
        out["portal_user"] = f"u{m.group(1)}" if m else f"u{new_token(3)}"
    else:
        out["portal_user"] = normalize_portal_user(str(out["portal_user"]))
    pin = normalize_portal_pin(str(out.get("portal_pin") or ""))
    out["portal_pin"] = pin if len(pin) >= 4 else new_portal_pin()
    return out


def looks_like_pair_pin(raw: str) -> bool:
    """SoftAP'a uzun claim yerine 4–8 haneli PIN yazıldığında ayırt et."""
    s = (raw or "").strip()
    p = normalize_portal_pin(s)
    # Uzun claim/viewer token'ları (urlsafe) asla PIN sayılmaz
    return 4 <= len(p) <= 8 and len(s) <= 8


def is_living(row: dict | None) -> bool:
    return bool(row) and bool(row.get("life_started")) and bool((row.get("name") or "").strip())


def public_agent_row(row: dict) -> dict:
    """Cast listesinde sızdırılmayan alanlar hariç özet."""
    return {
        "agent_id": row["agent_id"],
        "name": row.get("name") or "",
        "alive_slot": is_living(row),
        "life_started": bool(row.get("life_started")),
    }
