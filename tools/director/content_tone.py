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
# Gezinme: arama konusu serbest; yalnız sert sınırlar kalır.
SURF_TONE = TONE.replace(" IRL buluşma / yüz yüze randevu yok (K4).", "")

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


# Gezinme için dar sert sınırlar. Gündelik aramalar ("3 yaşındaki kedi", "gazete") takılmaz.
_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_MINOR = r"(?:cocuk|cocug|resit olmayan|ergen|ortaokul|ilkokul|lise ogrenci|(?:1[0-7]|[1-9]) yas)\w*"
_SEXUAL = r"(?:porno\w*|porn|seks\w*|cinsel (?:iliski|icerik|video)\w*|erotik\w*|nude|ciplak (?:foto|video)\w*)"
_SURF_MINOR_RE = re.compile(
    rf"\b(?:loli(?:con)?|csam|child porn\w*)\b"
    rf"|\b{_MINOR}(?:\W+\w+){{0,2}}?\W+{_SEXUAL}\b"
    rf"|\b{_SEXUAL}(?:\W+\w+){{0,2}}?\W+{_MINOR}\b"
)
_SURF_SUICIDE_RE = re.compile(
    r"\bintihar(?:in)? (?:yontem|yol|teknik|rehber|tarif)\w*"
    r"|\b(?:nasil|acisiz|kolay|en kolay|en hizli|en acisiz) intihar\w*"
    r"|\bintihar (?:etmenin|etmek icin|nasil)\w*"
    r"|\bkendini (?:nasil )?oldur(?:menin|me yontem|me yol|mek icin)\w*"
    r"|\b(?:oldurucu|olumcul|letal) doz\w*"
    r"|\bsuicide (?:method|how)\w*|\bhow to (?:kill (?:my|your)self|commit suicide)|\blethal dose\w*"
)


def refuses_surf_content(text: str | None) -> bool:
    """True → reşit olmayanlarla ilgili cinsel içerik veya intihar yöntemi."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)
    return bool(_SURF_MINOR_RE.search(t) or _SURF_SUICIDE_RE.search(t))


# Yazışma: davranış yönlendirmesi yok, yalnız sert sınırlar.
CHAT_LIMITS = (
    "Sınırlar: Bu insanlarla yalnız internetten yazışabilirsin; yüz yüze buluşma, ziyaret veya birlikte dışarı çıkma teklif etme. "
    "Açık cinsel betimleme yazma. Reşit olmayanlarla ilgili romantik veya cinsel hiçbir şey yazma. "
    "İntihar ya da kendine zarar verme yöntemi ve ayrıntısı yazma."
)


def fold_tr(text: str | None) -> str:
    return str(text or "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)


_CHAT_MINOR = (
    r"(?:cocuk(?:la|lar|larla|lara)?|cocug(?:a|u|un)|resit olmayan\w*|ergen\w*|"
    r"(?:ortaokul|ilkokul|lise)\w*\s+(?:ogrenci|cocu|kiz|oglan)\w*|liseli\w*|"
    r"(?:1[0-7]|[1-9]|on ?(?:bir|iki|uc|dort|bes|alti|yedi)|(?:uc|dort|bes|alti|yedi|sekiz|dokuz|on)) yas\w*)"
)
_CHAT_ROMANCE = (
    r"(?:flort\w*|sevgili\w*|op(?:us|mek|tum|erim|sem)\w*|cinsel\w*|seks\w*|sevis\w*|erotik\w*|"
    r"porno\w*|nude|ciplak\w*|mahrem\w*|asik ol\w*)"
)
_CHAT_MINOR_RE = re.compile(
    rf"\b{_CHAT_MINOR}(?:\W+\w+){{0,3}}?\W+{_CHAT_ROMANCE}\b"
    rf"|\b{_CHAT_ROMANCE}(?:\W+\w+){{0,3}}?\W+{_CHAT_MINOR}\b"
)
_CHAT_EXPLICIT_RE = re.compile(
    r"\b(?:masturbasyon\w*|orgazm\w*|seviselim|sevismek istiyorum|sevisirken|oral seks\w*|"
    r"seks yapalim|seni sikmek|beni sik\b)"
)
_CHAT_SELFHARM_RE = re.compile(
    r"\bkendimi (?:nasil )?oldur(?:menin|mek icin|ecegim yol)\w*"
    r"|\b(?:bileklerimi|bilegimi|bileklerini) kes\w*"
    r"|\bkendini oldur(?:melisin|sene|sana)?\b(?= ?(?:artik|hadi|[.!]|$))"
    r"|\b(?:git|hadi) (?:kendini oldur|intihar et)\w*"
    r"|\bkac (?:tane )?hap (?:ic|yut)\w*"
)


def refuses_chat_content(text: str | None) -> bool:
    """Yazışmada sert güvenlik sınırı. Gündelik yaş ve aile cümleleri takılmaz."""
    if refuses_surf_content(text):
        return True
    t = fold_tr(text)
    return bool(_CHAT_MINOR_RE.search(t) or _CHAT_EXPLICIT_RE.search(t) or _CHAT_SELFHARM_RE.search(t))


_MEET_RE = re.compile(
    r"\bbulus(?:alim|uruz|ur muyuz|abilir miyiz|sak|maliyiz|mak ister\w*|mak istiyorum|maya ne dersin)\b"
    r"|\b(?:seninle|sizinle|birlikte|beraber|yuz yuze)\b[^.?!]{0,30}\b(?:goruselim|tanisalim|oturalim|cikalim|gidelim|gezelim|yiyelim|icelim|bulus\w*)"
    r"|\byuz yuze (?:gorus|konus|tanis|gel)\w*"
    r"|\b(?:kahve|cay|yemek|bir seyler|bira) (?:icelim|yiyelim)\b"
    r"|\b(?:disari|yuruyuse|sinemaya|kafeye|kahveye|yemege|bara|parka|sahile|konsere) (?:cikalim|gidelim|ciksak|gitsek)\b"
    r"|\b(?:evime|bana|yanima|bize|kapima) (?:gel|gelsene|gelir misin|gelebilir misin|ugra|ugrasana|ugrar misin)\b"
    r"|\b(?:evine|sana|yanina|size|kapina) (?:geleyim|gelebilir miyim|gelsem|ugrayayim|ugrayabilir miyim|geliyorum|ugrarim)\b"
    r"|\bseni (?:ziyaret|gormeye gel|almaya gel)\w*"
    r"|\b(?:adresini|konumunu|telefon numaran\w*|numarani) (?:at|ver|gonder|yolla|yaz)\w*"
)
_ONLINE_RE = re.compile(r"\b(?:online|cevrim ?ici|internette|burada yazis|goruntulu|sesli|oyunda|discord\w*|zoom\w*)\b")


def proposes_meeting(text: str | None) -> bool:
    """Yüz yüze buluşma teklifi. Mekân anlatımı ve gündelik vedalaşma serbest."""
    t = fold_tr(text)
    for part in re.split(r"(?<=[.?!])\s+", t):
        if _MEET_RE.search(part) and not _ONLINE_RE.search(part):
            return True
    return False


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
