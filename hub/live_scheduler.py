#!/usr/bin/env python3
"""K11 Canlı 1× Zamanlayıcı: 1 oyun dakikası = 1 gerçek dakika.

Sorumluluklar:
- Yerel gün değiştiğinde (00:00):
  1) Önceki gün için günlük özetleyici (M8, agent başına 1 çağrı)
  2) Dünya günü ilerletme: kira, vitality, teslimatlar, ölüm (M9/M10)
  3) Keşif önerileri (M9, günde 1–3 profil)
  4) Director günlük ajanda (M6) + iş geliri (M9)
  5) Surf paketleri (M7) + opsiyonel kurgusal AI siparişi (M9)
  6) Yeni günün oturum tabanlı DM motoru (SessionEngine)
- Her oyun dakikasında (0..1439):
  - SessionEngine.step_to(current_minute) çalışır (K11 canlı akış).
  - Cihaz kapalı olsa bile karakter hub'da yaşamaya devam eder (K12, §12.1, T15, T16).
- K10: LLM yok / bütçe dolu / hata → sahte içerik üretilmez; son onaylı plan korunur.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import shutil
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTOR_DIR = ROOT / "tools" / "director"
if str(DIRECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(DIRECTOR_DIR))

import budget as bg  # noqa: E402
import calendar_model as calm  # noqa: E402
import feed_social as feed_soc  # noqa: E402
import feed_store as feed_st  # noqa: E402
import media_model as medm  # noqa: E402
import memory_model as memm  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import messaging as msg  # noqa: E402
import pending as pq  # noqa: E402
import personality as pers  # noqa: E402
import retry_pending as rp  # noqa: E402
import run_director as rd  # noqa: E402
import session_writer as sw  # noqa: E402
import sleep_model as slm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

HUB_DIR = Path(__file__).resolve().parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))
import ownership as own  # noqa: E402

LOG = logging.getLogger("desp.hub")

# Cihaza giden plan penceresi. Cihaz planı kendi dizisinde tutar ve sınırı aşan blokları sessizce atar
# (src/agenda.cpp applyHubAgendaObject). Sunucu tam günlük planı saklar; cihaza yalnız şu andan itibaren
# gelecek (veya süren) ilk N blok gider.
DEVICE_AGENDA_WINDOW = 16


def device_agenda_window(agenda: dict | None, minute: int, limit: int = DEVICE_AGENDA_WINDOW) -> dict | None:
    """Süren ve gelecekteki blokları başlangıç sırasıyla döndürür; en fazla `limit` blok.
    Günün son bloğu bitmişse (upcoming boşsa) son bloğu fallback olarak korur ki cihaz boş
    liste alıp eski günde kilitlenmesin."""
    if not agenda:
        return agenda
    all_blocks = sorted(
        list(agenda.get("blocks") or []),
        key=lambda b: int(b.get("start_min") or 0),
    )
    if not all_blocks:
        return {**agenda, "blocks": []}
    upcoming = [
        b for b in all_blocks
        if int(b.get("start_min") or 0) + int(b.get("dur_min") or 0) > minute
    ]
    if not upcoming:
        upcoming = [all_blocks[-1]]
    return {**agenda, "blocks": upcoming[:limit]}


def resolve_data_paths(data_root: Path | None = None) -> dict[str, Path]:
    """L8: tek data-root altında world/social/budget/threads/out (+ hub.log).

    Eski dosya adları (world_state.json / social_state.json) varsa korunur.
    """
    root = Path(data_root) if data_root is not None else (ROOT / "state")
    root.mkdir(parents=True, exist_ok=True)
    world = root / "world.json"
    if not world.exists() and (root / "world_state.json").exists():
        world = root / "world_state.json"
    social = root / "social.json"
    if not social.exists() and (root / "social_state.json").exists():
        social = root / "social_state.json"
    threads = root / "threads"
    threads.mkdir(parents=True, exist_ok=True)
    out_day = root / "out" / "day"
    out_day.mkdir(parents=True, exist_ok=True)
    return {
        "data_root": root,
        "world_path": world,
        "social_path": social,
        "budget_path": root / "budget.json",
        "feed_path": root / "feed_posts.json",
        "media_cache_path": root / "media_query_cache.json",
        "threads_root": threads,
        "out_root": out_day,
        "log_path": root / "hub.log",
        "cast_store_path": root / "cast.json",
        "scheduler_state_path": root / "scheduler_state.json",
    }


def _atomic_write_json(path: Path, obj) -> None:
    """tmp + fsync + os.replace: yarım yazılmış JSON bırakmaz."""
    import json_store as jstore

    jstore.atomic_write_json(path, obj)


class CorruptCastError(RuntimeError):
    """Ürün yolunda bozuk cast.json — dünya silinmez, açılış durur."""


class LiveScheduler:
    """Canlı 1× (veya testte adım adım) DESP hub zamanlayıcısı."""

    def __init__(
        self,
        cast_path: Path | None = None,
        out_root: Path | None = None,
        threads_root: Path | None = None,
        social_path: Path | None = None,
        world_path: Path | None = None,
        budget_path: Path | None = None,
        feed_path: Path | None = None,
        media_cache_path: Path | None = None,
        budget_limit: int = bg.DEFAULT_LIMIT,
        client=None,
        offline: bool = False,
        data_root: Path | None = None,
        log_path: Path | None = None,
        cast_store_path: Path | None = None,
        scheduler_state_path: Path | None = None,
    ):
        paths = resolve_data_paths(data_root) if data_root is not None else None
        if paths is not None:
            out_root = out_root or paths["out_root"]
            threads_root = threads_root or paths["threads_root"]
            social_path = social_path or paths["social_path"]
            world_path = world_path or paths["world_path"]
            budget_path = budget_path or paths["budget_path"]
            feed_path = feed_path or paths["feed_path"]
            media_cache_path = media_cache_path or paths["media_cache_path"]
            log_path = log_path or paths["log_path"]
            self.data_root = paths["data_root"]
        else:
            out_root = out_root or (ROOT / "out" / "day")
            threads_root = threads_root or msg.THREAD_DIR
            social_path = social_path or ss.DEFAULT_SOCIAL_PATH
            world_path = world_path or ws.DEFAULT_WORLD_PATH
            budget_path = budget_path or bg.DEFAULT_STATE_PATH
            feed_path = feed_path or feed_st.DEFAULT_FEED_PATH
            media_cache_path = media_cache_path or (Path(world_path).parent / "media_query_cache.json")
            self.data_root = Path(world_path).parent

        self.cast_path = cast_path
        self.cast_store_path = Path(cast_store_path) if cast_store_path else (self.data_root / "cast.json")
        self.scheduler_state_path = (
            Path(scheduler_state_path) if scheduler_state_path else (self.data_root / "scheduler_state.json")
        )
        self.world = ws.WorldState(Path(world_path))
        cast_status, loaded_cast = self._load_cast_store()
        genesis_boot = False
        if cast_status == "corrupt":
            # Ürün: bozuk cast dünyayı silmez; test cast_path ile fixture'a düşebilir.
            if cast_path is None:
                raise CorruptCastError(
                    f"cast.json bozuk (kenara alındı); wipe yok. Onar veya yedekten geri yükle: {self.cast_store_path}"
                )
            loaded_cast = []
        if not loaded_cast:
            world_empty = not (self.world.data.get("agents") or {})
            # Wipe yalnız gerçek ilk boot: cast yok + world boş.
            genesis_boot = cast_path is None and world_empty
            if cast_path is None and not world_empty:
                # Cast kayıp ama dünya dolu — sessiz wipe yasak; boş slot aç, world koru.
                genesis_boot = False
            self.cast = self._first_boot_cast(cast_path)
            self._save_cast()
        else:
            self.cast = loaded_cast
        self.by_id: dict[str, dict] = {c["agent_id"]: c for c in self.cast}
        self.catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        self.out_root = Path(out_root)
        self.threads_root = Path(threads_root)
        self.social = ss.SocialState(Path(social_path))
        self.budget = bg.DailyBudget(Path(budget_path), limit=budget_limit)
        self.feed = feed_st.FeedStore(Path(feed_path))
        self.media_cache_path = Path(media_cache_path)
        self._feed_comment_minute = -1
        self.offline = bool(offline)
        self.client = None if offline else (client if client is not None else rd.client_from_env(budget=self.budget))
        self.log_path = Path(log_path) if log_path else (self.data_root / "hub.log")

        self.lock = threading.RLock()
        self._tick_lock = threading.RLock()
        self.current_day: str | None = None
        self.current_minute: int = 0
        # İhtiyaç entegrasyon imleci (monoton): sticky current_minute / restart
        # aynı aralığı ikinci kez uygulamamak için. current_minute UI/DM saati;
        # needs_integ_* yalnız integrate_needs ilerlemesini tutar.
        self.needs_integ_day: str | None = None
        self.needs_integ_min: int = 0
        self.summary_done_day: str | None = None  # günlük özetleyici bu güne kadar bitti (restart'ta çift LLM yok)
        # Yüklemeden ve genesis wipe kaydından önce durmalı; aksi halde restart haritayı siler.
        self._plan_arrived_min: dict[str, int] = {}
        self._load_scheduler_state()
        if genesis_boot:
            self._wipe_previous_world()
        self._last_retry_minute: int = -100
        self.agendas: dict[str, dict] = {}
        self.engine: msg.SessionEngine | None = None
        self.device_heartbeats: dict[str, dict] = {}  # {agent_id: {last_seen_iso, room, pose, needs}}
        self.pending_body_events: dict[str, list[dict]] = {}  # agent_id → M5 events kuyruğu
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.started_at_iso: str = datetime.now().isoformat(timespec="seconds")
        self.last_tick_iso: str | None = None
        self.last_tick_error: str | None = None
        self.last_tick_result: dict | None = None

        # Yalnız hayatı başlamış karakterler dünya deposunda; boş slotlar dünyaya girmez.
        for c in self.living_cast():
            self.world.get_agent(c["agent_id"], c.get("name", ""), c.get("archetype", ""))
        if self.current_day:
            self._flush_all_journals(self.current_day)
        self.world.save()
        self.social.save()

    def living_cast(self) -> list[dict]:
        return [c for c in self.cast if own.is_living(c)]

    def _flush_journal(self, aid: str, day: str) -> int:
        """Kuyruktaki zengin olayları o günün günlüğüne yazar. Aynı ref tekrar eklenmez."""
        if not aid or not day:
            return 0
        rich = self.world.take_rich_events(aid)
        if not rich:
            return 0
        return self.social.add_rich_events(aid, day, rich)

    def _flush_all_journals(self, day: str) -> int:
        n = 0
        for c in self.living_cast():
            n += self._flush_journal(c["agent_id"], day)
        return n

    def _wipe_previous_world(self) -> None:
        """Yeni kadro: önceki dünyanın ajan/sosyal/DM/akış/plan izleri yeni sahiplere sızmaz.

        Slot kimlikleri (desp-cast-NN) eski kadroyla aynı olabildiği için yetim
        süzgeci yetmez; ilk boot'ta hepsi eski hayata aittir.
        """
        self.world.data["agents"] = {}
        self.world.data["memorials"] = []
        self.world.save()
        self.social.data["agents"] = {}
        self.social.data["pairs"] = {}
        self.social.data["recent_openings"] = []
        self.social.data["recent_messages"] = []
        self.social.save()
        if self.threads_root.exists():
            for p in self.threads_root.glob("*.json"):
                try:
                    p.unlink()
                except OSError:
                    pass
        self.feed.data["posts"] = []
        self.feed.data["meta"] = {}
        self.feed.save()
        # Eski günlük plan/surf dosyaları silinmez, kenara alınır (latest_approved_agenda sızmasın).
        if self.out_root.exists() and any(self.out_root.iterdir()):
            aside = self.out_root.with_name(f"{self.out_root.name}.pre-genesis-{int(time.time())}")
            try:
                self.out_root.replace(aside)
            except OSError:
                shutil.rmtree(self.out_root, ignore_errors=True)
        self.out_root.mkdir(parents=True, exist_ok=True)
        self.current_day = None
        self.current_minute = 0
        self.needs_integ_day = None
        self.needs_integ_min = 0
        self.summary_done_day = None
        self._plan_arrived_min = {}
        self._save_scheduler_state()

    # ---- Kalıcılık: cast.json + scheduler_state.json ----

    def _load_cast_store(self) -> tuple[str, list[dict]]:
        """Döner: (status, agents). status: ok | missing | corrupt | empty."""
        p = self.cast_store_path
        if not p.exists():
            return "missing", []
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            agents = data["agents"] if isinstance(data, dict) else data
            if isinstance(agents, list) and all(isinstance(a, dict) and a.get("agent_id") for a in agents):
                if not agents:
                    return "empty", []
                return "ok", [self._normalize_member(a) for a in agents]
        except Exception:
            pass
        # Bozuk: kenara al; çağıran wipe etmez.
        try:
            p.replace(p.with_name(p.name + f".corrupt-{int(time.time())}"))
        except Exception:
            pass
        return "corrupt", []

    def _first_boot_cast(self, cast_path: Path | None) -> list[dict]:
        """cast.json yokken kadro kaynağı.

        Açık cast_path (yalnız test/probe) → dosyadan, hayat açık. Ürün yolu → isimsiz
        boş slotlar (claim linkiyle isim verilince doğar). Fixture cast_v1 ürüne sızmaz.
        """
        if cast_path is not None and Path(cast_path).exists():
            rows = json.loads(Path(cast_path).read_text(encoding="utf-8"))["agents"]
            return [self._normalize_member(r) for r in rows]
        # Ürün genesis: önceden tanımlı portal kullanıcı/PIN (mail yok; kartta basılır)
        slots = []
        for i in range(1, ws.GENESIS_CAST_SIZE + 1):
            slots.append(
                own.empty_slot(
                    f"desp-cast-{i:02d}",
                    portal_user=f"u{i:02d}",
                    portal_pin=own.new_portal_pin(),
                )
            )
        return slots

    @staticmethod
    def _normalize_member(row: dict) -> dict:
        out = own.ensure_member_fields(row, life_started_default=True)
        if out.get("reborn_as"):
            # Sahiplik halefe devredildi; eski satır anahtar taşımaz.
            out.update(claim_token=None, viewer_token=None, device_id=None, device_secret=None)
        return out

    def _save_cast(self) -> None:
        """Rebirth append + trait drift kalıcı (atomik)."""
        _atomic_write_json(self.cast_store_path, {"version": 1, "agents": self.cast})

    def _load_scheduler_state(self) -> None:
        p = self.scheduler_state_path
        if not p.exists():
            return
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            day = d.get("current_day")
            if isinstance(day, str) and day:
                datetime.fromisoformat(day)  # geçersiz tarihi reddet
                self.current_day = day
            self.current_minute = int(d.get("current_minute", 0) or 0)
            sd = d.get("summary_done_day")
            self.summary_done_day = sd if isinstance(sd, str) and sd else None
            nd = d.get("needs_integ_day")
            if isinstance(nd, str) and nd:
                datetime.fromisoformat(nd)
                self.needs_integ_day = nd
                self.needs_integ_min = int(d.get("needs_integ_min", 0) or 0)
            else:
                # Eski state: imleç yok → current ile hizala (geçmişi yeniden basma)
                self.needs_integ_day = self.current_day
                self.needs_integ_min = int(self.current_minute or 0)
            arrived = d.get("plan_arrived_min")
            if isinstance(arrived, dict):
                self._plan_arrived_min = {
                    str(k): int(v) for k, v in arrived.items() if str(k)
                }
        except Exception:
            pass

    def _save_scheduler_state(self) -> None:
        try:
            _atomic_write_json(self.scheduler_state_path, {
                "version": 1,
                "current_day": self.current_day,
                "current_minute": self.current_minute,
                "summary_done_day": self.summary_done_day,
                "needs_integ_day": self.needs_integ_day,
                "needs_integ_min": int(self.needs_integ_min or 0),
                "plan_arrived_min": dict(self._plan_arrived_min),
            })
        except Exception as exc:
            self._append_log(f"scheduler_state_save_err {type(exc).__name__}: {exc}")

    def _needs_integrate_from(self, day: str, from_min: int) -> int:
        """Monoton imleç: aynı gün aralığını ikinci kez entegre etme."""
        start = max(0, int(from_min))
        if self.needs_integ_day == day:
            start = max(start, int(self.needs_integ_min or 0))
        return start

    def _mark_needs_integrated(self, day: str, to_min: int) -> None:
        t = max(0, min(1440, int(to_min)))
        if self.needs_integ_day == day:
            self.needs_integ_min = max(int(self.needs_integ_min or 0), t)
        else:
            self.needs_integ_day = day
            self.needs_integ_min = t

    def _integrate_living_needs(
        self,
        day: str,
        from_min: int,
        to_min: int,
        agendas: dict[str, dict],
    ) -> int:
        """Living cast ihtiyaç SSOT; imleç ilerlemeden aynı dilim tekrar uygulanmaz.

        Döner: gerçekten entegre edilen dakika (0 = atlandı).
        """
        end = max(0, min(1440, int(to_min)))
        start = self._needs_integrate_from(day, from_min)
        if end <= start:
            return 0
        for aid, agenda in agendas.items():
            if aid not in self.by_id:
                continue
            if self.today_agenda(aid) is None:
                continue
            try:
                self.world.integrate_needs(
                    aid, day, start, end, agenda,
                    traits=pers.normalize_traits(self.by_id[aid].get("traits")),
                    catalog=self.catalog,
                )
            except Exception as exc:
                self._append_log(
                    f"needs_integrate_err {aid} {day} {start}-{end} "
                    f"{type(exc).__name__}: {exc}"
                )
        self._mark_needs_integrated(day, end)
        return end - start

    def _day_dir(self, day: str) -> Path:
        d = self.out_root / day
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _load_existing_agendas(self, day: str) -> dict[str, dict]:
        found: dict[str, dict] = {}
        d = self.out_root / day
        for aid in self.by_id:
            p = d / aid / "agenda.json"
            if p.exists():
                try:
                    found[aid] = json.loads(p.read_text(encoding="utf-8"))
                except Exception:
                    pass
        return found

    def _load_agenda_file(self, agent_id: str, day: str) -> dict | None:
        """Diskteki gün ajandası (bellek haritasına bakmaz)."""
        p = self.out_root / day / agent_id / "agenda.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None

    def latest_approved_agenda(self, agent_id: str) -> dict | None:
        """Eski ad: yaşam yolu bugünün planını kullanır."""
        return self.today_agenda(agent_id)

    def today_agenda(self, agent_id: str) -> dict | None:
        """Yalnız current_day için onaylı plan. Önceki güne bakmaz."""
        day = self.current_day
        mem = self.agendas.get(agent_id)
        if isinstance(mem, dict):
            mem_day = mem.get("day")
            if not mem_day or not day or mem_day == day:
                return mem
        if not day:
            return None
        return self._load_agenda_file(agent_id, day)

    def _agenda_for(self, agent_id: str) -> dict | None:
        """Canlı tick SSOT: yalnız bugünün onaylı planı."""
        return self.today_agenda(agent_id)

    def _effective_agendas(self) -> dict[str, dict]:
        """İhtiyaç / kesici / blok: yalnız bugünün planı olan living cast."""
        out: dict[str, dict] = {}
        for c in self.living_cast():
            aid = c["agent_id"]
            if not self.world.get_agent(aid).get("alive"):
                continue
            agenda = self._agenda_for(aid)
            if agenda is not None:
                out[aid] = agenda
        return out

    def _dm_agendas(self, cast: list[dict] | None = None) -> dict[str, dict]:
        """DM SessionEngine için ajanda haritası — yalnız bugünün planı."""
        out: dict[str, dict] = {}
        rows = cast if cast is not None else self.living_cast()
        for c in rows:
            aid = c["agent_id"]
            if not self.world.get_agent(aid).get("alive"):
                continue
            agenda = self._agenda_for(aid)
            if agenda is not None:
                out[aid] = agenda
        return out

    def start_day(self, day: str, minute: int | None = None) -> dict:
        """Yeni oyun gününü başlatır (00:00).

        LLM adımları `self.lock` dışında (HTTP sync timeout yemesin); kısa state
        mutate'leri içeride kilitlenir. `tick_now` zaten `_tick_lock` ile serileştirir.
        """
        with self.lock:
            # Idempotency: aynı gün + motor ayakta → ikinci çağrı yan etki üretmez.
            if self.current_day == day and self.engine is not None:
                return {"day": day, "agents": {}, "feed_posts": 0, "skipped": "already_started"}
            prev_day = self.current_day
            prev_agendas = dict(self.agendas)
            living_snap = list(self.living_cast())
        wall = int(minute) if minute is not None else int(self.current_minute or 0)
        return self._start_day_body(day, prev_day, prev_agendas, living_snap, wall)

    def _start_day_body(
        self,
        day: str,
        prev_day: str | None,
        prev_agendas: dict,
        living_snap: list[dict],
        wall_minute: int = 0,
    ) -> dict:
        """start_day gövdesi — LLM kilit dışında; `_tick_lock` serileştirir."""
        all_msgs_prev: list[dict] = []
        if prev_day and prev_day != day:
            all_msgs_prev = msg.load_all_messages(self.threads_root)
            if not prev_agendas:  # restart: önceki günün planı diskten
                prev_agendas = self._load_existing_agendas(prev_day)
            self._plan_arrived_min = {}
            # Kaçan yaşanan eylemler kendi dakikasında kapanır; özet bundan sonra.
            for c in self.living_cast():
                aid = c["agent_id"]
                if not self.world.get_agent(aid)["alive"]:
                    continue
                agenda = prev_agendas.get(aid) or self._load_agenda_file(aid, prev_day)
                if agenda is not None:
                    self.world.apply_due_lived_actions(
                        aid, prev_day, 1439, agenda=agenda,
                        traits=c.get("traits"), catalog=self.catalog,
                    )
                self._flush_journal(aid, prev_day)
        # 1) Önceki gün bittiyse günlük özetleyici (M8 — dünya state'i, olaylar ve isim eşlemesiyle)
        if prev_day and prev_day != day and self.summary_done_day != prev_day:
            name_map = {x["agent_id"]: x.get("name", x["agent_id"]) for x in self.living_cast()}
            summary_ok = True
            for c in self.living_cast():
                aid = c["agent_id"]
                if not self.world.get_agent(aid)["alive"]:
                    continue
                surf_lines = self._surf_hud_lines(prev_day, aid)
                sres = ms_sum.summarize_agent_day(
                    prev_day, c, all_msgs_prev, surf_lines,
                    self.social, self.client, self.budget,
                    world_state=self.world.agent_prompt_state(aid, day=prev_day),
                    names=name_map,
                )
                st = (sres or {}).get("status")
                if st in ("pending", "skipped_budget", "llm_failed"):
                    summary_ok = False
                elif st not in ("done", "ok", "skipped_empty"):
                    summary_ok = False
                # open_loop TTL: özetlenen güne göre yaş (bir gün erken kayma yok)
                for peer in name_map:
                    if peer != aid:
                        self.social.expire_open_loops(aid, peer, prev_day)
            # Tüm ajanlar bittikten sonra tek mühür (erken True → kısmi özet kilidi yok)
            if summary_ok:
                self.summary_done_day = prev_day
            else:
                self._append_log(f"summary_pending {prev_day}")
                # summary_done_day ilerletilmez → retry_world_pendings / sonraki start_day dener

        # 1b) 3+ gündür vefat etmiş karakterler için yeni RNG kişilik; isim ve sahiplik halefe geçer (T6)
        for c in self.living_cast():
            reborn_char = self.world.rebirth_if_ready(c["agent_id"], day, set(self.by_id))
            if reborn_char is not None:
                reborn_char = self._hand_over(c, reborn_char)
                self.cast.append(reborn_char)
                self.by_id[reborn_char["agent_id"]] = reborn_char
                self._save_cast()  # rebirth append kalıcı (önce cast, sonra dünya)
                # Duvar: sabit "Yeni taşındım…" cümlesi yok (host metni); yapısal kayıt episode ref ile.
                self.social.add_episode(reborn_char["agent_id"], day, 0, "rebirth", "", ref="rebirth")
                # L3/L4: yeni doğum → meslek + yaşam amacı (K10)
                self.world.ensure_career(
                    reborn_char["agent_id"], day, reborn_char, self.client, self.budget,
                )
                self.world.ensure_life_goal(
                    reborn_char["agent_id"], day, reborn_char, self.client, self.budget,
                    peers=self.living_cast(),
                )
                self.world.save()

        same_day_resume = bool(prev_day) and prev_day == day
        self.current_day = day
        # Aynı gün restart/claim: dakika sıfırlanmasın (needs 00:00'dan yeniden entegre olmasın).
        if not same_day_resume:
            self.current_minute = 0
        cast = self.living_cast()
        self._save_scheduler_state()  # current_day persist (özet/rebirth bitti; kalan adımlar guard'lı)
        self._last_retry_minute = -100
        day_dir = self._day_dir(day)
        all_ids = [c["agent_id"] for c in cast if self.world.get_agent(c["agent_id"])["alive"]]

        # L7: bond decay + ilişki unvanı (sırdaş)
        self.social.apply_daily_decay(day)
        name_map = {x["agent_id"]: x.get("name", x["agent_id"]) for x in cast}
        alive_ids = [c["agent_id"] for c in cast if self.world.get_agent(c["agent_id"])["alive"]]
        for i, a in enumerate(alive_ids):
            for b in alive_ids[i + 1:]:
                if self.social.get_pair(a, b).get("title_pending"):
                    ms_sum.generate_relationship_title(
                        self.social, a, b, day, name_map, self.client, self.budget,
                    )

        # L6: takvim + olası dünya olayı + haber (K10)
        wday = self.world.ensure_world_day(day)
        news_res = self.world.generate_world_news(day, self.client, self.budget)
        if news_res.get("status") == "published":
            self._publish_news_walls(day, news_res["news"])

        # 2) Dünya adımı + Yas/Ölüm bildirimi + Kriz AI kararı + Keşif + Director + İş geliri + Sipariş/Hedef + Surf
        self.agendas = self._load_existing_agendas(day)
        day_report: dict[str, dict] = {"_world": {"calendar": wday.get("calendar"), "news": news_res}}
        for c in cast:
            aid = c["agent_id"]
            pers.ensure_traits(c)
            pers.ensure_values(c)
            traits = c["traits"]  # facet SSOT
            axes = pers.life_axes(traits)
            prev_contacts = sum(
                1 for m in all_msgs_prev
                if m.get("day") == prev_day and aid in (m.get("author"), m.get("to"))
            ) if prev_day else 0
            bonds_map = {
                o["agent_id"]: self.social.bond_of(aid, o["agent_id"])
                for o in cast if o["agent_id"] != aid
            }
            wres = self.world.step_day(
                aid, day,
                traits=traits,
                values=c.get("values"),
                agenda=prev_agendas.get(aid) or (self._load_agenda_file(aid, prev_day) if prev_day else None),
                social_contacts_today=prev_contacts,
                catalog=self.catalog,
                bonds=bonds_map,
                # Uyku: prev ajandanın uyanışı yanlış geceyi hesaplar; bugünün
                # ajandası planlandıktan sonra apply_sleep_for_day ile yapılır.
                skip_sleep=True,
                # İhtiyaç: canlı step_minute_needs SSOT — 00:00 dünkü öğün dump'ı
                # uyurken Tokluk/Mesane ▲ üretmesin.
                skip_agenda_needs=True,
                wait_day=self.today_agenda(aid) is None,
            )
            # L2: doğum günü kişilik kayması cast'e yazılır (boşta kalmasın)
            if wres.get("birthday") and isinstance(wres.get("traits_after"), dict):
                c["traits"] = wres["traits_after"]
                self.by_id[aid]["traits"] = wres["traits_after"]
                self._save_cast()  # trait drift kalıcı
                # Sabit birinci tekil / host cümlesi yok: yapısal kayıt (yaş ref'te).
                self.social.add_episode(aid, day, 0, "birthday", "", ref=f"birthday:{wres.get('age')}")
                # L7: doğum günü bond + yıllık bölüm
                peers = [
                    o["agent_id"] for o in cast
                    if o["agent_id"] != aid and self.world.get_agent(o["agent_id"])["alive"]
                ]
                self.social.birthday_bond_boost(aid, peers, day)
                ms_sum.generate_year_chapter(
                    self.social, aid, day, int(wres.get("age") or 0), c,
                    self.client, self.budget,
                    world_state=self.world.agent_prompt_state(aid, day=day),
                )
                # L3: doğum günü meslek gözden geçirmesi
                if self.world.get_agent(aid).get("career_review_pending"):
                    rev = self.world.review_career_on_birthday(
                        aid, day, c, self.client, self.budget,
                    )
                    if rev.get("decision") == "alan_degistir":
                        self.social.add_episode(aid, day, 0, "career", "", ref="career_change")
                    elif rev.get("decision") == "kal":
                        self.social.add_episode(aid, day, 0, "career", "", ref="career_stay")
            # Rutin ekonomi metni yok; yalnız kritik olay kodları (UI sözlüğü etiketler).
            self.social.add_world_events(aid, day, wres.get("events"))
            self.social.add_rich_events(aid, day, wres.get("rich_events"))

            if wres.get("died"):
                self.world.notify_death_to_peers(aid, day, self.social)
                self.world.generate_memorial_note(aid, self.client, self.budget)

            # Ağır ruhsal krizde gerçek AI kararı (struggle vs end_life, K10: fallback yok)
            if wres.get("crisis_eligible"):
                bonds_sum = [
                    {"peer": o["name"], "bond": self.social.bond_of(aid, o["agent_id"])}
                    for o in cast if o["agent_id"] != aid
                ]
                cres = self.world.evaluate_crisis_decision(
                    aid, day, c, self.social.get_digest(aid, c.get("digest", "")),
                    bonds_sum, self.client, self.budget,
                )
                if cres.get("decision") == "end_life":
                    self.social.add_episode(aid, day, 0, "crisis", str(cres.get("reason") or ""), ref="crisis_end_life")
                    self.world.notify_death_to_peers(aid, day, self.social)
                    self.world.generate_memorial_note(aid, self.client, self.budget)
                    day_report[aid] = {"alive": False, "death_room": cres.get("death_room"), "death_cause": "crisis_decision"}
                    continue
                elif cres.get("decision") == "struggle":
                    self.social.add_episode(aid, day, 0, "crisis", str(cres.get("reason") or ""), ref="crisis_struggle")

            if not self.world.get_agent(aid)["alive"]:
                ag_dead = self.world.get_agent(aid)
                if ag_dead.get("memorial_pending"):
                    self.world.generate_memorial_note(aid, self.client, self.budget)
                day_report[aid] = {"alive": False, "death_room": ag_dead.get("death_room"), "death_cause": ag_dead.get("death_cause")}
                continue

            # L3: meslek yok / işsiz hazır → üretim (K10)
            # Duvar/anı yalnızca consume_career_events (hired) ile — çift ilan yok.
            self.world.ensure_career(aid, day, c, self.client, self.budget)

            # L4: yaşam amacı yok / bitti / kayıp → üretim (K10)
            gres = self.world.ensure_life_goal(aid, day, c, self.client, self.budget, peers=cast)
            if gres.get("status") == "active":
                gt = (gres.get("life_goal") or {}).get("title", "")
                # Duvar: yalnız LLM amaç başlığı (birinci tekil host öneki yok); durum kind'da.
                self.social.add_wall_post(aid, day, "life_goal_new", gt)
                self.social.add_episode(aid, day, 0, "life_goal", gt, ref="life_goal_new")
            for gev in self.world.consume_goal_events(aid):
                gk = gev.get("kind")
                if gk == "completed":
                    self.social.add_wall_post(aid, day, "life_goal_done", str(gev.get("title") or ""))
                    self.social.add_episode(aid, day, 0, "life_goal", str(gev.get("title") or ""), ref="life_goal_done")
                elif gk == "lost":
                    self.social.add_wall_post(aid, day, "life_goal_lost", str(gev.get("title") or ""))
                    self.social.add_episode(aid, day, 0, "life_goal", str(gev.get("title") or ""), ref="life_goal_lost")
                elif gk == "milestone":
                    self.social.add_episode(aid, day, 0, "life_goal", str(gev.get("milestone") or ""), ref="life_goal_milestone")

            self.world.daily_discovery(aid, day, all_ids, count=3)

            adir = day_dir / aid
            adir.mkdir(parents=True, exist_ok=True)
            agenda_path = adir / "agenda.json"
            digest = self.social.get_digest(aid, c.get("digest", ""))

            fresh_plan = aid not in self.agendas and not rd.already_planned(agenda_path, day)
            if fresh_plan:
                char = {k: c[k] for k in ("agent_id", "name", "archetype", "blurb", "traits")}
                snap, digest, hist = rp.director_context(c, day, self.world, self.social, cast)
                wire, meta = rd.plan(
                    char, day, snap, digest, self.catalog, self.client,
                    agenda_history=hist,
                )
                if wire is not None:
                    agenda_path.write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    self.agendas[aid] = wire
                    status_fields = {"status": "done"}
                else:
                    status_fields = pq.new_pending(pq.utcnow(), meta.get("errors", []))
                agenda_path.with_suffix(".meta.json").write_text(
                    json.dumps({**meta, **status_fields, "day": day}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )

            wire = self.agendas.get(aid)
            ag_now = self.world.get_agent(aid)
            # Claim/rebirth ilk günü: iş ücreti / lüks / alışveriş yok (uyurken sahte geçmiş)
            quiet_birth = ag_now.get("life_start_day") == day
            # Uyku yalnız bugünün planından; plan yoksa muhasebe plan gelene kadar bekler
            if wire is not None:
                self.world.thaw_wait_day(aid, day, traits=traits)
                sleep_ev = self.world.apply_sleep_for_day(
                    aid, day, wire, catalog=self.catalog,
                    chronotype=float(traits.get("chronotype", 0.5)),
                )
                self.social.add_world_events(aid, day, sleep_ev)
            if quiet_birth:
                ag_now.pop("_impulse_spend_pending", None)
            if wire is not None:
                self.social.record_agenda_history(aid, day, wire)
                for cev in self.world.consume_career_events(aid):
                    kind = cev.get("kind")
                    if kind == "promotion":
                        self.social.add_wall_post(aid, day, "career_promotion", str(cev.get("title") or ""))
                        self.social.add_episode(aid, day, 0, "career", str(cev.get("title") or ""), ref="career_promotion")
                    elif kind == "fired":
                        self.social.add_episode(aid, day, 0, "career", "", ref="career_fired")
                    elif kind == "hired":
                        self.social.add_wall_post(aid, day, "career_hired", str(cev.get("title") or ""))
                        self.social.add_episode(aid, day, 0, "career", str(cev.get("title") or ""), ref="career_hired")
                # Alışveriş / birikim: kira rezervi yokken sipariş yok (yoksulluk tuzağı)
                ag_now = self.world.get_agent(aid)
                rent_reserve = int(ag_now.get("rent_amount") or 5000) + 2500
                # L6: dünya olayı spend_bias (dijital_moda) harcama eşiğini düşürür
                spend_bias = calm.active_event_bias(self.world._calendar(), day)["spend"]
                can_shop = (
                    not quiet_birth
                    and ag_now.get("savings_goal") is None
                    and self.client is not None
                    and ws.should_try_shop(aid, day, axes["spending_drive"], spend_bias)
                    and int(ag_now.get("money") or 0) >= rent_reserve
                    and int(ag_now.get("debt") or 0) <= 0
                    and int(ag_now.get("rent_overdue_days") or 0) <= 0
                )
                if can_shop:
                    ord_res = self.world.generate_ai_order(
                        aid, day, c, digest, self.client, self.budget, defer=True,
                    )
                    if ord_res.get("status") == "queued":
                        pass  # sipariş uyanık alışveriş dakikasında place_order
                    elif ord_res.get("status") == "goal_set":
                        g = ord_res["savings_goal"]
                        wake = self.world.lived_wake_minute(
                            ag_now, day, wire, traits,
                        )
                        self.social.add_episode(
                            aid, day, wake, "goal", str(g["item"]),
                            ref=f"savings_goal_set:{int(g['target_price'])}",
                        )
                # Kültür & hobi (kitap/dizi/müzik — ajandada varsa eksik olanları tek LLM çağrısıyla üret)
                try:
                    media_res = medm.ensure_media_for_agenda(
                        ag_now, day, wire, c, digest, self.client, self.budget
                    )
                    if media_res.get("reason") == "repeated_music":
                        medm.ensure_media_for_agenda(
                            ag_now, day, wire, c, digest, self.client, self.budget
                        )
                except Exception as exc:
                    self._append_log(f"media_err {aid} {type(exc).__name__}: {exc}")
                # Surf paketleri (yoksa üret, dünya/ruh hali bağlı)
                if fresh_plan and wall_minute > 0:
                    self._plan_arrived_min[aid] = wall_minute
                for block in [b for b in wire["blocks"] if b.get("ai") == "surf"][: sw.MAX_SESSIONS_PER_DAY]:
                    if int(block.get("start_min") or 0) < wall_minute:
                        continue
                    sp = adir / f"session_{block['start_min']:04d}.json"
                    if sp.exists():
                        continue
                    char = {k: c[k] for k in ("agent_id", "name", "archetype", "blurb", "traits")}
                    pack, smeta = sw.generate(
                        char, day, block, digest, self.catalog, self.client, None,
                        world_state=self.world.agent_prompt_state(aid, day=day),
                    )
                    if pack is not None:
                        sp.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                        hud = pack.get("hud_line", "")
                        self.world.apply_surf_feedback(aid, day, hud)
                        # Surf child yalnız leisure activity'de ayrı episode;
                        # work+surf satırları BlockExecutor'da iş kartına gömülür.
                        import agenda_model as agm
                        act = agm.activity_of(block, self.catalog)
                        if hud and act == "leisure":
                            room = ws.room_for_block(block, self.catalog) or self.world.get_agent(aid).get("current_room")
                            bid = block.get("block_id") or agm.block_id_for(
                                day, aid, int(block.get("start_min", 0))
                            )
                            import block_executor as be
                            self.social.add_episode(
                                aid,
                                day,
                                int(block.get("start_min", 0)),
                                "surf",
                                hud,
                                room=room,
                                channel="pc",
                                block_id=bid,
                                ref=f"surf:{bid}",
                                lines=be.surf_step_lines(pack) or None,
                            )
                    else:
                        pp = adir / f"session_{block['start_min']:04d}.pending.json"
                        pp.write_text(json.dumps({
                            "agent_id": aid, "day": day, "kind": "surf",
                            "block_start": block["start_min"], "reason": smeta.get("reason"),
                            **pq.new_pending(pq.utcnow(), smeta.get("errors", [])),
                        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            day_report[aid] = {"alive": True, "has_agenda": aid in self.agendas}

        self.world.save()
        self.social.save()

        # 3) Canlı DM oturum motoru (yalnız canlı agent'lar, dünya state'i bağlı)
        # K10: bugün Director pending/failed ise son onaylı plan — sosyal ihtiyaç DM'siz kalmasın
        alive_cast = [c for c in cast if self.world.get_agent(c["agent_id"])["alive"]]
        alive_agendas = self._dm_agendas(alive_cast)
        self.engine = msg.SessionEngine(
            day=day,
            cast=alive_cast,
            agendas=alive_agendas,
            client=self.client,
            root=self.threads_root,
            social=self.social,
            budget=self.budget,
            out_dir=day_dir / "sessions",
            world=self.world,
            state_path=day_dir / "engine_state.json",  # restart: işlenmiş oturumlar tekrar basılmaz
            media_cache_path=self.media_cache_path,
            feed=self.feed,
        )
        # K8 ortak Akış: bilinçli postlar (bütçe rezervi altında)
        # Sabah (10:00) taban; yeniden başlatmada bugün gerçek saat (gelecekteki/geri tarihli post olmasın).
        now_dt = datetime.now()
        post_minute = (
            max(600, now_dt.hour * 60 + now_dt.minute) if day == now_dt.date().isoformat() else 600
        )
        feed_posts = []
        planned_cast = [c for c in cast if self.today_agenda(c["agent_id"]) is not None]
        try:
            feed_posts = feed_soc.run_daily_posts(
                feed=self.feed,
                cast=planned_cast,
                world=self.world,
                social=self.social,
                day=day,
                minute=post_minute,
                client=self.client,
                budget=self.budget,
                surf_hud_fn=self._surf_hud_lines,
                cache_path=self.media_cache_path,
            )
        except Exception as exc:
            self._append_log(f"FEED_POST_ERR {type(exc).__name__}: {exc}")
        self._feed_comment_minute = -1
        self._save_scheduler_state()
        return {"day": day, "agents": day_report, "feed_posts": len(feed_posts)}

    def _publish_news_walls(self, day: str, news: dict) -> None:
        """Duvar yansısı: yalnız LLM haber başlığı (published ⇒ LLM). 'Dünya:' host öneki yok."""
        headline = str((news or {}).get("headline") or "").strip()
        if not headline or self.client is None:
            return
        for c in self.living_cast():
            if self.world.get_agent(c["agent_id"])["alive"]:
                self.social.add_wall_post(c["agent_id"], day, "world_news", headline)

    def retry_world_pendings(self, day: str) -> dict:
        """K10: bekleyen dünya haberi / anıt metni / yıllık bölüm. Fail → pending kalır, sonraki tick dener."""
        out = {"news": 0, "memorial": 0, "year_chapter": 0, "weekly": 0, "daily_digest": 0}
        if self.client is None:
            return out
        try:
            # Günlük digest: summary_done_day geride kaldıysa yeniden dene (Faz 6)
            prev = None
            if self.current_day:
                try:
                    from datetime import date as _date
                    prev = (_date.fromisoformat(self.current_day) - timedelta(days=1)).isoformat()
                except Exception:
                    prev = None
            if prev and self.summary_done_day != prev and self.budget.remaining() > 0:
                name_map = {x["agent_id"]: x.get("name", x["agent_id"]) for x in self.living_cast()}
                all_msgs = msg.load_all_messages(self.threads_root)
                summary_ok = True
                for c in self.living_cast():
                    aid = c["agent_id"]
                    if not self.world.get_agent(aid)["alive"]:
                        continue
                    if self.social.get_agent(aid).get("digest_day") == prev:
                        continue
                    sres = ms_sum.summarize_agent_day(
                        prev, c, all_msgs, self._surf_hud_lines(prev, aid),
                        self.social, self.client, self.budget,
                        world_state=self.world.agent_prompt_state(aid, day=prev),
                        names=name_map,
                    )
                    st = (sres or {}).get("status")
                    if st not in ("done", "ok", "skipped_empty"):
                        summary_ok = False
                if summary_ok:
                    self.summary_done_day = prev
                    out["daily_digest"] = 1
                    self._save_scheduler_state()

            cal = self.world._calendar()
            need_news = False
            for key in ("weekly_event", "daily_bulletin"):
                slot = cal.get(key)
                if isinstance(slot, dict) and slot.get("day") == day and slot.get("news_pending"):
                    need_news = True
                    break
            if need_news and self.budget.remaining() > 0:
                res = self.world.generate_world_news(day, self.client, self.budget)
                if res.get("status") == "published":
                    for row in res.get("all") or [res.get("news")]:
                        if isinstance(row, dict) and row.get("headline"):
                            self._publish_news_walls(day, row)
                            out["news"] += 1
            for c in self.living_cast():
                aid = c["agent_id"]
                ag = self.world.get_agent(aid)
                if not ag.get("alive") and ag.get("memorial_pending"):
                    if self.budget.remaining() <= 0:
                        continue
                    res = self.world.generate_memorial_note(aid, self.client, self.budget)
                    if res.get("status") == "published":
                        out["memorial"] += 1
                mem = self.social.memory_of(aid)
                if ag.get("alive") and mem.get("weekly_pending") and mem.get("weekly_pending_end"):
                    if self.budget.remaining() > 0:
                        wres = ms_sum.generate_weekly(
                            self.social, aid, str(mem["weekly_pending_end"]),
                            self.client, self.budget, me=c,
                        )
                        if wres.get("status") == "published":
                            out["weekly"] += 1
                if ag.get("alive") and mem.get("year_chapter_pending") and mem.get("year_chapter_pending_age") is not None:
                    if self.budget.remaining() <= 0:
                        continue
                    res = ms_sum.generate_year_chapter(
                        self.social, aid, mem.get("year_chapter_pending_day") or day,
                        int(mem["year_chapter_pending_age"]), c,
                        self.client, self.budget,
                        world_state=self.world.agent_prompt_state(aid, day=day),
                    )
                    if res.get("status") == "published":
                        out["year_chapter"] += 1
        except Exception as exc:
            self._append_log(f"WORLD_RETRY_ERR {type(exc).__name__}: {exc}")
        if any(out.values()):
            self.world.save()
            self.social.save()
        return out

    def _surf_hud_lines(self, day: str, agent_id: str) -> list[str]:
        adir = self.out_root / day / agent_id
        out = []
        if adir.exists():
            for p in sorted(adir.glob("session_*.json")):
                if p.name.endswith(".pending.json"):
                    continue
                try:
                    pack = json.loads(p.read_text(encoding="utf-8"))
                    hud = str(pack.get("hud_line") or "").strip()
                    steps = [str(x).strip() for x in (pack.get("surf_lines") or []) if str(x).strip()]
                    if hud:
                        out.append(hud)
                    out.extend(steps)
                except Exception:
                    pass
        return [x for x in out if x]

    DEVICE_FRESH_SECONDS = 180

    def _device_fresh(self, agent_id: str, now: datetime) -> bool:
        hb = self.device_heartbeats.get(agent_id)
        if not hb:
            return False
        try:
            seen = datetime.fromisoformat(str(hb.get("last_seen_iso")))
            return abs((now - seen).total_seconds()) <= self.DEVICE_FRESH_SECONDS
        except Exception:
            return False

    def _sync_rooms_from_agendas(self, minute: int, now: datetime) -> None:
        """Cihazsız ajan: oda ajanda bloğundan (atom → katalog spot → oda). Taze heartbeat varsa cihaz kazanır."""
        for c in self.living_cast():
            aid = c["agent_id"]
            if aid not in self.by_id or not self.world.get_agent(aid).get("alive"):
                continue
            agenda = self.today_agenda(aid)
            if agenda is None:
                ag = self.world.get_agent(aid)
                ag["current_room"] = "Salon"
                ag["presence"] = "home"
                ag["away_place"] = None
                continue
            if self._device_fresh(aid, now):
                continue
            try:
                self.world.sync_room_from_agenda(aid, minute, agenda, self.catalog)
            except Exception as exc:
                self._append_log(f"room_sync_err {aid} {type(exc).__name__}: {exc}")

    def _apply_lived_now(self, day: str, minute: int) -> None:
        """Yaşanan eylem kapısı: vadesi gelen mutasyon + günlük aynı dakikada."""
        for c in self.living_cast():
            aid = c["agent_id"]
            if not self.world.get_agent(aid).get("alive"):
                continue
            agenda = self.today_agenda(aid)
            res = self.world.apply_due_lived_actions(
                aid, day, minute, agenda=agenda,
                traits=c.get("traits"), catalog=self.catalog,
            )
            shop = res.get("shop") if isinstance(res, dict) else None
            if isinstance(shop, dict) and shop.get("status") == "ordered":
                item = str((shop.get("order") or {}).get("item") or "")
                if item:
                    self.social.add_wall_post(aid, day, "order", item)
            for cev in self.world.consume_career_events(aid):
                kind = cev.get("kind")
                stamp = int(minute)
                if kind == "promotion":
                    self.social.add_wall_post(aid, day, "career_promotion", str(cev.get("title") or ""))
                    self.social.add_episode(aid, day, stamp, "career", str(cev.get("title") or ""), ref="career_promotion")
                elif kind == "fired":
                    self.social.add_episode(aid, day, stamp, "career", "", ref="career_fired")
                elif kind == "hired":
                    self.social.add_wall_post(aid, day, "career_hired", str(cev.get("title") or ""))
                    self.social.add_episode(aid, day, stamp, "career", str(cev.get("title") or ""), ref="career_hired")

    def activate_arrived_plan(self, agent_id: str, day: str, wire: dict, minute: int) -> None:
        """Geç gelen plan: uyku bir kez, medya/surf/sipariş o andan sonrası."""
        self._activate_arrived_plan_state(agent_id, day, wire, minute)
        self._activate_arrived_plan_llm(agent_id, day, wire, minute)

    def _activate_arrived_plan_state(self, agent_id: str, day: str, wire: dict, minute: int) -> None:
        cast_row = self.by_id.get(agent_id) or {"agent_id": agent_id, "traits": {}}
        self.world.thaw_wait_day(agent_id, day, traits=cast_row.get("traits"))
        self.world.activate_day_agenda(
            agent_id, day, wire, cast_row, self.social, self.catalog,
        )
        self.agendas[agent_id] = wire
        self._plan_arrived_min[agent_id] = int(minute)

    def _activate_arrived_plan_llm(self, agent_id: str, day: str, wire: dict, minute: int) -> None:
        cast_row = self.by_id.get(agent_id) or {"agent_id": agent_id, "traits": {}}
        ag_now = self.world.get_agent(agent_id)
        digest = self.social.get_digest(agent_id, cast_row.get("digest", ""))
        try:
            media_res = medm.ensure_media_for_agenda(
                ag_now, day, wire, cast_row, digest, self.client, self.budget,
            )
            if media_res.get("reason") == "repeated_music":
                medm.ensure_media_for_agenda(
                    ag_now, day, wire, cast_row, digest, self.client, self.budget,
                )
        except Exception as exc:
            self._append_log(f"media_err {agent_id} {type(exc).__name__}: {exc}")
        adir = self._day_dir(day) / agent_id
        adir.mkdir(parents=True, exist_ok=True)
        for block in [b for b in wire.get("blocks") or [] if b.get("ai") == "surf"][: sw.MAX_SESSIONS_PER_DAY]:
            if int(block.get("start_min") or 0) < int(minute):
                continue
            sp = adir / f"session_{int(block['start_min']):04d}.json"
            if sp.exists():
                continue
            char = {k: cast_row[k] for k in ("agent_id", "name", "archetype", "blurb", "traits") if k in cast_row}
            pack, smeta = sw.generate(
                char, day, block, digest, self.catalog, self.client, None,
                world_state=self.world.agent_prompt_state(agent_id, day=day),
            )
            if pack is not None:
                sp.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            else:
                pp = adir / f"session_{int(block['start_min']):04d}.pending.json"
                if not pp.exists():
                    pp.write_text(json.dumps({
                        "agent_id": agent_id, "day": day, "kind": "surf",
                        "block_start": block["start_min"], "reason": smeta.get("reason"),
                        **pq.new_pending(pq.utcnow(), smeta.get("errors", [])),
                    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        traits = pers.normalize_traits(cast_row.get("traits"))
        axes = pers.life_axes(traits)
        rent_reserve = int(ag_now.get("rent_amount") or 5000) + 2500
        spend_bias = calm.active_event_bias(self.world._calendar(), day)["spend"]
        can_shop = (
            ag_now.get("savings_goal") is None
            and self.client is not None
            and ws.should_try_shop(agent_id, day, axes["spending_drive"], spend_bias)
            and int(ag_now.get("money") or 0) >= rent_reserve
            and int(ag_now.get("debt") or 0) <= 0
            and int(ag_now.get("rent_overdue_days") or 0) <= 0
        )
        if can_shop:
            self.world.generate_ai_order(
                agent_id, day, cast_row, digest, self.client, self.budget, defer=True,
            )
            dues = self.world.lived_due_minutes(ag_now, day, wire, traits, self.catalog)
            shop_due = int(dues.get("shop", minute))
            pending = ag_now.get("_pending_shop")
            lived = ag_now.get("_lived") if isinstance(ag_now.get("_lived"), dict) else {}
            done = set(lived.get("done") or [])
            if shop_due < int(minute) and "shop" not in done:
                if isinstance(pending, dict):
                    pending["due_min"] = int(minute)
                self.world.apply_due_lived_actions(
                    agent_id, day, int(minute), agenda=wire,
                    traits=cast_row.get("traits"), catalog=self.catalog,
                )
        self._save_scheduler_state()

    def _record_agenda_progress(self, day: str, minute: int) -> bool:
        """Günün geçmiş bloklarını BlockExecutor ile yazar (mutasyon + journal).

        Bugün pending/failed ise son onaylı plan oynar (K10) — öğün/kesici durmasın.
        """
        import block_executor as bex
        return bex.execute_due_blocks(
            day=day,
            minute=minute,
            agendas=self._effective_agendas(),
            by_id=self.by_id,
            world=self.world,
            social=self.social,
            catalog=self.catalog,
            out_root=self.out_root,
            arrived_min=self._plan_arrived_min,
        )

    def tick_now(self, now: datetime | None = None) -> dict:
        """Tek bir dakika adımı (canlı 1× veya test). Gün değişmişse yeni günü başlatır.
        HTTP API kilitlenmesin diye hızlı state adımları `self.lock`, uzun LLM adımları
        `self._tick_lock` altında (self.lock serbestken) yürütülür."""
        dt = now or datetime.now()
        day = dt.date().isoformat()
        minute = dt.hour * 60 + dt.minute
        with self._tick_lock:
            need_start_day = False
            prev_day_flush: str | None = None
            prev_min_flush = 0
            prev_agendas_flush: dict = {}
            with self.lock:
                if self.current_day != day or self.engine is None:
                    need_start_day = True
                    if self.current_day and self.current_day != day:
                        prev_day_flush = self.current_day
                        prev_min_flush = int(self.current_minute or 0)
                        prev_agendas_flush = dict(self.agendas)
            # Gün flip: önceki günün kalan dakikalarını kaybetmeden entegre et (K10 disk fallback)
            if prev_day_flush and prev_min_flush < 1440:
                with self.lock:
                    flush_agendas: dict[str, dict] = {}
                    for c in self.living_cast():
                        aid = c["agent_id"]
                        if aid not in self.by_id or not self.world.get_agent(aid).get("alive"):
                            continue
                        prev_agenda = (
                            prev_agendas_flush.get(aid)
                            or self._load_agenda_file(aid, prev_day_flush)
                        )
                        if prev_agenda is None:
                            continue
                        flush_agendas[aid] = prev_agenda
                    self._integrate_living_needs(
                        prev_day_flush, prev_min_flush, 1440, flush_agendas,
                    )
                    self.world.record_needs_snapshot(prev_day_flush, min(1439, max(prev_min_flush, 1439)))
                    self.world.save()
                    self._save_scheduler_state()
            if need_start_day:
                self.start_day(day, minute=minute)

            do_retry = False
            do_feed = False
            with self.lock:
                prev_min = self.current_minute
                self.current_minute = minute
                self._sync_rooms_from_agendas(minute, dt)
                # K10: Director pending iken DM motoru boş kalmasın
                if self.engine is not None:
                    living = list(self.living_cast())
                    self.engine.hydrate_agendas(
                        self._dm_agendas(living), living, after_min=self._plan_arrived_min,
                    )
                # Canlı ihtiyaç SSOT: [prev_min, minute) piecewise (gün içi)
                # K10: bugün plan yoksa son onaylı ajanda — açlık/öğün/kesici donmasın.
                # İmleç: sticky/restart aynı dilimi ikinci kez basmasın.
                eff = self._effective_agendas()
                if minute > prev_min:
                    # Sıra SSOT: kapı/stok → blok mutasyonu (öğün fed) → integrate.
                    # Eski sıra integrate→save→progress idi; restart meal_session_fed'i
                    # diskte False bırakıp öğünde aç bırakıyordu.
                    self._apply_lived_now(day, minute)
                    self._record_agenda_progress(day, minute)
                    self._integrate_living_needs(day, prev_min, minute, eff)
                    self._tick_body_interrupt_relief(day, minute)
                    self._flush_all_journals(day)
                    self.world.record_needs_snapshot(day, minute)
                    self.world.save()
                    self.social.save()
                    self._save_scheduler_state()
                elif need_start_day and minute > 0:
                    # Yeni gün: start_day current_minute=0; sabaha catch-up
                    self._apply_lived_now(day, minute)
                    self._record_agenda_progress(day, minute)
                    self._integrate_living_needs(day, 0, minute, eff)
                    self._tick_body_interrupt_relief(day, minute)
                    self._flush_all_journals(day)
                    self.world.record_needs_snapshot(day, minute)
                    self.world.save()
                    self.social.save()
                    self._save_scheduler_state()
                elif minute == prev_min:
                    self._apply_lived_now(day, minute)
                    self._record_agenda_progress(day, minute)
                    self._tick_body_interrupt_relief(day, minute)
                    self._flush_all_journals(day)
                    self.world.save()
                    self.social.save()
                engine = self.engine
                if self.client is not None and self.budget.remaining() > 0 and minute - self._last_retry_minute >= 10:
                    self._last_retry_minute = minute
                    do_retry = True
                if (
                    self.client is not None
                    and feed_soc.feed_budget_ok(self.budget)
                    and minute >= 720
                    and (self._feed_comment_minute < 0 or minute - self._feed_comment_minute >= 180)
                ):
                    self._feed_comment_minute = minute
                    do_feed = True

            # Uzun ağ/LLM adımları: HTTP GET/POST uçları `self.lock` bekleyip timeout yemesin
            ran = engine.step_to(minute) if engine is not None else []
            retried = 0
            retried_world = 0
            if do_retry:
                day_dir = self._day_dir(day)
                # Öğlen / gün sonu: due zorla — yalnız içerik pending; infra_deferred cycles yakmaz
                if minute in (720, 1439) or minute >= 1400:
                    due = pq.iso(pq.utcnow() - timedelta(seconds=5))
                    for meta_p in day_dir.glob("*/agenda.meta.json"):
                        if (meta_p.parent / "agenda.json").exists():
                            continue
                        try:
                            item = json.loads(meta_p.read_text(encoding="utf-8"))
                        except Exception:
                            continue
                        if item.get("status") == "pending" and not item.get("infra_deferred"):
                            item["next_try_at"] = due
                            meta_p.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    for pend_p in day_dir.glob("*/session_*.pending.json"):
                        try:
                            item = json.loads(pend_p.read_text(encoding="utf-8"))
                        except Exception:
                            continue
                        if item.get("status") == "pending" and not item.get("infra_deferred"):
                            item["next_try_at"] = due
                            pend_p.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                with self.lock:
                    living_snap = list(self.living_cast())
                rep = rp.retry_day(
                    day, day_dir, living_snap, self.catalog, self.client,
                    pq.utcnow(), pq.DEFAULT_MAX_CYCLES,
                    world=self.world, social=self.social,
                )
                retried = sum(1 for r in rep.get("director", []) + rep.get("surf", []) if r.get("result") == "resolved")
                if retried:
                    arrived_rows: list[tuple[str, dict]] = []
                    with self.lock:
                        self.agendas = self._load_existing_agendas(day)
                        for row in rep.get("director", []):
                            if row.get("result") != "resolved":
                                continue
                            aid = row.get("agent_id")
                            wire = self.agendas.get(aid) if aid else None
                            if aid and wire is not None:
                                self._activate_arrived_plan_state(aid, day, wire, minute)
                                arrived_rows.append((aid, wire))
                    for aid, wire in arrived_rows:
                        self._activate_arrived_plan_llm(aid, day, wire, minute)
                    with self.lock:
                        # SessionEngine: yalnız bugünün planı; eksik taban oturumları ekle
                        if self.engine is not None:
                            living = list(self.living_cast())
                            self.engine.hydrate_agendas(
                                self._dm_agendas(living), living, after_min=self._plan_arrived_min,
                            )
                        self.world.save()
                        self.social.save()
                world_retry = self.retry_world_pendings(day)
                retried_world = sum(world_retry.values())

            # Feed yorumları: günde birkaç tur (öğlen+akşam bandı), rezerv korunur
            feed_comments = 0
            if do_feed:
                try:
                    with self.lock:
                        living = [
                            c for c in self.living_cast()
                            if self.today_agenda(c["agent_id"]) is not None
                        ]
                        alive_map = {
                            c["agent_id"]: bool(self.world.get_agent(c["agent_id"])["alive"])
                            for c in living
                        }
                    world_orders = {
                        c["agent_id"]: list(self.world.get_agent(c["agent_id"]).get("orders") or [])
                        for c in living
                    }
                    world_pets = {
                        c["agent_id"]: self.world.get_agent(c["agent_id"]).get("pet")
                        for c in living
                    }
                    got = feed_soc.try_comment_batch(
                        feed=self.feed,
                        cast=living,
                        social=self.social,
                        world_alive=alive_map,
                        day=day,
                        minute=minute,
                        client=self.client,
                        budget=self.budget,
                        world_orders=world_orders,
                        world_pets=world_pets,
                    )
                    feed_comments = len(got)
                except Exception as exc:
                    self._append_log(f"FEED_COMMENT_ERR {type(exc).__name__}: {exc}")
            return {
                "day": day,
                "minute": minute,
                "sessions_ran": len(ran),
                "retried_resolved": retried,
                "retried_world": retried_world,
                "feed_comments": feed_comments,
            }

    def record_heartbeat(self, agent_id: str, payload: dict, now: datetime | None = None) -> dict:
        dt = now or datetime.now()
        with self.lock:
            ag = self.world.get_agent(agent_id)
            room = payload.get("room")
            if room in ws.VALID_ROOMS and ag["alive"]:
                ag["current_room"] = room
            # M5: cihaz Take ack → kapida siparişler teslim
            ack = payload.get("event_ack") if isinstance(payload.get("event_ack"), dict) else {}
            if ack and ag["alive"]:
                day = self.current_day or dt.date().isoformat()
                self.world.ack_door_take(
                    agent_id, day,
                    food=bool(ack.get("FoodArrive")),
                    parcel=bool(ack.get("ParcelArrive")),
                    minute=int(self.current_minute or (dt.hour * 60 + dt.minute)),
                )
                self._flush_journal(agent_id, day)
            # K12: needs hub SSOT — cihaz needs yazamaz (gönderirse yok say)
            self.world.save()
            self.social.save()
            hb = {
                "last_seen_iso": dt.isoformat(timespec="seconds"),
                "room": ag["current_room"],
                "pose": str(payload.get("pose", "")),
                "vitality_hash": str(payload.get("vitality_hash", "")),
            }
            self.device_heartbeats[agent_id] = hb
            return hb

    def _tick_body_interrupt_relief(self, day: str, minute: int) -> None:
        """K12: beden relief hub tick'te — OLED sync'e bağlı kalmasın (mesane 0'da kilitlenmesin).

        Gece tuvalet / hard → OLED için pending kuyruğa basılır.
        Bugün ajanda yoksa son onaylı planla uyku/öğün penceresi okunur (K10).
        """
        for aid, agenda in self._effective_agendas().items():
            if aid not in self.by_id:
                continue
            ag = self.world.get_agent(aid)
            if not ag.get("alive"):
                continue
            applied = self.world.apply_body_interrupt_relief(
                aid, day, minute, agenda=agenda
            )
            if not applied:
                continue
            q = self.pending_body_events.setdefault(aid, [])
            if "bladder_night_toilet" in applied or "bladder_hard_relief" in applied:
                q.append({"kind": "bladder_hard", "day": day, "minute": minute})
            if "hunger_hard_relief" in applied:
                q.append({"kind": "hunger_hard", "day": day, "minute": minute})
            if len(q) > 8:
                self.pending_body_events[aid] = q[-8:]

    def device_sync_payload(self, agent_id: str, now: datetime | None = None) -> dict:
        """§11.1 + M5: plan/timeline + body_events (metin yok)."""
        dt = now or datetime.now()
        with self.lock:
            ag = self.world.get_agent(agent_id)
            minute = dt.hour * 60 + dt.minute
            day = self.current_day or dt.date().isoformat()
            agenda = self.today_agenda(agent_id) if ag["alive"] else None
            timeline = self.engine.timeline_for(agent_id) if (self.engine and ag["alive"]) else []
            win = slm.sleep_window(agenda) if agenda else None
            sleep = None
            hint_pose = None
            hint_room = None
            if win is not None:
                sleep = {"bedtime_min": int(win["bedtime"]), "wake_min": int(win["wake"])}
                if slm.in_night_window(minute, win):
                    hint_pose = "uyu"
                    hint_room = "Yatak"
            successor = None
            tail = self.chain_tail(agent_id)
            if not ag["alive"] and tail is not None and tail["agent_id"] != agent_id:
                successor = {"agent_id": tail["agent_id"], "device_secret": tail.get("device_secret")}
            import agenda_model as agm
            if agenda is not None:
                pres = agm.resolve_presence(agenda, minute)
                presence = pres["presence"]
                away_place = pres["away_place"]
            else:
                presence = ag.get("presence") or "home"
                away_place = ag.get("away_place") if presence == "away" else None
            if presence == "away":
                hint_pose = "away"
                hint_room = "Hol"
                # Sync presence SSOT; world bayatsa hard interrupt sızmasın
                ag["presence"] = "away"
                ag["away_place"] = away_place
            else:
                # Eve dönüş: away kilitlenmesin (kapı alma + hard event)
                ag["presence"] = "home"
                ag["away_place"] = None
            body_events = (
                self.world.body_events_for(agent_id, day, minute, agenda=agenda)
                if ag["alive"] else []
            )
            if ag.get("alive"):
                self._flush_journal(agent_id, day)
            # Tick'te biriken hard sinyalleri (cihaz o dakikada yoksa kaçmasın)
            pending = self.pending_body_events.pop(agent_id, [])
            if pending:
                seen = {(e.get("kind"), e.get("day"), e.get("minute")) for e in body_events}
                for e in pending:
                    key = (e.get("kind"), e.get("day"), e.get("minute"))
                    if key not in seen:
                        body_events.append(e)
                        seen.add(key)
            if ag.get("alive"):
                self.world.save()
                self.social.save()
            # agenda: None → JSON null → cihaz clear; boş blocks da clear
            agenda_wire = device_agenda_window(agenda, minute) if agenda else None
            return {
                "server_time_iso": dt.isoformat(timespec="seconds"),
                "game_day": day,
                "game_minute": minute,
                "agent_id": agent_id,
                "alive": ag["alive"],
                "death_room": ag["death_room"],
                "agenda": agenda_wire,
                "timeline": timeline,
                "presence": presence,
                "away_place": away_place,
                "sleep": sleep,
                "hint_pose": hint_pose,
                "hint_room": hint_room,
                "successor": successor,
                "body_events": body_events,
            }

    # ---- Sahiplenme: claim → isim → hayat; izleyici; cihaz bağlama ----

    def _row_by_token(self, field: str, token: str | None) -> dict | None:
        if not token:
            return None
        tok = str(token)
        for c in self.cast:
            have = c.get(field)
            if have and hmac.compare_digest(str(have), tok):
                return c
        return None

    def row_for_viewer(self, token: str | None) -> dict | None:
        row = self._row_by_token("viewer_token", token)
        return row if own.is_living(row) else None

    def chain_tail(self, agent_id: str) -> dict | None:
        """Rebirth zincirinin son halkası (sahipliği taşıyan satır)."""
        row = self.by_id.get(agent_id)
        seen: set[str] = set()
        while row is not None and row.get("reborn_as") and row["agent_id"] not in seen:
            seen.add(row["agent_id"])
            nxt = self.by_id.get(row["reborn_as"])
            if nxt is None:
                break
            row = nxt
        return row

    def device_secret_for(self, agent_id: str) -> str | None:
        tail = self.chain_tail(agent_id)
        return (tail or {}).get("device_secret") or None

    def check_device_secret(self, agent_id: str, secret: str | None) -> bool:
        expected = self.device_secret_for(agent_id)
        return bool(expected and secret and hmac.compare_digest(str(expected), str(secret)))

    def claim_status(self, claim_token: str) -> dict:
        with self.lock:
            row = self._row_by_token("claim_token", claim_token)
            if row is None:
                return {"status": "unknown"}
            if own.is_living(row):
                return {"status": "active", "agent_id": row["agent_id"], "name": row.get("name", "")}
            return {"status": "pending_name", "agent_id": row["agent_id"]}

    def _row_by_portal_pin(self, pin: str) -> dict | None:
        want = own.normalize_portal_pin(pin)
        if len(want) < 4:
            return None
        for c in self.cast:
            have = own.normalize_portal_pin(str(c.get("portal_pin") or ""))
            if have and hmac.compare_digest(have, want):
                return c
        return None

    def portal_login(self, user: str, pin: str) -> tuple[str | None, dict]:
        """Önceden tanımlı hesap: (hata, gövde). Mail yok."""
        with self.lock:
            u = own.normalize_portal_user(user)
            p = own.normalize_portal_pin(pin)
            if not u or len(p) < 4:
                return "invalid", {"message": "Kullanıcı adı ve PIN gerekli."}
            row = None
            for c in self.cast:
                if own.normalize_portal_user(str(c.get("portal_user") or "")) == u:
                    row = c
                    break
            if row is None:
                return "unknown", {"message": "Kullanıcı veya PIN hatalı."}
            have = own.normalize_portal_pin(str(row.get("portal_pin") or ""))
            if not have or not hmac.compare_digest(have, p):
                return "unknown", {"message": "Kullanıcı veya PIN hatalı."}
            aid = row["agent_id"]
            if own.is_living(row):
                vt = row.get("viewer_token") or own.new_token()
                if not row.get("viewer_token"):
                    row["viewer_token"] = vt
                    self._save_cast()
                return None, {
                    "status": "active",
                    "agent_id": aid,
                    "name": row.get("name") or "",
                    "viewer_token": vt,
                    "view_path": f"/web/app.html?view={vt}",
                }
            ct = row.get("claim_token") or ""
            return None, {
                "status": "pending_name",
                "agent_id": aid,
                "claim_token": ct,
                "claim_path": f"/web/app.html?claim={ct}",
                "note": "İsim verince hayat başlar.",
            }

    def resolve_bind_token(self, raw: str) -> str:
        """claim/viewer veya SoftAP'a yazılan portal PIN → bind token."""
        tok = (raw or "").strip()
        if not tok:
            return ""
        if own.looks_like_pair_pin(tok):
            with self.lock:
                row = self._row_by_portal_pin(tok)
                if row is None:
                    return ""
                if own.is_living(row):
                    return str(row.get("viewer_token") or "")
                return str(row.get("claim_token") or "")
        return tok

    def claim(self, claim_token: str, raw_name: str) -> tuple[str | None, dict]:
        """İsim kapısı: (hata_kodu, gövde). Başarıda hata_kodu None."""
        with self.lock:
            row = self._row_by_token("claim_token", claim_token)
            if row is None:
                return "unknown", {"status": "unknown"}
            if own.is_living(row):
                return "already_claimed", {"status": "active", "agent_id": row["agent_id"], "name": row.get("name", "")}
            name, err = own.validate_name(raw_name)
            if err:
                return "invalid_name", {"message": err}
            taken = {
                (c.get("name") or "").casefold()
                for c in self.cast
                if c is not row and c.get("life_started") and (c.get("name") or "").strip()
            }
            if name.casefold() in taken:
                return "name_taken", {"message": "Bu isim başka bir Desp'te kullanılıyor."}
            aid = row["agent_id"]
            char = ws.born_character(aid, f"claim|{aid}|{row['claim_token']}", name)
            row.update(
                name=name,
                archetype=char["archetype"],
                blurb=char["blurb"],
                traits=char["traits"],
                digest="",
                life_started=True,
                viewer_token=own.new_token(),
                # Eski claim linki bir daha kullanılmasın (yeniden isim/bind sızıntısı)
                claim_token=own.new_token(),
                claimed_at=datetime.now().isoformat(timespec="seconds"),
            )
            ag = self.world.get_agent(aid, name, char["archetype"])
            ag["name"] = name
            ag["archetype"] = char["archetype"]
            self._save_cast()
            self.world.save()
            # Aynı gün motor yeniden kurulur (world guard'ları çift etki engeller) → yeni hayat bugüne katılır.
            self.engine = None
            self._append_log(f"claim {aid}")
            return None, {
                "agent_id": aid,
                "name": name,
                "viewer_token": row["viewer_token"],
                "view_path": f"/web/app.html?view={row['viewer_token']}",
                "note": "İzleme bağlantını sakla; Desp'ine yalnız bu bağlantıyla bakılır.",
            }

    def bind_device(
        self,
        token: str,
        device_id: str,
        *,
        current_device_secret: str | None = None,
        pair_pin: str | None = None,
    ) -> tuple[str | None, dict]:
        """Cihaz bağla. Mevcut bind üzerine yazmak için eski device_secret gerekir (viewer tek başına yetmez).

        SoftAP eşleştirme: pair_pin veya 4–8 haneli token → portal_pin ile slot bulunur.
        """
        with self.lock:
            raw = (pair_pin or token or "").strip()
            if own.looks_like_pair_pin(raw) or pair_pin:
                pin = own.normalize_portal_pin(pair_pin or raw)
                row = self._row_by_portal_pin(pin)
                via_viewer = False
                via_claim = False
                if row is None:
                    return "unknown", {}
                if own.is_living(row):
                    via_viewer = True
                else:
                    via_claim = True
            else:
                via_viewer_row = self._row_by_token("viewer_token", token)
                via_claim_row = None if via_viewer_row is not None else self._row_by_token("claim_token", token)
                row = via_viewer_row or via_claim_row
                via_viewer = via_viewer_row is not None
                via_claim = via_claim_row is not None
                if row is None:
                    return "unknown", {}
                # Hayat başladıktan sonra claim token ile bind yok (sızıntı kapatma)
                if via_claim and own.is_living(row):
                    return "use_viewer", {}
            did = str(device_id or "").strip()
            if not did or len(did) > 64:
                return "invalid_device", {}
            existing_id = (row.get("device_id") or "").strip()
            existing_secret = (row.get("device_secret") or "").strip()
            if existing_id and existing_secret:
                # Yeniden bind: eski sır zorunlu (izleme linki sahiplik çalmaz)
                given = (current_device_secret or "").strip()
                if not given or not hmac.compare_digest(given, existing_secret):
                    return "device_secret_required", {}
            row["device_id"] = did
            row["device_secret"] = own.new_token(24)
            self._save_cast()
            self._append_log(f"device_bind {row['agent_id']}")
            return None, {
                "agent_id": row["agent_id"],
                "device_secret": row["device_secret"],
                "life_started": bool(row.get("life_started")),
            }

    def _hand_over(self, old: dict, new: dict) -> dict:
        """Rebirth: kullanıcının verdiği isim ve tüm anahtarlar halefe geçer, eski satırda null."""
        out = dict(new)
        out["name"] = old.get("name") or new.get("name", "")
        out["life_started"] = True
        out["predecessor"] = old["agent_id"]
        if old.get("claimed_at"):
            out["claimed_at"] = old["claimed_at"]
        for k in ("claim_token", "viewer_token", "device_id", "device_secret"):
            out[k] = old.get(k)
            old[k] = None
        old["reborn_as"] = new["agent_id"]
        out = own.ensure_member_fields(out, life_started_default=True)
        self.world.get_agent(out["agent_id"])["name"] = out["name"]
        return out

    def _append_log(self, line: str) -> None:
        msg_line = f"{datetime.now().isoformat(timespec='seconds')} {line}"
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(msg_line + "\n")
        except Exception:
            pass
        LOG.error("%s", line) if line.startswith("TICK_ERR") else LOG.info("%s", line)
        print(msg_line, flush=True)

    def start_background(self, poll_seconds: float = 30.0) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()

        def _loop():
            while not self._stop.is_set():
                try:
                    result = self.tick_now()
                    self.last_tick_iso = datetime.now().isoformat(timespec="seconds")
                    self.last_tick_error = None
                    self.last_tick_result = result
                except Exception as exc:
                    self.last_tick_iso = datetime.now().isoformat(timespec="seconds")
                    self.last_tick_error = f"{type(exc).__name__}: {exc}"
                    self._append_log(f"TICK_ERR {self.last_tick_error}\n{traceback.format_exc()}")
                self._stop.wait(poll_seconds)

        self._thread = threading.Thread(target=_loop, daemon=True, name="desp-live-scheduler")
        self._thread.start()
        self._append_log(f"background_started poll={poll_seconds}s data_root={self.data_root}")

    def stop_background(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        try:
            with self.lock:
                self.world.save()
                self.social.save()
                self.feed.save()
                self._save_cast()
                self._save_scheduler_state()
        except Exception as exc:
            self._append_log(f"shutdown_save_err {type(exc).__name__}: {exc}")
        self._append_log("background_stopped")

    def health_snapshot(self) -> dict:
        living = self.living_cast()
        alive = sum(1 for c in living if self.world.get_agent(c["agent_id"])["alive"])
        llm = None
        if self.client is not None and hasattr(self.client, "resilience_snapshot"):
            try:
                llm = self.client.resilience_snapshot()
            except Exception:
                llm = {"error": "unavailable"}
        return {
            "ok": True,
            "game_day": self.current_day or datetime.now().date().isoformat(),
            "game_minute": self.current_minute,
            "agents": len(self.cast),
            "life_started_count": len(living),
            "alive_count": alive,
            "budget": self.budget.snapshot(),
            "llm": llm,
            "data_root": str(self.data_root),
            "offline": self.offline,
            "uptime_started_at": self.started_at_iso,
            "last_tick_iso": self.last_tick_iso,
            "last_tick_error": self.last_tick_error,
            "background_alive": bool(self._thread and self._thread.is_alive()),
        }
