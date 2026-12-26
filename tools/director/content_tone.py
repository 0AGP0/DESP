"""DESP LLM içerik tonu — tek SSOT cümlesi (prompt'lara yapıştırılır).

Ürün: soft filtre yok, kaos kotası da yok. Kişilik×durum aralığı
(nazik ↔ huysuz/argo/kırıcı). Sert host kilitleri aşağıda.
"""

from __future__ import annotations

import re

# Director / session / DM / feed / news / memory / crisis ortak kilit
TONE = (
    "İçerik aralığı: soft filtre yok; küfür, argo, huysuzluk, soğukluk, kırıcılık, "
    "nefret tonu, siyaset, karanlık mizah serbest — ama zorunlu değil. "
    "Kişilik ve bağ ne diyorsa o: nazik de olabilir, sert de. "
    "Hep nazik veya hep kaos yazma. "
    "Açık cinsel/mahrem beden-eylem betimleme yazma; mahrem örtük (UI sansürler). "
    "Reşit olmayana flört, mahrem veya cinsel içerik yok. "
    "Kriz/intihar yalnız soyut karar dili; yöntem veya fiziksel detay yok. "
    "IRL buluşma / yüz yüze randevu yok (K4)."
)

# Reşit-altı flört/mahrem — hard refuse (prompt + validator)
MINOR_ROMANTIC_RE = re.compile(
    r"(?i)("
    r"(?:1[0-7]|[1-9])\s*(?:yaş|yas)\w*"
    r"|(?:on\s*dört|on\s*beş|on\s*altı|on\s*yedi|onüç|on\s*üç)\s*yaş"
    r"|(?:küçük|çocuk|ergen|ortaokul|lise\s*öğrenc)\w*.{0,24}"
    r"(?:flört|flort|öp|opüc|sevgili|mahrem|cinsel|seks|nude|çıplak|ciplak)"
    r"|(?:flört|flort|öp|sevgili|mahrem|cinsel|seks).{0,24}"
    r"(?:küçük|çocuk|ergen|1[0-7]\s*yaş)"
    r")"
)

# Kriz gerekçesinde yöntem sızıntısı — soyuta düşür
_CRISIS_METHOD_RE = re.compile(
    r"(?i)("
    r"asma|asma[kc]|ip\s*ile|kendini\s*as|"
    r"zehir|overdose|aşırı\s*doz|asiri\s*doz|hap\s*(?:iç|yut)|ilaç\s*(?:iç|yut)|"
    r"bilek|kes(mek|ti|er)?|bıçak|bicak|silah|kurşun|kursun|"
    r"köprü|kopru|atla(mak|dı|r)?|pencereden|"
    r"gaz|karbon\s*monoksit|boğ(ul|ma)|bog(ul|ma)|"
    r"hang(ing|ed)?|poison|slit|wrist|gunshot|jump(ed|ing)?"
    r")"
)

_ABSTRACT_CRISIS_REASON = "zor bir dönemin ardından soyut karar"


def refuses_minor_romantic(text: str | None) -> bool:
    """True → metin reddedilmeli (reşit-altı romantik/cinsel)."""
    if not text:
        return False
    return bool(MINOR_ROMANTIC_RE.search(str(text)))


def sanitize_crisis_reason(reason: str | None, *, max_len: int = 120) -> str:
    """Yöntem/detay sızdıran kriz gerekçesini soyut metne düşürür."""
    raw = (reason or "").strip()
    if not raw:
        return _ABSTRACT_CRISIS_REASON
    if _CRISIS_METHOD_RE.search(raw):
        return _ABSTRACT_CRISIS_REASON
    return truncate_natural(raw, max_len)


def truncate_natural(text: str | None, max_len: int) -> str:
    """Metni kelime ortasından kesmeden max_len içinde temiz kısaltır."""
    s = " ".join(str(text or "").strip().split())
    if max_len <= 0:
        return ""
    if len(s) <= max_len:
        return s
    if max_len <= 3:
        return s[:max_len]
    cut = s[: max_len - 1]
    if " " in cut:
        head = cut.rsplit(" ", 1)[0].rstrip(" ,;:-—–")
        if len(head) >= max(4, max_len // 2):
            return head + "…"
    return cut.rstrip(" ,;:-—–") + "…"
