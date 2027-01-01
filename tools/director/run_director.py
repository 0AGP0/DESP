#!/usr/bin/env python3
"""M6 Day Director: LLM (sağlayıcıdan bağımsız) → validate → wire JSON.

Akış (ARCHITECTURE_PRODUCT.md M6 + §10):
  1. Aynı agent + gün için başarılı LLM planı varsa tekrar çağırma (maliyet ≤1/gün).
  2. LLM'e karakter + digest (≤2000 kr ≈ 800 token) + katalog + dünya durumu gider.
  3. Yanıt JSON → normalize (day/agent_id/seed bizden) → validate.
  4. Hata varsa hata listesiyle yeniden dene (toplam MAX_ATTEMPTS).
  5. Hâlâ hata / LLM yoksa: source=pending (K10: şablon fallback YOK; plan yazılmaz).

Ortam değişkenleri (anahtar koda yazılmaz):
  DESP_LLM_BASE_URL  örn. https://api.example.com/v1  (OpenAI uyumlu chat/completions)
  DESP_LLM_API_KEY
  DESP_LLM_MODEL

Çıktı: <out>.json (wire: day, agent_id, seed, blocks) + <out>.meta.json
"""
from __future__ import annotations

from econ_model import WEEKLY_RENT

import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
import http.client
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Protocol

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixture_agenda as fx  # noqa: E402
import llm_resilience as lr  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import out_places as outp  # noqa: E402

ROOT = va.ROOT

MAX_DIGEST_CHARS = 2000  # ≈800 token (§10.6)
MAX_ATTEMPTS = 3
MIN_INTERVAL_S = 6.0  # genel hız sınırı ≈10 RPM; 7 agent paralel olsa da burst yok
MAX_TRANSIENT_RETRIES = 3  # uygulama katmanı tek retry (SDK yok)
DEFAULT_WORLD = {"money": 12000, "debt": 0, "invested": 0, "rent_due_in_days": 7, "rent_amount": WEEKLY_RENT, "health": 100, "mood": 70, "depression": 0, "vitality": 88}
ROOMS = ["Yatak", "Salon", "Banyo"]

SYSTEM_PROMPT = """Sen bu karaktersin. Sana verilen bilgilere bak: kim olduğu, bedeni, saati, işi, parası, evi, havası, dünü. Sonra "bu insan bugün nasıl yaşar?" diye TEK günün hayatını yaz. Seçim senin: isterse bütün gün dizi izler, isterse çalışır, isterse erken yatar. Her seçimin o günkü hale dayanan bir sebebi olsun; sebep paketteki hale uysun. Notta pakette olmayan bir hal uydurma.

Dünyanın sonuçları (seçebilirsin, sonuç yaşanır):
- İş intent=work veya intent=is ise ücret yazılır. Çalışmazsan o gün iş ücreti yoktur. Kira yine gelir.
- Öğün: evde mutfak yok. Stoktaki yemek yenir; stok boşsa dışarıdan söylenir. Yemezsen acıkırsın.
- Uyku az olursa uyku borcu birikir; iş ve sağlık düşer. Host saati düzeltmez.
- Dışarı çıkmak para harcar.
- Sağlık, hastalık, tutku ve amaç paketteki sayılardır. Nota bu sayılarla çelişen hal yazma.

Cihaz kuralları (bunlar yaşanabilirlik; ihlal reddedilir):
- Yalnızca verilen katalog `id` değerlerini kullan. Uydurma atom yazma.
- Her EV bloğunda atomlar AYNI ODADA olmalı (room alanına bak). Oda geçişi cihazda otomatik.
- Yasak atomlar: teslimat, hol_s, hol_b, hol_y, banyoya, salona, yataga.
- DIŞARI (isteğe bağlı, günde en fazla 2 blok): intent tam "out", `place` serbest Türkçe yer adı,
  atoms yalnız ["disari"]. ai="none". Süre 15–90 dk. Ev atomları out bloğuna KONMAZ.
  disari atomu ev bloğuna KONMAZ.
- Kısa toparlama atomları (sehpa, komodin, lamba, dolap, masa_topla, sehpa_sil, yatak_topla, goz_molasi, nefes, dis_fircala, cilt_bakim, tirnak_kes, lavabo_temizle) 30 dk üzeri bloklara KONMAZ.
- ai alanı: "none" | "surf" | "chat".
  * surf: blokta pc_surf veya urun_incele olsun.
  * chat: blokta tel_chat, yatakta_tel, bilmece veya ortak_oyku olsun.
- Meslek işi için intent="is" veya "work" yaz. "ders" yalnız gerçekten eğitim/çalışma amaçlıdır.
- Öğün için intent tam olarak "meal" yaz (kahvalti/oglen_yemegi/aksam_yemegi YAZMA) ve atoms ye_masa / atistir kullan. Öğün sayısı ve süresi senin kararın.
- Her blokta kısa, somut Türkçe bir `note` yaz. Ton serbest. Açık cinsel betimleme yok. Blok notu o günün havasına uysun. Kar varken yağmur veya güneş yazma. Evde mutfak yok; yemek pişirme yazma. Stokta olmayan yemeği stoktan yeme.
- Host notu paketle karşılaştırır. Enerji doluyken yorgunluk, mutfak, stokta olmayan yemek, atomun odasına uymayan yer reddedilir. Erken yatış serbesttir; sebep paketteki hale uysun.
- Bugünün yatış saatini bugünkü hal belirler. Dünkü yatış saati bugünü belirlemez. Enerji dolu ve borç yokken "erken kalktım" veya "günü erken kapatıyorum" tek başına yatış sebebi değildir.
- Gün intent="sleep" (atoms: ["uyu"]) bloğu ile BİTER: bu blok yatağa giriş saatidir.
  guidance.sleep_clock / wake_clock ve sleep_pref_min / wake_pref_min kişilik ipucudur; yatış ve uyanışı sen seçersin.
  Erken yatmak, gündüz uyumak, gece ayakta kalmak serbesttir. Uykunun sebebi paketteki hale dayansın.
  start_min+dur_min ≤ 1440; uyku bloğunun dur_min'i gün sonuna kadar (1440 − start_min) yaz. dur_min uyku süresi değildir.
- İsteğe bağlı: intent="nap" (atoms: ["uyu"]) gündüz şekerlemesi.
- Gün 0–1439 dakikadır. En fazla 32 blok. Bloklar çakışmaz. start_min 0–1439. dur_min 5–480 (uyku hariç).
- intent: küçük harf, [a-z0-9_], en fazla 23 karakter.
- plan_scope=remaining ise şu andan sonrasını yaz; yaşanmış sabahı yeniden kurma.
  Kalan gün yalnız uyku bloğu olamaz. Uyanık yaşam yaz, günü uykuyla bitir.
  Sabah hâlâ dünkü uykunun devamındaysan uyanıştan sonrasını yaz; şu andan gece yarısına kadar uyku yazma.
- Yalnızca JSON döndür. Açıklama yazma.

Çıktı şeması:
{"blocks":[{"start_min":int,"dur_min":int,"intent":str,"ai":"none|surf|chat","atoms":[str,...],"note":str,"place":str?}, ...]}
place yalnız intent=out iken zorunlu: serbest Türkçe yer adı. atoms yalnız ["disari"].
"""


class LlmClient(Protocol):
    def complete(self, system: str, user: str, category: str = "general") -> str: ...


class OpenAICompatClient:
    """OpenAI uyumlu chat/completions. stdlib; sınıflandırılmış retry + kota cooldown."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        budget=None,
        fallback_model: str | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.fallback_model = (fallback_model or "").strip() or None
        self.timeout = timeout
        self.budget = budget
        self.lock = threading.Lock()
        self.cooldown = lr.ModelCooldown()
        self.stats = {
            "http_requests": 0,
            "retries": 0,
            "http_errors": {},
            "kinds": {},
            "ok": 0,
            "waited_s": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "deferred": 0,
            "quota_blocks": 0,
        }
        self._next_slot = 0.0

    def resilience_snapshot(self) -> dict:
        with self.lock:
            return {
                "model": self.model,
                "fallback_model": self.fallback_model,
                "stats": json.loads(json.dumps(self.stats)),
                "cooldown_until": self.cooldown.snapshot(),
            }

    def _throttle(self) -> None:
        with self.lock:
            now = time.monotonic()
            start = max(now, self._next_slot)
            self._next_slot = start + MIN_INTERVAL_S
            wait = start - now
            self.stats["waited_s"] = round(self.stats["waited_s"] + wait, 1)
        if wait > 0:
            time.sleep(wait)

    def _bump(self, key: str, code: int | None = None, kind: str | None = None) -> None:
        with self.lock:
            if key == "http_requests":
                self.stats["http_requests"] += 1
            elif key == "retries":
                self.stats["retries"] += 1
            elif key == "ok":
                self.stats["ok"] += 1
            elif key == "deferred":
                self.stats["deferred"] += 1
            elif key == "quota_blocks":
                self.stats["quota_blocks"] += 1
            elif key == "error" and code is not None:
                k = str(code)
                self.stats["http_errors"][k] = self.stats["http_errors"].get(k, 0) + 1
            if kind:
                self.stats["kinds"][kind] = self.stats["kinds"].get(kind, 0) + 1

    def _models_to_try(self) -> list[str]:
        models = [self.model]
        if self.fallback_model and self.fallback_model != self.model:
            models.append(self.fallback_model)
        active = [m for m in models if not self.cooldown.is_blocked(m)]
        return active if active else []

    def complete(self, system: str, user: str, category: str = "general") -> str:
        models = self._models_to_try()
        if not models:
            self._bump("quota_blocks", kind="daily_quota")
            raise lr.DailyQuotaCooldownError(
                f"all models in daily cooldown until pacific midnight: {self.cooldown.snapshot()}"
            )

        last_exc: Exception | None = None
        for model in models:
            try:
                return self._complete_model(model, system, user, category)
            except lr.DailyQuotaCooldownError:
                raise
            except lr.PriorityDeferredError:
                self._bump("deferred", kind="priority_deferred")
                raise
            except Exception as exc:
                last_exc = exc
                # auth/bad_request: yedek modele geçme
                if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 401, 403):
                    raise
                continue
        assert last_exc is not None
        raise last_exc

    def _complete_model(self, model: str, system: str, user: str, category: str) -> str:
        if self.cooldown.is_blocked(model):
            self._bump("quota_blocks", kind="daily_quota")
            raise lr.DailyQuotaCooldownError(f"model {model} cooling down")

        body = {
            "model": model,
            "temperature": 0.8,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        last_exc: Exception | None = None

        # 1 mantıksal istek = 1 bütçe hakkı (429/5xx retry döngüsü ek bütçe yakmasın)
        if self.budget is not None:
            try:
                self.budget.consume_or_raise(category or "general")
            except lr.PriorityDeferredError:
                self._bump("deferred", kind="priority_deferred")
                raise

        for attempt in range(MAX_TRANSIENT_RETRIES + 1):
            self._bump("http_requests")
            self._throttle()
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                usage = data.get("usage") or {}
                pt = int(usage.get("prompt_tokens", 0) or 0)
                ct = int(usage.get("completion_tokens", 0) or 0)
                tt = int(usage.get("total_tokens", 0) or (pt + ct))
                if pt or ct or tt:
                    with self.lock:
                        self.stats["prompt_tokens"] += pt
                        self.stats["completion_tokens"] += ct
                        self.stats["total_tokens"] += tt
                    if self.budget is not None:
                        self.budget.record_usage(pt, ct, tt)
                self._bump("ok")
                return data["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", "replace")
                except Exception:
                    err_body = ""
                hdrs = dict(getattr(exc, "headers", {}) or {})
                kind = lr.classify_http(exc.code, err_body, hdrs)
                self._bump("error", exc.code, kind=kind)
                last_exc = exc
                if kind == "daily_quota":
                    until = self.cooldown.set_daily_quota(model)
                    self._bump("quota_blocks", kind="daily_quota")
                    raise lr.DailyQuotaCooldownError(
                        f"daily quota model={model} until={until.isoformat()}"
                    ) from exc
                if not lr.should_retry(kind, attempt, MAX_TRANSIENT_RETRIES):
                    raise
                self._bump("retries")
                delay = lr.backoff_seconds(attempt, lr.parse_retry_after(hdrs, err_body))
                with self.lock:
                    self.stats["waited_s"] = round(self.stats["waited_s"] + delay, 1)
                time.sleep(delay)
            except urllib.error.URLError as exc:
                kind = lr.classify_url_error(exc)
                self._bump("error", 0, kind=kind)
                last_exc = exc
                if not lr.should_retry(kind, attempt, MAX_TRANSIENT_RETRIES):
                    raise
                self._bump("retries")
                delay = lr.backoff_seconds(attempt, None)
                with self.lock:
                    self.stats["waited_s"] = round(self.stats["waited_s"] + delay, 1)
                time.sleep(delay)
        assert last_exc is not None
        raise last_exc


LLM_ENV_FILE = ROOT / "secrets" / "llm.env"  # git dışı; anahtar burada


def load_llm_env_file(path: Path = LLM_ENV_FILE) -> None:
    """KEY=VALUE satırlarını okur; ortam değişkeni zaten varsa onu korur."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def llm_complete(client: LlmClient, system: str, user: str, category: str = "general") -> str:
    """FakeClient'lar kategori bilmezse geriye uyumlu çağrı."""
    try:
        return client.complete(system, user, category=category)  # type: ignore[call-arg]
    except TypeError:
        return client.complete(system, user)


def client_from_env(budget=None) -> LlmClient | None:
    load_llm_env_file()
    base = os.environ.get("DESP_LLM_BASE_URL", "").strip()
    key = os.environ.get("DESP_LLM_API_KEY", "").strip()
    model = os.environ.get("DESP_LLM_MODEL", "").strip()
    fallback = os.environ.get("DESP_LLM_MODEL_FALLBACK", "").strip() or None
    if not (base and key and model):
        return None
    return OpenAICompatClient(base, key, model, budget=budget, fallback_model=fallback)


def seed_for(agent_id: str, day: str, digest: str) -> str:
    return hashlib.sha256(f"{agent_id}|{day}|{digest}".encode()).hexdigest()[:12]


def catalog_brief(catalog: dict[str, dict]) -> list[dict]:
    """Ev atomları. disari yer listesinde (places) verilir; buraya konmaz."""
    rows = []
    for atom_id, row in sorted(catalog.items()):
        if atom_id in va.BANNED_IN_AGENDA:
            continue
        if atom_id in outp.OUT_ATOM_IDS:
            continue
        rows.append(
            {
                "id": atom_id,
                "label": row.get("label", atom_id),
                "room": va.SPOT_ROOM.get(row.get("spot", ""), "?"),
                "tod": row.get("tod", ""),
                "ai": row.get("ai", "none"),
            }
        )
    return rows


def build_user_prompt(
    character: dict,
    day: str,
    world: dict,
    digest: str,
    catalog: dict[str, dict],
    errors: list[str],
) -> str:
    raw_traits = character.get("traits")
    world_ctx = dict(world)
    if "guidance" not in world_ctx:
        world_ctx["guidance"] = pers.daily_plan_guidance(raw_traits, world_ctx, day=day)
    # L7: son 3 gün ajanda ipucu
    anti = world_ctx.get("anti_repeat_hint")
    if anti:
        g = world_ctx.setdefault("guidance", {})
        notes = list(g.get("notes") or [])
        notes.append(str(anti))
        g["notes"] = notes
    # guidance.descriptors zaten var; character'da ham float/blurb yok
    g = world_ctx.get("guidance") if isinstance(world_ctx.get("guidance"), dict) else {}
    if isinstance(g, dict) and "descriptors" in g:
        g = dict(g)
        g.pop("descriptors", None)  # tek yer: character.personality
        world_ctx["guidance"] = g
    g = world_ctx.get("guidance") if isinstance(world_ctx.get("guidance"), dict) else {}
    if isinstance(g, dict):
        import sleep_model as slm
        g = dict(g)
        wake_clock = slm.clock_hhmm(g.get("wake_pref_min"))
        sleep_clock = slm.clock_hhmm(g.get("sleep_pref_min"))
        if wake_clock:
            g["wake_clock"] = wake_clock
        if sleep_clock:
            g["sleep_clock"] = sleep_clock
        world_ctx["guidance"] = g
    world_ctx.pop("last_bedtime_clock", None)
    last = world_ctx.get("last_sleep") if isinstance(world_ctx.get("last_sleep"), dict) else None
    if last is not None:
        world_ctx["last_sleep"] = {
            k: v for k, v in last.items() if k not in ("bedtime_min", "bedtime_clock")
        }
    payload = {
        "day": day,
        "character": {
            "agent_id": character["agent_id"],
            "name": character.get("name", ""),
            "personality": pers.llm_personality_of(character),
        },
        "world": world_ctx,
        "memory_digest": digest[:MAX_DIGEST_CHARS],
        "memory_retrieval": world_ctx.get("memory_retrieval"),
        "rooms": ROOMS,
        "catalog": catalog_brief(catalog),
        "places": outp.places_brief(),
        "out_rules": {
            "max_blocks": outp.MAX_OUT_BLOCKS_PER_DAY,
            "intent": "out",
            "ai": "none",
            "note": "serbest yer adı + yalnız disari atomu; günde 0–2 blok",
        },
    }
    if world_ctx.get("plan_scope") == "remaining":
        clock = world_ctx.get("now_clock") or ""
        payload["day_instruction"] = (
            f"Şu an {clock}. Bugünün yaşanmış saatlerini yeniden yazma; kalan günü bu andan itibaren yaz. "
            "Kalan gün yalnız uyku bloğu olamaz; uyanık yaşam yaz, günü uykuyla bitir. "
            "Sabah hâlâ dünkü uykunun devamındaysan uyanıştan sonrasını yaz."
        )
    if errors:
        payload["previous_errors"] = errors[:20]
        payload["rule_reminder"] = ("tek sleep bloğu ve gün onunla bitmeli (atoms içinde 'uyu', start+dur ≤1440); "
                                    "günde en az bir uyanık blok olmalı, yalnız uyku yazma; "
                                    "start_min asla 1440 olamaz; blok içi tek oda; "
                                    "yatış ve uyanış saati senin kararın, guidance yalnız ipucu; "
                                    "kısa toparlama atomları (sehpa, masa_topla, yatak_topla, dis_fircala…) 30 dk üzeri bloklara konmaz; "
                                    "not paketteki hale uysun: enerji doluyken yorgunluk, mutfak, yanlış stok, yanlış oda yazma; "
                                    "bugünün yatışını dünkü saat, erken kalkış veya sebepsiz erken kapanış belirlemez; "
                                    "son 3 günle birebir aynı ajanda yazma")
        payload["instruction"] = "Önceki denemen reddedildi. previous_errors'ı düzelt ve yeniden yaz."
    return json.dumps(payload, ensure_ascii=False, indent=2)


def parse_json_object(text: str) -> dict:
    """Model çıktısından JSON nesnesi çıkarır (```json çitlerini de kabul eder)."""
    t = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    if fence:
        t = fence.group(1)
    obj = json.loads(t)
    if not isinstance(obj, dict):
        raise ValueError("json is not an object")
    return obj


def parse_agenda_json(text: str) -> dict:
    t = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    if fence:
        t = fence.group(1)
    obj = json.loads(t)
    # Gemini json_object kipinde bile bazen {"blocks":[...]} yerine doğrudan blok dizisi döner.
    if isinstance(obj, list):
        obj = {"blocks": obj}
    if not isinstance(obj, dict):
        raise ValueError("json is not an object")
    if "blocks" not in obj:
        raise ValueError("json has no blocks")
    return obj


def normalize(raw: dict, character: dict, day: str, digest: str,
              catalog: dict[str, dict] | None = None) -> dict:
    """Kimlik ve gün alanlarını host belirler; LLM'e güvenilmez.

    Ufak onarımlar (içerik uydurma değil): start_min/dur_min sayısal sınırlara sıkıştırılır;
    sleep bloğu gün sınırını (1440) aşmasın diye dur kırpılır. Öğün/uyku kararını host vermez.
    Host ayrıca activity + block_id yazar (serbest intent tüketicilere güvenilmez).
    """
    import agenda_model as agm
    import sleep_model as slm

    blocks = []
    agent_id = character["agent_id"]
    for b in raw.get("blocks", []):
        if not isinstance(b, dict):
            continue
        start = b.get("start_min")
        dur = b.get("dur_min")
        intent = str(b.get("intent", "") or "")
        if isinstance(start, (int, float)):
            start = int(max(0, min(1435, start)))
        if isinstance(dur, (int, float)):
            dur = int(dur)
            if isinstance(start, int):
                # Gece yarısını aşan sleep (canlı hata: start=1440 / start+dur>1440) kırpılır;
                # uyku bloğunda 480 dk tavanı uygulanmaz (AI erken yatabilir). uyu atomu da uyku.
                cap = 1440 - start if slm.is_sleep_block(b) else min(480, 1440 - start)
                dur = int(max(5, min(cap, dur)))
        note = str(b.get("note", "") or "").strip()[:120]
        atoms = b.get("atoms", [])
        if not isinstance(atoms, list):
            atoms = []
        place = outp.clip_place(b.get("place"))
        # out: tek atom disari; yer adı serbest
        if intent == "out" or (outp.OUT_ATOM_IDS & {str(a) for a in atoms}):
            intent = "out"
            if not place:
                place = outp.place_of_block({"atoms": atoms, "place": place, "intent": "out"}) or ""
            atoms = [outp.OUT_ATOM]
        blk = {
            "start_min": start,
            "dur_min": dur,
            "intent": intent,
            "ai": "none" if intent == "out" else b.get("ai", "none"),
            "atoms": atoms,
            "interrupt": b.get("interrupt", "soft"),
        }
        if intent == "out" and place:
            blk["place"] = place
        if note:
            blk["note"] = note
        blk = agm.enrich_block(blk, day, agent_id, catalog)
        blocks.append(blk)
    # Son blok gün sonu uykusuysa (AI yatış saatine karar vermiştir) 1440'a kadar uzat: gece boşluğu kalmasın.
    int_blocks = [b for b in blocks if isinstance(b.get("start_min"), int)]
    if int_blocks:
        last = max(int_blocks, key=lambda b: int(b["start_min"]))
        if slm.is_sleep_block(last):
            last["dur_min"] = max(5, 1440 - int(last["start_min"]))
    return {
        "day": day,
        "agent_id": agent_id,
        "seed": seed_for(agent_id, day, digest),
        "blocks": blocks,
    }


def wire_only(agenda: dict) -> dict:
    return {k: agenda[k] for k in ("day", "agent_id", "seed", "blocks")}


def plan(
    character: dict,
    day: str,
    world: dict,
    digest: str,
    catalog: dict[str, dict],
    client: LlmClient | None,
    agenda_history: list | None = None,
) -> tuple[dict, dict]:
    """Döner: (wire, meta). Ağ/LLM hatası burada yutulur ve fixture'a düşülür."""
    import repetition_model as rpm

    errors: list[str] = []
    attempts = 0
    model = getattr(client, "model", None)
    hist = list(agenda_history or world.get("agenda_history") or [])

    if client is not None:
        for _ in range(MAX_ATTEMPTS):
            attempts += 1
            user = build_user_prompt(character, day, world, digest, catalog, errors)
            try:
                raw = parse_agenda_json(llm_complete(client, SYSTEM_PROMPT, user, "director"))
                agenda = normalize(raw, character, day, digest, catalog=catalog)
                guid = world.get("guidance") if isinstance(world.get("guidance"), dict) else None
                if not guid or "sleep_pref_min" not in guid:
                    guid = pers.daily_plan_guidance(character.get("traits"), world, day=day)
                rhythm = {
                    "wake_pref_min": int(guid.get("wake_pref_min") or 510),
                    "sleep_pref_min": int(guid.get("sleep_pref_min") or 1320),
                }
                errs = va.validate(agenda, catalog, rhythm=rhythm)
                weather = ((world.get("world") or {}).get("calendar") or {}).get("weather") or {}
                if not weather:
                    weather = ((world.get("calendar") or {}).get("weather") or {})
                cond = weather.get("condition") if isinstance(weather, dict) else ""
                if cond:
                    errs = list(errs) + va.weather_note_errors(agenda, str(cond))
                errs = list(errs) + va.fact_note_errors(agenda, world, catalog)
                # L7: birebir 3 gün + son 3 günde Jaccard ≥ 0.85
                rej = rpm.reject_clone_agenda(hist, agenda, day)
                if rej:
                    errs = list(errs) + [rej]
            except Exception as exc:
                en = type(exc).__name__
                # Infra: cycles yakılmaz (Faz 3 typed outcomes)
                infra_kind = None
                if isinstance(exc, urllib.error.HTTPError):
                    infra_kind = lr.classify_http(exc.code, "", dict(getattr(exc, "headers", {}) or {}))
                elif isinstance(exc, urllib.error.URLError):
                    infra_kind = lr.classify_url_error(exc)
                elif isinstance(exc, (TimeoutError, ConnectionError, http.client.HTTPException)):
                    infra_kind = "timeout"
                if (
                    en in ("DailyQuotaCooldownError", "PriorityDeferredError", "BudgetExhaustedError")
                    or infra_kind in ("daily_quota", "transient_429", "server_5xx", "timeout")
                ):
                    return None, {
                        "source": "pending",
                        "reason": "infra_deferred",
                        "infra": True,
                        "attempts": attempts,
                        "model": model,
                        "errors": [f"infra:{en}:{exc}"],
                    }
                errs = [f"content_rejected:exc:{en}:{exc}"]
            if not errs:
                meta = {
                    "source": "llm",
                    "director_degraded": 0,
                    "attempts": attempts,
                    "model": model,
                    # Başarılı denemenin hataları boş; önceki deneme gürültüsü meta'ya yazılmaz
                    "errors": [],
                    "prior_attempt_errors": list(errors)[:12] if errors else [],
                }
                return wire_only(agenda), meta
            errors = errs

    # K10: şablon/fixture fallback YOK. Plan üretilemediyse pending döner;
    # cihaz son onaylı planı oynatır, yoksa boş (pozisyon-only) bekler.
    meta = {
        "source": "pending",
        "reason": "llm_failed" if client is not None else "no_llm_config",
        "attempts": attempts,
        "model": model,
        "errors": errors,
        "infra": False,
    }
    return None, meta


def already_planned(out: Path, day: str) -> bool:
    meta_path = out.with_suffix(".meta.json")
    if not (out.exists() and meta_path.exists()):
        return False
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return meta.get("source") == "llm" and json.loads(out.read_text(encoding="utf-8")).get("day") == day


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--character", type=Path, required=True, help="karakter JSON (agent_id, archetype, ...)")
    ap.add_argument("--day", default=date.today().isoformat())
    ap.add_argument("--digest-file", type=Path, help="memory digest metni")
    ap.add_argument("--world", type=Path, help="dünya durumu JSON (opsiyonel)")
    ap.add_argument("--catalog", type=Path, default=va.DEFAULT_CATALOG)
    ap.add_argument("--offline", action="store_true", help="LLM'i çağırma; doğrudan fixture")
    ap.add_argument("--force", action="store_true", help="gün içinde yeniden planla")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()

    character = json.loads(args.character.read_text(encoding="utf-8"))
    if "agent_id" not in character or "archetype" not in character:
        raise SystemExit("character needs agent_id and archetype")
    digest = args.digest_file.read_text(encoding="utf-8").strip() if args.digest_file else ""
    world = dict(DEFAULT_WORLD)
    if args.world:
        world.update(json.loads(args.world.read_text(encoding="utf-8")))

    if not args.force and already_planned(args.out, args.day):
        print(f"cached: {args.out} (llm plan for {args.day}; use --force)")
        return 0

    catalog = va.load_catalog_rows(args.catalog)
    client = None if args.offline else client_from_env()
    wire, meta = plan(character, args.day, world, digest, catalog, client)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    meta.update({"day": args.day, "agent_id": character["agent_id"], "archetype": character["archetype"]})
    if wire is not None:
        args.out.write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.out.with_suffix(".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"source={meta['source']} reason={meta.get('reason','-')} attempts={meta['attempts']} out={args.out if wire is not None else 'none (pending)'}")
    return 0 if wire is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
