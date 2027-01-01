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
import re
import shutil
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
import out_places as outp  # noqa: E402
import pending as pq  # noqa: E402
import personality as pers  # noqa: E402
import life_balance
import financial_memory
import work_ledger
import career_transition
import career_v2 as cv
import work_schedule
import life_choices as lch  # noqa: E402
import life_mind as lm  # noqa: E402
import retry_pending as rp  # noqa: E402
import run_director as rd  # noqa: E402
import session_writer as sw  # noqa: E402
import sleep_model as slm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402
import birth_model as birthm  # noqa: E402

HUB_DIR = Path(__file__).resolve().parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))
import ownership as own  # noqa: E402

LOG = logging.getLogger("desp.hub")

# Cihaza giden plan penceresi. Cihaz planı kendi dizisinde tutar ve sınırı aşan blokları sessizce atar
# (src/agenda.cpp applyHubAgendaObject). Sunucu tam günlük planı saklar; cihaza yalnız şu andan itibaren
# gelecek (veya süren) ilk N blok gider.
DEVICE_AGENDA_WINDOW = 16
ISTANBUL = ZoneInfo("Europe/Istanbul")


def istanbul_now() -> datetime:
    """K11 oyun saati: Europe/Istanbul duvar dakikası, tzinfo'suz."""
    return datetime.now(ISTANBUL).replace(tzinfo=None)


def formula_axes(row: dict | None) -> dict:
    """Canlı formüller: yeni doğumda axes SSOT; yoksa facet torbası."""
    c = row if isinstance(row, dict) else {}
    axes = c.get("axes")
    if isinstance(axes, dict) and all(k in axes for k in pers.LIFE_AXIS_KEYS):
        return pers.life_axes(axes)
    return pers.life_axes(c.get("traits"))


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
    if agenda.get("life"):
        agenda = {k: v for k, v in agenda.items() if k in ("day", "agent_id", "seed", "blocks", "intention")}
    if not all_blocks:
        return {**agenda, "blocks": []}
    upcoming = [
        b for b in all_blocks
        if int(b.get("start_min") or 0) + int(b.get("dur_min") or 0) > minute
    ]
    if not upcoming:
        upcoming = [all_blocks[-1]]
    return {**agenda, "blocks": [work_schedule.device_block(b) for b in upcoming[:limit]]}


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
        self_directed: bool = False,
        career_v2: bool = False,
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
        self.invites = []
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
        if client is not None:
            self.client = client
        elif offline:
            self.client = None
        else:
            self.client = rd.client_from_env(budget=self.budget)
        self.log_path = Path(log_path) if log_path else (self.data_root / "hub.log")

        self.lock = threading.RLock()
        self._tick_lock = threading.RLock()
        self.current_day: str | None = None
        self.current_minute: int = 0
        self._game_now = None  # test kancası: canlı saat yerine sabit datetime
        # İhtiyaç entegrasyon imleci (monoton): sticky current_minute / restart
        # aynı aralığı ikinci kez uygulamamak için. current_minute UI/DM saati;
        # needs_integ_* yalnız integrate_needs ilerlemesini tutar.
        self.needs_integ_day: str | None = None
        self.needs_integ_min: int = 0
        self.summary_done_day: str | None = None  # günlük özetleyici bu güne kadar bitti (restart'ta çift LLM yok)
        self.summary_pending_day: str | None = None  # gerçekten yaşanıp özetlemesi yarım kalan gün
        # Yüklemeden ve genesis wipe kaydından önce durmalı; aksi halde restart haritayı siler.
        self._plan_arrived_min: dict[str, int] = {}
        self._life_ask_min: dict[str, int] = {}
        self._life_fail_min: dict[str, int] = {}
        request_path = Path(__file__).with_name("refresh_plans.json")
        self._refresh = json.loads(request_path.read_text()) if request_path.is_file() else {}
        self._load_scheduler_state()
        if genesis_boot:
            self._wipe_previous_world()
        self._last_retry_minute: int = -100
        self._world_retry_state: dict[str, dict] = {}  # {slot_key: {day, attempts, next_try_at}}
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
        self.self_directed = bool(self_directed)
        self.career_v2 = career_v2
        if self.self_directed:
            lch.enable(self.world)
        for c in self.living_cast():
            ag = self.world.get_agent(c["agent_id"], c.get("name", ""), c.get("archetype", ""))
            if c.get("axes") and not ag.get("axes"):
                ag["axes"] = dict(c["axes"])
            self._enable_choices(c)
            if self.career_v2:
                aid = c["agent_id"]
                ag = self.world.get_agent(aid)
                day = self.current_day or ag.get("last_sim_day")
                career_transition.enroll(ag, day, self._load_agenda_file(aid, day) if day else None)
                ag.pop("kept_interests", None)
                if ag.get("interest_history"):
                    c["passions"] = list(ag["passions"])
        if self.current_day:
            self._flush_all_journals(self.current_day)
        if birthm.trim_copied_street_photo(self.cast, self.world):
            # Keep the pre-migration files together outside the web root.
            import tempfile
            backup = Path(tempfile.mkdtemp(prefix=".before-interest-trim-", dir=self.data_root))
            for source in (self.cast_store_path, self.world.path):
                if source.is_file():
                    shutil.copyfile(source, backup / source.name)
            self._save_cast()
        self.world.save()
        self.social.save()

    def living_cast(self) -> list[dict]:
        return [c for c in self.cast if own.is_living(c)]

    def _enable_choices(self, c: dict, day: str | None = None) -> None:
        """Kararları karakter verir; gizli zar değerleri kalkar, anılar kararlara taşınır."""
        if not self.self_directed:
            return
        aid = c["agent_id"]
        lch.enable(self.world, aid)
        if c.get("values"):
            c["values"] = {}
            self._save_cast()
        day = day or self.current_day
        if day:
            lch._st(self.world.get_agent(aid))["recall"] = memm.recall(self.social.memory_of(aid), day)

    def _fill_choices(self, c: dict, day: str, brief: dict) -> None:
        aid = c["agent_id"]
        try:
            self._enable_choices(c, day)
            self._mark_interest_life(aid, day)
            extra = lch.brief(self.world, aid, day)
            recall = lch._st(self.world.get_agent(aid)).get("recall")
            if recall:
                extra["hafıza"] = recall
            brief["extra"] = extra
            brief["choices"] = lch.offer(self.world, aid, day)
        except Exception as exc:
            brief.pop("extra", None)
            brief.pop("choices", None)
            self._append_log(f"choices_brief_err {aid} {type(exc).__name__}: {exc}")

    def _mark_interest_life(self, aid: str, day: str) -> None:
        """Yakın sohbet varsa hobi değişimi o gün sorulabilir; yoksa sorulmaz."""
        try:
            recent = {day, (datetime.fromisoformat(day) - timedelta(days=1)).date().isoformat()}
            for row in msg.load_all_messages(self.threads_root):
                if str(row.get("day") or "") not in recent:
                    continue
                if aid in (row.get("author"), row.get("to"), row.get("from")):
                    lch.note_interest_life(self.world.get_agent(aid), day)
                    return
        except Exception as exc:
            self._append_log(f"interest_life_err {aid} {type(exc).__name__}: {exc}")

    def _apply_choices(self, c: dict, day: str, minute: int) -> list[str]:
        aid = c["agent_id"]
        ag = self.world.get_agent(aid)
        if not self.self_directed or not (ag.get("choices") or {}).get("queue"):
            return []
        due = lch.take_due(ag, day, minute)
        if not due:
            return []
        try:
            done = lch.apply(self.world, self.social, {**c, "axes": formula_axes(c)}, day, due[0], due[1])
        except Exception as exc:
            self._append_log(f"choices_apply_err {aid} {type(exc).__name__}: {exc}")
            done = []
        if set(done).intersection(lch.INTERESTS):
            c["passions"] = list(ag["passions"])
            self._save_cast()
        self._flush_journal(aid, day)
        self._append_log(f"choices {aid} wanted={','.join(r['do'] for r in due[1])} done={','.join(done)}")
        return done

    def _journal_goal(self, aid: str, day: str, minute: int, gres: dict) -> None:
        if gres.get("status") == "active":
            gt = (gres.get("life_goal") or {}).get("title", "")
            self.social.add_wall_post(aid, day, "life_goal_new", gt)
            self.social.add_episode(aid, day, minute, "life_goal", gt, ref="life_goal_new")
        elif gres.get("status") == "resting":
            self.social.add_episode(aid, day, minute, "world", str(gres.get("why") or ""), ref="life_goal_rest")

    def _follow_up_choices(self, day: str, minute: int) -> None:
        """Gün içinde istenen yeni amaç ve bırakılan kitabın yerine yenisi. Kilit dışında çalışır."""
        if not self.self_directed or self.client is None or self.budget.remaining() <= 0:
            return
        for c in list(self.living_cast()):
            aid = c["agent_id"]
            ag = self.world.get_agent(aid)
            if not ag.get("alive"):
                continue
            try:
                if lch.goal_wanted(ag, day):
                    lch._st(ag)["goal_wish"]["tried"] = True
                    with self.lock:
                        peers = self._goal_peers(aid, day, self.living_cast())
                    gres = self.world.ensure_life_goal(aid, day, c, self.client, self.budget, peers=peers)
                    with self.lock:
                        ag["_goal_events"] = [e for e in ag.get("_goal_events") or [] if e.get("kind") != "set"]
                        self._journal_goal(aid, day, max(1, int(minute)), gres)
                        self.world.save()
                        self.social.save()
                if lch._st(ag).pop("media_due", None):
                    agenda = self.today_agenda(aid)
                    if agenda is not None:
                        medm.ensure_media_for_agenda(ag, day, agenda, c, self.social.get_digest(aid, c.get("digest", "")),
                                                     self.client, self.budget)
            except Exception as exc:
                self._append_log(f"choices_follow_err {aid} {type(exc).__name__}: {exc}")

    def _goal_peers(self, aid: str, day: str, cast: list[dict]) -> list[dict]:
        if not self.world.needs_life_goal(aid):
            return cast
        try:
            import chat_mind as cm
            worlds = {o["agent_id"]: self.world.get_agent(o["agent_id"]) for o in cast}
            alive = [o for o in cast if worlds[o["agent_id"]].get("alive")]
            return cm.goal_peers(aid, alive, msg.load_all_messages(self.threads_root), self.social, day, worlds)
        except Exception as exc:
            self._append_log(f"goal_peers_err {aid} {type(exc).__name__}: {exc}")
            return cast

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
        self.social.data["dm_outbox"] = []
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
        self.summary_pending_day = None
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
                if isinstance(data, dict):
                    self.invites = data.get("invites", [])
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
        _atomic_write_json(self.cast_store_path, {"version": 1, "agents": self.cast, "invites": self.invites})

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
            sp = d.get("summary_pending_day")
            self.summary_pending_day = sp if isinstance(sp, str) and sp else None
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
            asked = d.get("life_ask_min")
            if isinstance(asked, dict):
                self._life_ask_min = {str(k): int(v) for k, v in asked.items() if str(k)}
        except Exception:
            pass

    def _save_scheduler_state(self) -> None:
        try:
            _atomic_write_json(self.scheduler_state_path, {
                "version": 1,
                "current_day": self.current_day,
                "current_minute": self.current_minute,
                "summary_done_day": self.summary_done_day,
                "summary_pending_day": self.summary_pending_day,
                "needs_integ_day": self.needs_integ_day,
                "needs_integ_min": int(self.needs_integ_min or 0),
                "plan_arrived_min": dict(self._plan_arrived_min),
                "life_ask_min": dict(self._life_ask_min),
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
        self._bind_continuity_nights()
        seen: set[str] = set()
        for c in self.living_cast():
            aid = c["agent_id"]
            if aid not in self.by_id or not self.world.get_agent(aid).get("alive"):
                continue
            seen.add(aid)
            agenda = agendas.get(aid)
            if agenda is None:
                agenda = self.today_agenda(aid)
            if agenda is None:
                # Faz 1 B: plansız günde ihtiyaç donar.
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
        for aid, agenda in agendas.items():
            if aid in seen or aid not in self.by_id:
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

    def _maybe_replan_today(self, day: str) -> None:
        """Tek sefer: DESP_REPLAN_DAY=bugün ise eski planı kenara alır; start_day yeniden yazar."""
        want = (os.environ.get("DESP_REPLAN_DAY") or "").strip()
        if want != day:
            return
        marker = Path(self.data_root) / f".replan_done_{day}"
        if marker.exists():
            return
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        try:
            tomorrow = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
        except ValueError:
            tomorrow = ""
        for d in (day, tomorrow):
            if not d:
                continue
            ddir = self.out_root / d
            if not ddir.exists():
                continue
            for adir in ddir.iterdir():
                if not adir.is_dir():
                    continue
                for name in ("agenda.json", "agenda.meta.json"):
                    p = adir / name
                    if p.exists():
                        p.rename(adir / f"{name}.replaced-{stamp}")
        self.agendas = {}
        self._plan_arrived_min = {}
        self._life_ask_min = {}
        marker.write_text(stamp + "\n", encoding="utf-8")
        self._append_log(f"replan_today {day}")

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

    def continuity_night(self, agent_id: str) -> dict | None:
        """Son yaşanan gecenin yatış/uyanışı. Plan yokken geceyi tamamlar; saat uydurmaz."""
        day = self.current_day
        if not day:
            return None
        try:
            cursor = datetime.fromisoformat(day)
        except ValueError:
            return None
        for i in range(14):
            cursor = cursor - timedelta(days=1)
            prev = cursor.date().isoformat()
            agenda = self._load_agenda_file(agent_id, prev)
            if i == 0 and slm.is_life_agenda(agenda):
                tail = slm.trailing_sleep(agenda)
                if tail is None:
                    return None  # dün uyanık bitti
                plan = agenda.get("sleep_plan") if isinstance(agenda.get("sleep_plan"), dict) else {}
                wake = int(plan.get("until") or 0) - 1440
                if wake <= 0:
                    wake = slm.first_awake_min(agenda) or self.world.lived_wake_minute(
                        self.world.get_agent(agent_id), day, None, (self.by_id.get(agent_id) or {}).get("traits"),
                    )
                return {"bedtime": slm.run_start(agenda, tail) % 1440, "wake": int(wake)}
            win = slm.sleep_window(agenda) if agenda else None
            if win:
                return {"bedtime": int(win["bedtime"]), "wake": int(win["wake"])}
        return None

    def continuity_asleep(self, agent_id: str, minute: int) -> bool:
        """Plansız günde yalnız bitmemiş sabah uykusu. Dünkü yatış bu akşam yeniden başlamaz."""
        win = self.continuity_night(agent_id)
        if not win:
            return False
        return int(minute) < int(win["wake"])

    def _bind_continuity_nights(self) -> None:
        for c in self.living_cast():
            aid = c["agent_id"]
            ag = self.world.get_agent(aid)
            if not ag.get("alive"):
                ag.pop("_continuity_win", None)
                continue
            if self.today_agenda(aid) is not None:
                ag.pop("_continuity_win", None)
                continue
            win = self.continuity_night(aid)
            if win:
                ag["_continuity_win"] = {**win, "morning_only": True}
            else:
                ag.pop("_continuity_win", None)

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

    def _agent_asleep_now(self, aid: str, minute: int) -> bool:
        agenda = self.today_agenda(aid)
        if agenda is not None:
            return bool(self.world.agent_asleep_at(aid, minute, agenda))
        return bool(self.continuity_asleep(aid, minute))

    def _write_life_agenda(self, aid: str, day: str, wire: dict, minute: int, asked: bool = True) -> None:
        adir = self._day_dir(day) / aid
        adir.mkdir(parents=True, exist_ok=True)
        path = adir / "agenda.json"
        path.write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        path.with_suffix(".meta.json").write_text(
            json.dumps({"source": "llm", "status": "done", "day": day, "life_mind": True}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.agendas[aid] = wire
        self._plan_arrived_min[aid] = int(minute)
        if asked:
            self._life_ask_min[aid] = int(minute)
        self._drop_stale_surf(aid, day, wire, minute)

    def _drop_stale_surf(self, aid: str, day: str, agenda: dict, minute: int) -> None:
        """İptal edilen bloğun gezinme içeriğini kaldırır."""
        import agenda_model as agm
        live = {int(b.get("start_min") or 0) for b in agenda.get("blocks") or [] if agm.surf_allowed(b)}
        adir = self.out_root / day / aid
        for p in adir.glob("session_*.json"):
            try:
                start = int(p.name.split("_", 1)[1].split(".", 1)[0])
            except (IndexError, ValueError):
                continue
            if start in live:
                continue
            p.unlink(missing_ok=True)
            eps = self.social.get_agent(aid).get("episodes") or []
            eps[:] = [
                e for e in eps
                if not (e.get("day") == day and e.get("kind") == "surf"
                        and int(e.get("minute") or 0) == start and start >= int(minute))
            ]

    def _surf_due(self, agenda: dict, adir: Path, minute: int) -> list[dict]:
        """İçeriği yazılacak gezinme blokları. Yaşam planında günlük sınır yazılmış paketleri sayar."""
        import agenda_model as agm
        blocks = [b for b in agenda.get("blocks") or [] if agm.surf_allowed(b)]
        if not slm.is_life_agenda(agenda):
            return blocks[: sw.MAX_SESSIONS_PER_DAY]
        used = {p.name.split(".", 1)[0] for p in adir.glob("session_*.json")}
        left = max(0, sw.MAX_SESSIONS_PER_DAY - len(used))
        return [
            b for b in blocks
            if int(b.get("start_min") or 0) >= int(minute)
            and f"session_{int(b.get('start_min') or 0):04d}" not in used
        ][:left]

    def _adopt_legacy_night(self, aid: str, yday: str, agenda: dict | None, minute: int) -> dict | None:
        """Eski yapıdan gece yarısından sonra geçiş: dünkü gerçek yatışı bu geceye taşır."""
        ag = self.world.get_agent(aid)
        spans = slm._spans(agenda)
        wake = slm.first_awake_min(agenda)
        if spans and (spans[0][0] > slm.SLEEP_JOIN_GAP or not slm.is_sleep_block(spans[0][2])
                      or (wake is not None and wake <= minute)):
            return None
        prev = self._load_agenda_file(aid, yday)
        if not prev or slm.is_life_agenda(prev):
            return None
        tail = slm.trailing_sleep(prev)
        if tail is None or int(tail["start"]) <= 0:
            return None
        start = int(tail["start"])
        ag["life_night"] = {
            "day": yday, "carry": int(min(1440 - start, slm.TIB_CAP)),
            "flags": slm.pre_sleep_flags(prev, start), "naps": slm.naps_minutes(prev),
        }
        ag["last_bedtime_min"] = start
        return ag["life_night"]

    def _refresh_due(self, aid, day, minute, agenda, asleep):
        req = self._refresh
        if not (agenda and not asleep and req.get("day") == day
                and minute < req.get("until", 0) and aid in req.get("agents", [])
                and "refreshed_at" not in agenda):
            return False
        import agenda_model as agm
        block = agm.block_at_minute(agenda, minute)
        atoms = set((block or {}).get("atoms") or [])
        return not (atoms & {"kestir", "uyu", "tuvalet"})

    def _maybe_life_decide(self, day: str, minute: int) -> None:
        """O anki hale bakıp yakın saatleri yazdır. Bütün gün formu yok."""
        if self.client is None or self.budget.remaining() <= 0:
            return
        due: list[dict] = []
        with self.lock:
            for c in self.living_cast():
                aid = c["agent_id"]
                if not self.world.get_agent(aid).get("alive"):
                    continue
                agenda = self.today_agenda(aid)
                asleep = self._agent_asleep_now(aid, minute)
                last = self._life_ask_min.get(aid)
                failed = self._life_fail_min.get(aid)
                if failed is not None:
                    if int(minute) - int(failed) >= lm.FAIL_RETRY_MIN:
                        due.append(c)
                    continue
                urgent = (not asleep and (last is None or minute - last >= 5)
                          and life_balance.reconsider(self.world.get_agent(aid), agenda, minute))
                if urgent or self._refresh_due(aid, day, minute, agenda, asleep) or lm.needs_decision(agenda, minute, asleep=asleep, last_ask_min=last):
                    due.append(c)
        for c in due:
            aid = c["agent_id"]
            char = {k: c[k] for k in ("agent_id", "name", "archetype", "blurb", "traits", "axes", "portrait", "manner", "values", "values_text", "passions") if k in c}
            with self.lock:
                snap, digest, _hist = rp.director_context(
                    c, day, self.world, self.social, self.living_cast(),
                    minute=minute, live_day=day,
                )
                if snap.get("passions") and not char.get("passions"):
                    char["passions"] = list(snap.get("passions") or [])
                asleep = self._agent_asleep_now(aid, minute)
                intention = ""
                agenda = self.today_agenda(aid)
                if isinstance(agenda, dict):
                    intention = str(agenda.get("intention") or "")
                reason = "" if asleep else life_balance.reconsider(self.world.get_agent(aid), agenda, minute)
                refresh = self._refresh_due(aid, day, minute, agenda, asleep)
                if refresh:
                    intention = ""
                    import agenda_model as agm
                    current_block = agm.block_at_minute(agenda, minute)
                    repeated = [k for k, v in life_balance.history(agenda, minute)["aynı_etkinlik_dakika"].items()
                                if v >= 180]
                    if not reason and repeated:
                        reason = "farklı uğraş"
                    elif (not reason and current_block and current_block.get("intent") != "out"
                            and agm.activity_of(current_block) == "leisure"
                            and minute - current_block["start_min"] >= 5
                            and not set(current_block.get("atoms", [])) & {"dinlen", "goz_molasi", "kestir"}):
                        reason = "Bugün yaptıklarını ve ihtiyaçlarını tartıp şu an ne istediğine yeniden karar ver."
                plan_from = minute if reason else lm.plan_from_minute(agenda, minute, asleep=asleep)
                seen_agenda = agenda
                night = self.world.get_agent(aid).get("life_night")
                yday = (datetime.fromisoformat(day) - timedelta(days=1)).date().isoformat()
                if night is None and asleep and not slm.is_life_agenda(agenda):
                    night = self._adopt_legacy_night(aid, yday, agenda, minute)
                if (isinstance(night, dict) and night.get("day") == yday and int(night.get("carry") or 0) > 0
                        and not slm.sleep_carry(agenda)):
                    seen_agenda = {**(agenda or {"blocks": [], "life": True}),
                                   "sleep_carry": {"min": int(night["carry"])}}
                brief = lm.make_brief(
                    char, day, plan_from, snap, digest, asleep=asleep, intention=intention,
                    agenda=seen_agenda,
                )
                brief["now_min"] = plan_from
                if self.world.get_agent(aid).get("career_v2"):
                    current = self.world.get_agent(aid)
                    brief["employment"] = cv.plan_context(current, day, plan_from)
                    brief["balance"] = life_balance.guidance(current, agenda, plan_from, reason)
                    brief["interest_context"] = {
                        "son_değişimler": current.get("interest_history", [])[-3:],
                        "paylaşılan": [x for x in current.get("passions", [])
                                       if any(x in other.get("passions", []) for other in self.living_cast()
                                              if other["agent_id"] != aid)],
                    }
                previous = self._load_agenda_file(aid, yday)
                if previous:
                    brief["yesterday_leisure"] = lm.leisure_history(previous)
                others = [o for o in self.living_cast()
                          if o["agent_id"] != aid and self.world.get_agent(o["agent_id"]).get("alive")]
                if others:
                    try:
                        import chat_mind as cm
                        brief["contacts"] = cm.life_contacts(
                            aid, others, msg.load_all_messages(self.threads_root), self.social, day, int(minute))
                    except Exception as exc:
                        self._append_log(f"life_contacts_err {aid} {type(exc).__name__}: {exc}")
                brief["now_clock"] = slm.clock_hhmm(plan_from) or brief.get("now_clock")
                if self.self_directed:
                    self._fill_choices(c, day, brief)
                    if refresh:
                        brief["choices"] = {}
            stretch, meta = lm.decide(char, day, plan_from, brief, self.catalog, self.client)
            with self.lock:
                self._life_ask_min[aid] = int(minute)
                if stretch is None:
                    self._life_fail_min[aid] = int(minute)
                    err = "; ".join(str(x) for x in (meta.get("errors") or [])[:3])
                    self._append_log(f"life_pending {aid} {meta.get('reason')} {err}".strip())
                    continue
                self._life_fail_min.pop(aid, None)
                if reason and minute > 0 and agenda and self.world.get_agent(aid).get("career_v2"):
                    work_ledger.settle(self.world, self.world.get_agent(aid), day, minute - 1, agenda)
                    work_ledger.close_piece(self.world, self.world.get_agent(aid), day, minute - 1)
                merged = lm.merge_day(self.today_agenda(aid), stretch, plan_from)
                if refresh or "refreshed_at" in (agenda or {}):
                    merged["refreshed_at"] = agenda.get("refreshed_at", minute)
                if stretch.get("intention"):
                    merged["intention"] = stretch.get("intention")
                carry = slm.sleep_carry(seen_agenda)
                if carry:
                    merged["sleep_carry"] = {"min": carry}
                self._write_life_agenda(aid, day, merged, minute)
                if self.self_directed and meta.get("private_decision"):
                    financial_memory.commit(self.world.get_agent(aid), day, meta["private_decision"])
                if refresh:
                    self._append_log(f"plan_refreshed {aid} {day} minute={minute} from={plan_from}")
                why = str(stretch.get("why") or "").strip()
                if why:
                    # Uykudayken de görünür: gerekçe uyanışı beklemez.
                    self.social.add_episode(
                        aid, day, int(minute), "thought", why, ref=f"why:{day}:{int(minute)}",
                    )
                traits = c.get("traits")
                self.world.thaw_wait_day(aid, day, traits=traits, minute=minute)
                sleep_ev = self.world.apply_sleep_for_day(
                    aid, day, merged, catalog=self.catalog,
                    chronotype=float((traits or {}).get("chronotype", 0.5) if isinstance(traits, dict) else 0.5),
                    minute=int(minute),
                )
                self._journal_when_awake(aid, day, int(minute), lambda: self.social.add_world_events(
                    aid, day, sleep_ev, minute=int(minute)))
                if self.self_directed and brief.get("choices"):
                    at = lch.awake_minute(stretch, plan_from)
                    if at is not None:
                        lch.queue(self.world.get_agent(aid), day, at, meta.get("choices") or [], brief["choices"])
                        self._apply_choices(c, day, int(minute))
                        lch._st(self.world.get_agent(aid)).pop("media_due", None)  # hemen aşağıda üretilir
            try:
                self._activate_arrived_plan_llm(aid, day, merged, minute)
            except Exception as exc:
                self._append_log(f"life_activate_err {aid} {type(exc).__name__}: {exc}")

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
        try:
            return self._start_day_body(day, prev_day, prev_agendas, living_snap, wall)
        finally:
            self.social.hold_day = None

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
            self._life_ask_min = {}
            self._life_fail_min = {}
            # Kaçan yaşanan eylemler kendi dakikasında kapanır; özet bundan sonra.
            for c in self.living_cast():
                aid = c["agent_id"]
                if not self.world.get_agent(aid)["alive"]:
                    continue
                agenda = prev_agendas.get(aid) or self._load_agenda_file(aid, prev_day)
                if agenda is not None:
                    self._apply_choices(c, prev_day, 1439)
                    self.world.apply_due_lived_actions(
                        aid, prev_day, 1439, agenda=agenda,
                        traits=c.get("traits"), catalog=self.catalog,
                    )
                    if slm.is_life_agenda(agenda):
                        import block_executor as bex
                        bex.execute_due_blocks(
                            day=prev_day, minute=1439, agendas={aid: agenda}, by_id=self.by_id,
                            world=self.world, social=self.social, catalog=self.catalog,
                            out_root=self.out_root,
                        )
                        evs = list(self.world.get_agent(aid).pop("_life_sleep_events", None) or [])
                        evs += self.world.close_life_night(aid, prev_day, agenda)
                        self.social.add_world_events(aid, prev_day, evs, minute=1439)
                self._flush_journal(aid, prev_day)
                if self.social.has_held_events(aid):
                    awake = [s for s, _e, b in slm._spans(agenda) if not slm.is_sleep_block(b)]
                    self.social.release_held_events(aid, prev_day, max(1, awake[0]) if awake else 720)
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
                    agenda=prev_agendas.get(aid) or self._load_agenda_file(aid, prev_day),
                )
                st = (sres or {}).get("status")
                if st in ("pending", "skipped_budget", "llm_failed"):
                    summary_ok = False
                elif st not in ("done", "ok", "skipped_empty"):
                    summary_ok = False
            # Tüm ajanlar bittikten sonra tek mühür (erken True → kısmi özet kilidi yok)
            if summary_ok:
                self.summary_done_day = prev_day
                if self.summary_pending_day == prev_day:
                    self.summary_pending_day = None
            else:
                self.summary_pending_day = prev_day
                self._append_log(f"summary_pending {prev_day}")
                # summary_done_day ilerletilmez → retry_world_pendings / sonraki start_day dener

        # Gün dönümü olayları karakter uyanınca günlüğe girer.
        self.social.hold_day = day
        # 1b) 3+ gündür vefat etmiş karakterler için LLM kişi doğumu; isim ve sahiplik halefe geçer (T6)
        for c in self.living_cast():
            reborn_char = self.world.rebirth_if_ready(
                c["agent_id"], day, set(self.by_id), client=self.client
            )
            if reborn_char is not None:
                reborn_char = self._hand_over(c, reborn_char)
                if self.career_v2:
                    self.world.get_agent(reborn_char["agent_id"])["career_v2"] = cv.new_profile()
                self.cast.append(reborn_char)
                self.by_id[reborn_char["agent_id"]] = reborn_char
                self._save_cast()  # rebirth append kalıcı (önce cast, sonra dünya)
                # Duvar: sabit "Yeni taşındım…" cümlesi yok (host metni); yapısal kayıt episode ref ile.
                self.social.add_episode(reborn_char["agent_id"], day, 0, "rebirth", "", ref="rebirth")
                # L3/L4: yeni doğum → meslek + yaşam amacı (K10)
                self._enable_choices(reborn_char, day)
                self.world.ensure_career(
                    reborn_char["agent_id"], day, reborn_char, self.client, self.budget,
                )
                self.world.ensure_life_goal(
                    reborn_char["agent_id"], day, reborn_char, self.client, self.budget,
                    peers=self._goal_peers(reborn_char["agent_id"], day, self.living_cast()),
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
            if self.self_directed:
                self._enable_choices(c, day)
            else:
                pers.ensure_values(c)
            axes = formula_axes(c)
            traits = axes
            prev_contacts = sum(
                1 for m in all_msgs_prev
                if m.get("day") == prev_day and aid in (m.get("author"), m.get("to"))
            ) if prev_day else 0
            # Yakınlık amacı: karşı tarafın bu kişiye ne kadar yakın hissettiği.
            bonds_map = {
                o["agent_id"]: self.social.bond_of(o["agent_id"], aid)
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
                # L7: yıllık bölüm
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
                self.social.release_held_events(aid, day, 0)
                self.world.notify_death_to_peers(aid, day, self.social)
                self.world.generate_memorial_note(aid, self.client, self.budget)

            # Ağır ruhsal krizde gerçek AI kararı (struggle vs end_life, K10: fallback yok)
            if wres.get("crisis_eligible"):
                bonds_sum = [
                    {"peer": o["name"], "bond": self.social.bond_of(aid, o["agent_id"]),
                     "note": self.social.get_bond_note(aid, o["agent_id"], include_meta=False)}
                    for o in cast if o["agent_id"] != aid
                ]
                bonds_sum.sort(key=lambda r: -r["bond"])
                cres = self.world.evaluate_crisis_decision(
                    aid, day, c, self.social.get_digest(aid, c.get("digest", "")),
                    bonds_sum, self.client, self.budget,
                )
                if cres.get("decision") == "end_life":
                    self.social.release_held_events(aid, day, 0)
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
            gres = self.world.ensure_life_goal(aid, day, c, self.client, self.budget, peers=self._goal_peers(aid, day, cast))
            self.world.ensure_pet_offer(aid, day, c, self.client, self.budget)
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
            if gres.get("status") == "active":
                gt = (gres.get("life_goal") or {}).get("title", "")
                # Duvar: yalnız LLM amaç başlığı (birinci tekil host öneki yok); durum kind'da.
                self.social.add_wall_post(aid, day, "life_goal_new", gt)
                self.social.add_episode(aid, day, 0, "life_goal", gt, ref="life_goal_new")
            elif gres.get("status") == "resting":
                self._journal_goal(aid, day, 0, gres)

            self.world.daily_discovery(aid, day, all_ids, count=3)

            adir = day_dir / aid
            adir.mkdir(parents=True, exist_ok=True)
            agenda_path = adir / "agenda.json"
            digest = self.social.get_digest(aid, c.get("digest", ""))

            # Yaşam kararı start_day'de bütün gün yazılmaz; tick o anki hale sorar.
            wire = self.agendas.get(aid)
            ag_now = self.world.get_agent(aid)
            if wire is None and prev_day and prev_day != day and self.client is not None:
                yday = (datetime.fromisoformat(day) - timedelta(days=1)).date().isoformat()
                carried = lm.carry_sleep(
                    prev_agendas.get(aid) or self._load_agenda_file(aid, prev_day), day,
                ) if prev_day == yday else None
                if carried is not None:
                    self._write_life_agenda(aid, day, carried, 0, asked=False)
                    wire = carried
            # Claim/rebirth ilk günü: iş ücreti / lüks / alışveriş yok (uyurken sahte geçmiş)
            quiet_birth = ag_now.get("life_start_day") == day
            # Uyku yalnız bugünün planından; plan yoksa muhasebe plan gelene kadar bekler
            if wire is not None:
                self.world.thaw_wait_day(aid, day, traits=traits)
                sleep_ev = self.world.apply_sleep_for_day(
                    aid, day, wire, catalog=self.catalog,
                    chronotype=float(traits.get("chronotype", 0.5)),
                    minute=int(self.current_minute or 0),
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
                rent_reserve = int(ag_now.get("rent_amount") or ws.DEFAULT_RENT_AMOUNT) + 2500
                # L6: dünya olayı spend_bias (dijital_moda) harcama eşiğini düşürür
                spend_bias = calm.active_event_bias(self.world._calendar(), day)["spend"]
                can_shop = (
                    not quiet_birth
                    and not self.self_directed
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
                    if media_res.get("reason") in ("repeated_music", "repeated_daily"):
                        medm.ensure_media_for_agenda(
                            ag_now, day, wire, c, digest, self.client, self.budget
                        )
                except Exception as exc:
                    self._append_log(f"media_err {aid} {type(exc).__name__}: {exc}")
                # Surf paketleri (yoksa üret, dünya/ruh hali bağlı)
                if wall_minute > 0 and aid not in self._plan_arrived_min:
                    self._plan_arrived_min[aid] = wall_minute
                import agenda_model as agm
                for block in self._surf_due(wire, adir, wall_minute):
                    if int(block.get("start_min") or 0) < wall_minute:
                        continue
                    sp = adir / f"session_{block['start_min']:04d}.json"
                    if sp.exists():
                        continue
                    char = {k: c[k] for k in ("agent_id", "name", "archetype", "blurb", "traits", "axes", "portrait", "values_text", "passions") if k in c}
                    pack, smeta = sw.generate(
                        char, day, block, digest, self.catalog, self.client, None,
                        world_state=self.world.agent_prompt_state(aid, day=day),
                    )
                    if pack is not None:
                        sp.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                        hud = pack.get("hud_line", "")
                        self.world.apply_surf_feedback(aid, day, sw.feedback_line(pack))
                        # Surf child yalnız leisure activity'de ayrı episode;
                        # work+surf satırları BlockExecutor'da iş kartına gömülür.
                        import agenda_model as agm
                        act = agm.activity_of(block, self.catalog)
                        if hud and act == "leisure" and not wire.get("life"):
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
                                channel=agm.surf_channel(block),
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

        self.social.hold_day = None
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
            catalog=self.catalog,
            feed_mind=self.self_directed,
        )
        if self.self_directed:
            self._save_scheduler_state()
            return {"day": day, "agents": day_report, "feed_posts": 0}
        # K8 ortak Akış: yalnız o an gerçekten uyanık olan karakterler için (sabit 10:00 / gece yarısı uyurken geleceğe post yok).
        now_dt = datetime.now()
        live_min = (now_dt.hour * 60 + now_dt.minute) if day == now_dt.date().isoformat() else int(self.current_minute or 0)
        feed_posts = []
        planned_cast = [c for c in cast if self.today_agenda(c["agent_id"]) is not None]
        awake_ids = self._awake_planned_ids(planned_cast, live_min)
        try:
            feed_posts = feed_soc.run_daily_posts(
                feed=self.feed,
                cast=planned_cast,
                world=self.world,
                social=self.social,
                day=day,
                minute=live_min,
                client=self.client,
                budget=self.budget,
                surf_hud_fn=self._surf_hud_lines,
                cache_path=self.media_cache_path,
                awake_ids=awake_ids,
            )
        except Exception as exc:
            self._append_log(f"FEED_POST_ERR {type(exc).__name__}: {exc}")
        self._feed_comment_minute = -1
        self._save_scheduler_state()
        return {"day": day, "agents": day_report, "feed_posts": len(feed_posts)}

    def _awake_planned_ids(self, planned_cast: list[dict], minute: int) -> set[str]:
        """O an ajandasına göre uyanık olan (gece uyku penceresinde olmayan) ajan id'leri."""
        out: set[str] = set()
        for c in planned_cast:
            aid = c["agent_id"]
            if not self.world.get_agent(aid).get("alive", True):
                continue
            ag_plan = self.today_agenda(aid)
            if ag_plan is None:
                continue
            if slm.is_life_agenda(ag_plan):
                if not slm.life_asleep(ag_plan, minute):
                    out.add(aid)
                continue
            if slm.life_asleep(ag_plan, minute):
                continue  # eski yapıdan kalan sabah uykusu
            win = slm.sleep_window(ag_plan)
            if win is not None and slm.in_night_window(minute, win):
                continue
            out.add(aid)
        return out

    def _publish_news_walls(self, day: str, news: dict) -> None:
        """Duvar yansısı: yalnız LLM haber başlığı (published ⇒ LLM). 'Dünya:' host öneki yok."""
        headline = str((news or {}).get("headline") or "").strip()
        if not headline or self.client is None:
            return
        for c in self.living_cast():
            if self.world.get_agent(c["agent_id"])["alive"]:
                self.social.add_wall_post(c["agent_id"], day, "world_news", headline)

    WORLD_RETRY_MAX_PER_DAY = 6
    WORLD_RETRY_BASE_MIN = 5
    WORLD_RETRY_MAX_WAIT_MIN = 180

    def _world_retry_due(self, key: str, day: str, now: datetime | None) -> bool:
        # now=None: doğrudan manuel retry çağrısı (admin/test) → backoff atlanır
        if now is None:
            return True
        st = self._world_retry_state.get(key)
        if not st or st.get("day") != day:
            return True
        if int(st.get("attempts") or 0) >= self.WORLD_RETRY_MAX_PER_DAY:
            return False
        nxt = st.get("next_try_at")
        if isinstance(nxt, datetime) and now < nxt:
            return False
        return True

    def _infra_retry(self, payload: object) -> bool:
        """Kota / bütçe bekleyişi içerik tavanını yakmasın; 11:00 sonrası yeniden denensin."""
        text = str(payload or "")
        return any(
            token in text
            for token in (
                "DailyQuotaCooldownError",
                "daily_quota",
                "BudgetExhaustedError",
                "skipped_budget",
                "daily_budget_exhausted",
                "PriorityDeferredError",
            )
        )

    def _world_retry_note(self, key: str, day: str, now: datetime | None, ok: bool, infra: bool = False) -> None:
        if ok:
            self._world_retry_state.pop(key, None)
            return
        if now is None:
            return
        st = self._world_retry_state.get(key)
        prev = int(st.get("attempts") or 0) if (st and st.get("day") == day) else 0
        if infra:
            self._world_retry_state[key] = {
                "day": day,
                "attempts": prev,
                "next_try_at": now + timedelta(minutes=self.WORLD_RETRY_BASE_MIN),
            }
            return
        attempts = prev + 1
        wait_min = min(self.WORLD_RETRY_MAX_WAIT_MIN, self.WORLD_RETRY_BASE_MIN * (3 ** (attempts - 1)))
        self._world_retry_state[key] = {
            "day": day,
            "attempts": attempts,
            "next_try_at": now + timedelta(minutes=wait_min),
        }

    def retry_world_pendings(self, day: str, now: datetime | None = None) -> dict:
        """K10: bekleyen dünya haberi / anıt metni / yıllık bölüm. Fail → üstel backoff ile tekrar dener."""
        out = {"news": 0, "memorial": 0, "year_chapter": 0, "weekly": 0, "daily_digest": 0}
        standing_changed = False
        if self.client is None:
            return out
        now_dt = now
        try:
            # Günlük digest: yalnızca gerçekten yaşanmış ve pending kalmış önceki gün için dene
            prev = None
            if self.summary_pending_day and self.summary_pending_day != self.summary_done_day:
                prev = self.summary_pending_day
            elif self.current_day:
                try:
                    from datetime import date as _date
                    cand = (_date.fromisoformat(self.current_day) - timedelta(days=1)).isoformat()
                    if cand != self.summary_done_day and (self.out_root / cand).exists():
                        prev = cand
                except Exception:
                    prev = None
            if (
                prev
                and self.summary_done_day != prev
                and self.budget.remaining() > 0
                and self._world_retry_due(f"daily_digest:{prev}", day, now_dt)
            ):
                name_map = {x["agent_id"]: x.get("name", x["agent_id"]) for x in self.living_cast()}
                all_msgs = msg.load_all_messages(self.threads_root)
                summary_ok = True
                summary_infra = False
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
                        agenda=self._load_agenda_file(aid, prev),
                    )
                    st = (sres or {}).get("status")
                    if st not in ("done", "ok", "skipped_empty"):
                        summary_ok = False
                        if self._infra_retry(sres):
                            summary_infra = True
                self._world_retry_note(
                    f"daily_digest:{prev}", day, now_dt, summary_ok, infra=summary_infra and not summary_ok
                )
                if summary_ok:
                    self.summary_done_day = prev
                    if self.summary_pending_day == prev:
                        self.summary_pending_day = None
                    out["daily_digest"] = 1
                    self._save_scheduler_state()

            cal = self.world._calendar()
            need_news = False
            for key in ("weekly_event", "daily_bulletin"):
                slot = cal.get(key)
                if isinstance(slot, dict) and slot.get("day") == day and slot.get("news_pending"):
                    need_news = True
                    break
            if need_news and self.budget.remaining() > 0 and self._world_retry_due("world_news", day, now_dt):
                res = self.world.generate_world_news(day, self.client, self.budget)
                if res.get("status") == "published":
                    for row in res.get("all") or [res.get("news")]:
                        if isinstance(row, dict) and row.get("headline"):
                            self._publish_news_walls(day, row)
                            out["news"] += 1
                    cal = self.world._calendar()
                    still_pending = False
                    for key in ("weekly_event", "daily_bulletin"):
                        slot = cal.get(key)
                        if isinstance(slot, dict) and slot.get("news_pending") and (
                            slot.get("day") == day or key == "weekly_event"
                        ):
                            still_pending = True
                            break
                    self._world_retry_note(
                        "world_news", day, now_dt, not still_pending,
                        infra=still_pending and self._infra_retry(res),
                    )
                else:
                    self._world_retry_note(
                        "world_news", day, now_dt, False, infra=self._infra_retry(res)
                    )
            for c in self.living_cast():
                aid = c["agent_id"]
                ag = self.world.get_agent(aid)
                if not ag.get("alive") and ag.get("memorial_pending"):
                    if self.budget.remaining() <= 0 or not self._world_retry_due(f"memorial:{aid}", day, now_dt):
                        continue
                    res = self.world.generate_memorial_note(aid, self.client, self.budget)
                    ok_m = res.get("status") == "published"
                    self._world_retry_note(
                        f"memorial:{aid}", day, now_dt, ok_m, infra=self._infra_retry(res)
                    )
                    if ok_m:
                        out["memorial"] += 1
                mem = self.social.memory_of(aid)
                if ag.get("alive") and mem.get("weekly_pending") and mem.get("weekly_pending_end"):
                    if self.budget.remaining() > 0 and self._world_retry_due(f"weekly:{aid}", day, now_dt):
                        wres = ms_sum.generate_weekly(
                            self.social, aid, str(mem["weekly_pending_end"]),
                            self.client, self.budget, me=c,
                        )
                        ok_w = wres.get("status") == "published"
                        self._world_retry_note(
                            f"weekly:{aid}", day, now_dt, ok_w, infra=self._infra_retry(wres)
                        )
                        if ok_w:
                            out["weekly"] += 1
                if ag.get("alive") and mem.get("year_chapter_pending") and mem.get("year_chapter_pending_age") is not None:
                    if self.budget.remaining() <= 0 or not self._world_retry_due(f"year:{aid}", day, now_dt):
                        continue
                    res = ms_sum.generate_year_chapter(
                        self.social, aid, mem.get("year_chapter_pending_day") or day,
                        int(mem["year_chapter_pending_age"]), c,
                        self.client, self.budget,
                        world_state=self.world.agent_prompt_state(aid, day=day),
                    )
                    ok_y = res.get("status") == "published"
                    self._world_retry_note(
                        f"year:{aid}", day, now_dt, ok_y, infra=self._infra_retry(res)
                    )
                    if ok_y:
                        out["year_chapter"] += 1
                if self.career_v2 and ag.get("alive") and cv.needs_standing(ag):
                    if self.budget.remaining() <= 0 or not self._world_retry_due(f"standing:{aid}", day, now_dt):
                        continue
                    cres = self.world.ensure_career(aid, day, c, self.client, self.budget)
                    ok_s = cres.get("status") == "standing"
                    self._world_retry_note(
                        f"standing:{aid}", day, now_dt, ok_s, infra=self._infra_retry(cres)
                    )
                    if ok_s:
                        standing_changed = True
                        if ag.get("life_goal_regen_pending"):
                            self.world.ensure_life_goal(
                                aid, day, c, self.client, self.budget,
                                peers=self._goal_peers(aid, day, self.living_cast()),
                            )
                        for cev in self.world.consume_career_events(aid):
                            if cev.get("kind") == "promotion":
                                self.social.add_wall_post(aid, day, "career_promotion", str(cev.get("title") or ""))
                                self.social.add_episode(aid, day, 0, "career", str(cev.get("title") or ""), ref="career_promotion")
        except Exception as exc:
            self._append_log(f"WORLD_RETRY_ERR {type(exc).__name__}: {exc}")
        if any(out.values()) or standing_changed:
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
                self._bind_continuity_nights()
                win = ag.get("_continuity_win") if isinstance(ag.get("_continuity_win"), dict) else None
                ag["presence"] = "home"
                ag["away_place"] = None
                if win and int(minute) < int(win.get("wake") or 0):
                    ag["current_room"] = "Yatak"
                elif win and ag.get("current_room") == "Yatak":
                    ag["current_room"] = "Salon"
                elif not ag.get("current_room"):
                    ag["current_room"] = "Salon"
                continue
            if self._device_fresh(aid, now):
                continue
            try:
                self.world.sync_room_from_agenda(aid, minute, agenda, self.catalog)
            except Exception as exc:
                self._append_log(f"room_sync_err {aid} {type(exc).__name__}: {exc}")

    def _journal_when_awake(self, aid: str, day: str, minute: int, write) -> None:
        """Karakter uyuyorsa günlük kaydını uyanışa bekletir."""
        agenda = self.today_agenda(aid)
        if not (slm.is_life_agenda(agenda) and self.world.agent_asleep_at(aid, minute, agenda)):
            write()
            return
        with self.lock:
            self.social.hold_day = day
            try:
                write()
            finally:
                self.social.hold_day = None

    def _release_held_events(self, c: dict, day: str, minute: int, agenda: dict | None) -> None:
        aid = c["agent_id"]
        if not self.social.has_held_events(aid) or minute <= 0:
            return
        ag = self.world.get_agent(aid)
        if self.world.agent_asleep_at(aid, minute, agenda):
            return
        if agenda is None:
            if self.client is not None and minute < 1200:
                return  # ilk karar gelince gerçek uyanış bilinir
            if not ag.get("_continuity_win") and minute < self.world.lived_wake_minute(ag, day, None, c.get("traits")):
                return
        stamp = int(minute)
        if slm.is_life_agenda(agenda):
            # Geç kalan tik: kayıt gerçek uyanış dakikasına düşer.
            runs = [r for r in slm.sleep_runs(agenda) if r["closed"] and r["end"] <= minute]
            if runs:
                stamp = int(runs[-1]["end"])
        self.social.release_held_events(aid, day, max(1, stamp))

    def _apply_lived_now(self, day: str, minute: int) -> None:
        """Yaşanan eylem kapısı: vadesi gelen mutasyon + günlük aynı dakikada."""
        self._bind_continuity_nights()
        for c in self.living_cast():
            aid = c["agent_id"]
            if not self.world.get_agent(aid).get("alive"):
                continue
            agenda = self.today_agenda(aid)
            if slm.is_life_agenda(agenda):
                import block_executor as bex
                bex.log_due_wakes(self.social, aid, day, agenda, minute)
            self._release_held_events(c, day, minute, agenda)
            res = self.world.apply_due_lived_actions(
                aid, day, minute, agenda=agenda,
                traits=c.get("traits"), catalog=self.catalog,
                arrived_min=self._plan_arrived_min.get(aid),
            )
            if {"drop_book", "drop_series"} & set(self._apply_choices(c, day, int(minute))):
                lch._st(self.world.get_agent(aid))["media_due"] = True
            sleep_ev = self.world.get_agent(aid).pop("_life_sleep_events", None)
            if sleep_ev:
                self._journal_when_awake(aid, day, int(minute), lambda: self.social.add_world_events(
                    aid, day, sleep_ev, minute=int(minute)))
            shop = res.get("shop") if isinstance(res, dict) else None
            if isinstance(shop, dict) and shop.get("status") == "ordered":
                item = str((shop.get("order") or {}).get("item") or "")
                if item:
                    self.social.add_wall_post(aid, day, "order", item)
            if self.world.agent_asleep_at(aid, minute, agenda):
                continue  # kariyer haberi uyanınca
            for cev in self.world.consume_career_events(aid):
                kind = cev.get("kind")
                stamp = max(1, int(minute))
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
            if media_res.get("reason") in ("repeated_music", "repeated_daily"):
                medm.ensure_media_for_agenda(
                    ag_now, day, wire, cast_row, digest, self.client, self.budget,
                )
        except Exception as exc:
            self._append_log(f"media_err {agent_id} {type(exc).__name__}: {exc}")
        adir = self._day_dir(day) / agent_id
        adir.mkdir(parents=True, exist_ok=True)
        import agenda_model as agm
        for block in self._surf_due(wire, adir, minute):
            if int(block.get("start_min") or 0) < int(minute):
                continue
            sp = adir / f"session_{int(block['start_min']):04d}.json"
            if sp.exists():
                continue
            char = {k: cast_row[k] for k in ("agent_id", "name", "archetype", "blurb", "traits", "axes", "portrait", "values_text", "passions") if k in cast_row}
            pack, smeta = sw.generate(
                char, day, block, digest, self.catalog, self.client, None,
                world_state=self.world.agent_prompt_state(agent_id, day=day),
            )
            if pack is not None:
                sp.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                hud = pack.get("hud_line", "")
                self.world.apply_surf_feedback(agent_id, day, sw.feedback_line(pack))
                import agenda_model as agm
                act = agm.activity_of(block, self.catalog)
                if hud and act == "leisure" and not wire.get("life"):
                    room = ws.room_for_block(block, self.catalog) or self.world.get_agent(agent_id).get("current_room")
                    bid = block.get("block_id") or agm.block_id_for(
                        day, agent_id, int(block.get("start_min", 0))
                    )
                    import block_executor as be
                    self.social.add_episode(
                        agent_id,
                        day,
                        int(block.get("start_min", 0)),
                        "surf",
                        hud,
                        room=room,
                        channel=agm.surf_channel(block),
                        block_id=bid,
                        ref=f"surf:{bid}",
                        lines=be.surf_step_lines(pack) or None,
                    )
            else:
                pp = adir / f"session_{int(block['start_min']):04d}.pending.json"
                if not pp.exists():
                    pp.write_text(json.dumps({
                        "agent_id": agent_id, "day": day, "kind": "surf",
                        "block_start": block["start_min"], "reason": smeta.get("reason"),
                        **pq.new_pending(pq.utcnow(), smeta.get("errors", [])),
                    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        axes = formula_axes(cast_row)
        traits = axes
        rent_reserve = int(ag_now.get("rent_amount") or ws.DEFAULT_RENT_AMOUNT) + 2500
        spend_bias = calm.active_event_bias(self.world._calendar(), day)["spend"]
        can_shop = (
            not self.self_directed
            and ag_now.get("savings_goal") is None
            and self.client is not None
            and ws.should_try_shop(agent_id, day, axes["spending_drive"], spend_bias)
            and int(ag_now.get("money") or 0) >= rent_reserve
            and int(ag_now.get("debt") or 0) <= 0
            and int(ag_now.get("rent_overdue_days") or 0) <= 0
        )
        if can_shop:
            ord_res = self.world.generate_ai_order(
                agent_id, day, cast_row, digest, self.client, self.budget, defer=True,
            )
            if ord_res.get("status") == "goal_set":
                g = ord_res["savings_goal"]
                stamp = max(
                    int(minute),
                    int(self.world.lived_wake_minute(ag_now, day, wire, traits)),
                )
                self._journal_when_awake(agent_id, day, int(minute), lambda: self.social.add_episode(
                    agent_id, day, stamp, "goal", str(g["item"]),
                    ref=f"savings_goal_set:{int(g['target_price'])}",
                ))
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
                    arrived_min=self._plan_arrived_min.get(agent_id),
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
        dt = now or istanbul_now()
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
                self._maybe_replan_today(day)
                self.start_day(day, minute=minute)
            if self.client is not None:
                self._maybe_life_decide(day, minute)

            if self.client is not None:
                with self.lock:
                    self.retry_pending_births()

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
                        self._dm_agendas(living), living, after_min=self._plan_arrived_min, now=int(minute),
                    )
                # Canlı ihtiyaç SSOT: [prev_min, minute) piecewise (gün içi)
                # Faz 1 B: bugün plan yoksa ihtiyaç donar. Kira/kapı wait_day ile sürer.
                # İmleç: sticky/restart aynı dilimi ikinci kez basmasın.
                eff = self._effective_agendas()
                if minute > prev_min:
                    # Sıra SSOT: kapı/stok → blok mutasyonu (öğün fed) → integrate.
                    # Eski sıra integrate→save→progress idi; restart meal_session_fed'i
                    # diskte False bırakıp öğünde aç bırakıyordu.
                    self._apply_lived_now(day, minute)
                    self._flush_all_journals(day)  # aynı dakikada oluş sırası korunsun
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
                    self._flush_all_journals(day)  # aynı dakikada oluş sırası korunsun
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
                    self._flush_all_journals(day)  # aynı dakikada oluş sırası korunsun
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
                    and not self.self_directed
                    and feed_soc.feed_budget_ok(self.budget)
                    and minute >= 720
                    and (self._feed_comment_minute < 0 or minute - self._feed_comment_minute >= 180)
                ):
                    self._feed_comment_minute = minute
                    do_feed = True

            # Uzun ağ/LLM adımları: HTTP GET/POST uçları `self.lock` bekleyip timeout yemesin
            # Yarın planı yatışta yazılmaz; sabah o anki hale bakılır.
            self._follow_up_choices(day, minute)
            ran = engine.step_to(minute, floor=int(prev_min or 0)) if engine is not None else []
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
                    minute=int(self.current_minute or 0),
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
                                now=int(minute),
                            )
                        self.world.save()
                        self.social.save()
                world_retry = self.retry_world_pendings(day, now=now)
                retried_world = sum(world_retry.values())

            # Canlı gün içi paylaşımlar: karakter kendi AI uyanış saatinde uyandığında gerçek dakika+odasıyla paylaşır
            if (
                self.client is not None
                and not self.self_directed
                and feed_soc.feed_budget_ok(self.budget)
                and (self.feed.data.get("meta") or {}).get("posts_done_day") != day
            ):
                try:
                    with self.lock:
                        planned_cast = [
                            c for c in self.living_cast()
                            if self.today_agenda(c["agent_id"]) is not None
                        ]
                        awake_ids = self._awake_planned_ids(planned_cast, minute)
                    if awake_ids:
                        feed_soc.run_daily_posts(
                            feed=self.feed,
                            cast=planned_cast,
                            world=self.world,
                            social=self.social,
                            day=day,
                            minute=minute,
                            client=self.client,
                            budget=self.budget,
                            surf_hud_fn=self._surf_hud_lines,
                            cache_path=self.media_cache_path,
                            awake_ids=awake_ids,
                        )
                except Exception as exc:
                    self._append_log(f"FEED_TICK_POST_ERR {type(exc).__name__}: {exc}")

            # Feed yorumları: günde birkaç tur (öğlen+akşam bandı), rezerv korunur
            feed_comments = sum(int((r.get("feed") or {}).get("comments") or 0) for r in ran)
            if do_feed:
                try:
                    with self.lock:
                        living = [
                            c for c in self.living_cast()
                            if self.today_agenda(c["agent_id"]) is not None
                        ]
                        awake = self._awake_planned_ids(living, minute)
                        alive_map = {c["agent_id"]: c["agent_id"] in awake for c in living}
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
            world_dirty = False
            social_dirty = False
            room = payload.get("room")
            if room in ws.VALID_ROOMS and ag["alive"] and ag.get("current_room") != room:
                ag["current_room"] = room
                world_dirty = True
            # M5: cihaz Take ack → kapida siparişler teslim
            ack = payload.get("event_ack") if isinstance(payload.get("event_ack"), dict) else {}
            if ack and ag["alive"]:
                day = self.current_day or dt.date().isoformat()
                acked = self.world.ack_door_take(
                    agent_id, day,
                    food=bool(ack.get("FoodArrive")),
                    parcel=bool(ack.get("ParcelArrive")),
                    minute=int(self.current_minute or (dt.hour * 60 + dt.minute)),
                )
                if acked:
                    world_dirty = True
                if self._flush_journal(agent_id, day) > 0:
                    world_dirty = True
                    social_dirty = True
            # K12: needs hub SSOT — cihaz needs yazamaz (gönderirse yok say)
            if world_dirty:
                self.world.save()
            if social_dirty:
                self.social.save()
            hb = {
                "last_seen_iso": dt.isoformat(timespec="seconds"),
                "room": ag["current_room"],
                "pose": str(payload.get("pose", "")),
                "vitality_hash": str(payload.get("vitality_hash", "")),
            }
            fw = str(payload.get("fw") or "").strip()
            if fw:
                hb["fw"] = fw[:32]
            self.device_heartbeats[agent_id] = hb
            return hb

    def _tick_body_interrupt_relief(self, day: str, minute: int) -> None:
        """K12: beden relief hub tick'te — OLED sync'e bağlı kalmasın (mesane 0'da kilitlenmesin).

        Gece tuvalet / hard → OLED için pending kuyruğa basılır.
        Bugün ajanda yoksa son onaylı planla uyku/öğün penceresi okunur (K10).
        """
        self._bind_continuity_nights()
        for c in self.living_cast():
            aid = c["agent_id"]
            if aid not in self.by_id:
                continue
            ag = self.world.get_agent(aid)
            if not ag.get("alive"):
                continue
            agenda = self.today_agenda(aid)
            if agenda is None:
                continue
            applied = self.world.apply_body_interrupt_relief(
                aid, day, minute, agenda=agenda
            )
            if not applied:
                continue
            q = self.pending_body_events.setdefault(aid, [])
            if "bladder_night_toilet" in applied or "bladder_hard_relief" in applied:
                if not self.world.oled_hard_already_sent(aid, "bladder_hard"):
                    q.append({"kind": "bladder_hard", "day": day, "minute": minute})
            if "hunger_hard_relief" in applied:
                if not self.world.oled_hard_already_sent(aid, "hunger_hard"):
                    q.append({"kind": "hunger_hard", "day": day, "minute": minute})
            if len(q) > 8:
                self.pending_body_events[aid] = q[-8:]

    def play_clock(self, now: datetime | None = None) -> datetime:
        """Cihaz + web + sağlık için tek oyun saati (K11).

        Canlıda İstanbul duvar dakikası. Çevrimdışı testte yaşanan imleç
        (`current_minute`) kalır; testler dakikayı elle kurabilsin.
        """
        if now is not None:
            return now
        if callable(self._game_now):
            return self._game_now()
        if self.offline:
            day = self.current_day or istanbul_now().date().isoformat()
            minute = int(self.current_minute or 0)
            hh, mm = divmod(max(0, min(1439, minute)), 60)
            y, mo, d = (int(x) for x in str(day).split("-"))
            return datetime(y, mo, d, hh, mm)
        return istanbul_now()

    def play_minute(self, now: datetime | None = None) -> int:
        dt = self.play_clock(now)
        return dt.hour * 60 + dt.minute

    def device_sync_payload(self, agent_id: str, now: datetime | None = None) -> dict:
        """§11.1 + M5: plan/timeline + body_events (metin yok)."""
        dt = self.play_clock(now)
        with self.lock:
            ag = self.world.get_agent(agent_id)
            minute = dt.hour * 60 + dt.minute
            day = self.current_day or dt.date().isoformat()
            agenda = self.today_agenda(agent_id) if ag["alive"] else None
            timeline = self.engine.timeline_for(agent_id) if (self.engine and ag["alive"]) else []
            win = slm.sleep_window(agenda) if agenda else None
            life_night = None
            if slm.is_life_agenda(agenda):
                life_night = slm.life_asleep(agenda, minute)
                run = slm.life_run_at(agenda, minute) if life_night else None
                if run is not None:
                    win = {"bedtime": slm.run_start(agenda, run) % 1440, "wake": min(1439, int(run["end"]))}
            if win is None and agenda is None and ag["alive"]:
                self._bind_continuity_nights()
                win = self.continuity_night(agent_id)
            sleep = None
            hint_pose = None
            hint_room = None
            if win is not None:
                sleep = {"bedtime_min": int(win["bedtime"]), "wake_min": int(win["wake"])}
                night = (
                    int(minute) < int(win["wake"])
                    if agenda is None
                    else slm.in_night_window(minute, win)
                )
                if life_night is not None:
                    night = life_night
                if night:
                    hint_pose = "uyu"
                    hint_room = "Yatak"
                elif agenda is None and (ag.get("current_room") == "Yatak" or not hint_room):
                    hint_pose = "idle"
                    hint_room = "Salon"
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
            world_dirty = False
            social_dirty = False
            if presence == "away":
                hint_pose = "away"
                hint_room = "Hol"
                # Sync presence SSOT; world bayatsa hard interrupt sızmasın
                if ag.get("presence") != "away" or ag.get("away_place") != away_place:
                    ag["presence"] = "away"
                    ag["away_place"] = away_place
                    world_dirty = True
            else:
                # Eve dönüş: away kilitlenmesin (kapı alma + hard event)
                if ag.get("presence") != "home" or ag.get("away_place") is not None:
                    ag["presence"] = "home"
                    ag["away_place"] = None
                    world_dirty = True
            orders_before = [(o.get("id"), o.get("status")) for o in (ag.get("orders") or [])]
            needs_before = dict(ag.get("needs") or {})
            body_events = (
                self.world.body_events_for(agent_id, day, minute, agenda=agenda)
                if ag["alive"] else []
            )
            if ag.get("alive"):
                orders_after = [(o.get("id"), o.get("status")) for o in (ag.get("orders") or [])]
                if body_events or orders_after != orders_before or dict(ag.get("needs") or {}) != needs_before:
                    world_dirty = True
                if self._flush_journal(agent_id, day) > 0:
                    world_dirty = True
                    social_dirty = True
            # Tick'te biriken hard sinyalleri (cihaz o dakikada yoksa kaçmasın)
            pending = self.pending_body_events.pop(agent_id, [])
            if pending:
                seen = {(e.get("kind"), e.get("day"), e.get("minute")) for e in body_events}
                for e in pending:
                    key = (e.get("kind"), e.get("day"), e.get("minute"))
                    kind = str(e.get("kind") or "")
                    if key in seen:
                        continue
                    if kind in ("bladder_hard", "hunger_hard") and self.world.oled_hard_already_sent(
                        agent_id, kind
                    ):
                        continue
                    body_events.append(e)
                    seen.add(key)
                    if kind in ("bladder_hard", "hunger_hard"):
                        self.world.mark_oled_hard_sent(agent_id, kind)
            if world_dirty:
                self.world.save()
            if social_dirty:
                self.social.save()
            # agenda: None → JSON null → cihaz clear; boş blocks da clear
            agenda_wire = device_agenda_window(agenda, minute) if agenda else None
            out = {
                "server_time_iso": dt.isoformat(timespec="seconds"),
                "game_day": day,
                "game_minute": minute,
                "agent_id": agent_id,
                "alive": ag["alive"],
                "death_room": ag["death_room"],
                "death_cause": ag.get("death_cause"),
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
            hb = self.device_heartbeats.get(agent_id) or {}
            import firmware_ota as fwota
            offer = fwota.ota_offer(hb.get("fw"))
            if offer:
                out["ota"] = offer
            return out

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

    def retry_pending_births(self) -> int:
        """K10: isim verilmiş ama kişi yazılamamış slotları yeniden dener."""
        if self.client is None:
            return 0
        n = 0
        for row in list(self.cast):
            if row.get("birth_status") != "pending":
                continue
            name = str(row.get("name") or "").strip()
            if not name or row.get("life_started"):
                continue
            err, _out = self._activate_slot_unlocked(row, name)
            if err is None:
                n += 1
        return n

    def claim_status(self, claim_token: str) -> dict:
        with self.lock:
            row = self._row_by_token("claim_token", claim_token)
            if row is None:
                return {"status": "unknown"}
            if own.is_living(row):
                return {"status": "active", "agent_id": row["agent_id"], "name": row.get("name", "")}
            if (row.get("name") or "").strip() and row.get("birth_status") == "pending":
                return {
                    "status": "pending_identity",
                    "agent_id": row["agent_id"],
                    "name": row.get("name", ""),
                }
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

    def _used_setup_codes(self) -> set[str]:
        return {
            own.normalize_setup_code(str(c.get("setup_code") or ""))
            for c in self.cast
            if not own.is_living(c) and c.get("setup_code")
        }

    def ensure_setup_code(self, row: dict) -> str | None:
        """Hayatı başlamamış slot için benzersiz 4 haneli kurulum kodu döner."""
        with self.lock:
            if own.is_living(row) or row.get("reborn_as"):
                return None
            existing = own.normalize_setup_code(str(row.get("setup_code") or ""))
            if len(existing) == 4:
                return existing
            code = own.new_setup_code(self._used_setup_codes())
            row["setup_code"] = code
            self._save_cast()
            return code

    def _next_slot_index(self) -> int:
        mx = 0
        for c in self.cast:
            aid = str(c.get("agent_id") or "")
            m = re.match(r"^desp-cast-(\d+)", aid)
            if m:
                mx = max(mx, int(m.group(1)))
            pu = str(c.get("portal_user") or "")
            m2 = re.match(r"^u(\d+)$", pu)
            if m2:
                mx = max(mx, int(m2.group(1)))
        return mx + 1

    def _create_empty_slot_unlocked(
        self,
        *,
        portal_user: str | None = None,
        portal_pin: str | None = None,
        reserved: bool = False,
    ) -> dict:
        idx = self._next_slot_index()
        aid = f"desp-cast-{idx:02d}"
        while aid in self.by_id:
            idx += 1
            aid = f"desp-cast-{idx:02d}"
        pu = own.normalize_portal_user(portal_user or "") or f"u{idx:02d}"
        slot = own.empty_slot(
            aid,
            portal_user=pu,
            portal_pin=portal_pin,
            reserved=reserved,
        )
        self.cast.append(slot)
        self.by_id[aid] = slot
        return slot

    def _row_by_setup_code(self, code: str) -> dict | None:
        want = own.normalize_setup_code(code)
        if len(want) != 4:
            return None
        for c in self.cast:
            if own.is_living(c) or c.get("reborn_as"):
                continue
            have = own.normalize_setup_code(str(c.get("setup_code") or ""))
            if len(have) == 4 and hmac.compare_digest(have, want):
                return c
        return None

    def manage_invite(self, action: str, label: str, key: str) -> tuple[str | None, dict]:
        with self.lock:
            if action == "reserve_claim":
                # Daha önce gönderilmiş, belirli bir slota bağlı daveti koru.
                row = self._row_by_token("claim_token", key) if key else None
                if not row or not self._invite_slot_free(row):
                    return "unavailable", {"message": "Bu yer artık boş değil."}
                row["reserved"] = True
                self._save_cast()
                return None, {"ok": True}
            if action == "create":
                if len(label) > 64:
                    return "invalid_label", {"message": "En fazla 64 karakter gir."}
                item = {"id": own.new_token(), "token": own.new_token(), "label": label.strip(),
                        "status": "pending", "created_at": datetime.now().isoformat(timespec="seconds")}
                self.invites.append(item)
            elif action == "cancel":
                item = next((i for i in self.invites if i["id"] == key), None)
                if not item or item["status"] != "pending":
                    return "unavailable", {"message": "Bu davet artık beklemede değil."}
                item.pop("token", None)
                item["status"] = "cancelled"
            else:
                return "invalid_action", {"message": "Geçersiz işlem."}
            self._save_cast()
            return None, dict(item)

    @staticmethod
    def _invite_slot_free(row: dict) -> bool:
        return not any(row.get(k) for k in (
            "life_started", "name", "reborn_as", "reserved", "claimed_at",
            "device_id", "pending_device_id", "setup_code",
        ))

    def redeem_invite(self, token: str, name: str, pin: str, *, check_only: bool = False):
        with self.lock:
            item = next((i for i in self.invites if i["status"] == "pending"
                         and token and i.get("token") == token), None)
            if not item:
                return "unavailable", {"message": "Davet geçersiz, kullanılmış veya iptal edilmiş."}
            if check_only:
                return None, {"status": "ready"}
            if len(pin) != 4 or not pin.isascii() or not pin.isdigit():
                return "invalid_pin", {"message": "Şifre 4 rakamdan oluşmalı."}
            row = next((c for c in self.cast if self._invite_slot_free(c)), None)
            created = row is None
            if created:
                row = self._create_empty_slot_unlocked()
            try:
                return self._activate_slot_unlocked(row, name, portal_pin=pin, invite=item)
            finally:
                if created and not row.get("life_started"):
                    self.cast.remove(row)
                    self.by_id.pop(row["agent_id"], None)

    def _activate_slot_unlocked(
        self,
        row: dict,
        raw_name: str,
        *,
        portal_pin: str | None = None,
        invite: dict | None = None,
    ) -> tuple[str | None, dict]:
        """İsim doğrulama + kişilik doğumu + dünya kaydı (claim ve setup_activate ortak)."""
        if own.is_living(row):
            return "already_claimed", {
                "status": "active",
                "agent_id": row["agent_id"],
                "name": row.get("name", ""),
            }
        name, err = own.validate_name(raw_name)
        if err:
            return "invalid_name", {"message": err}
        want_key = own.normalize_login_key(name)
        taken = {
            own.normalize_login_key(c.get("name") or "")
            for c in self.cast
            if c is not row and c.get("life_started") and (c.get("name") or "").strip()
        }
        if want_key in taken:
            return "name_taken", {"message": "Bu isim başka bir Desp'te kullanılıyor."}
        aid = row["agent_id"]
        existing_name = (row.get("name") or "").strip()
        if existing_name and own.normalize_login_key(existing_name) != want_key:
            return "name_locked", {"message": "Bu Desp'in adı zaten verildi."}
        if existing_name:
            name = existing_name
        char = ws.born_character(
            aid,
            f"claim|{aid}|{row.get('claim_token') or ''}",
            name,
            client=self.client,
            rebirth="-r" in str(aid),
            peer_passions=[c.get("passions") or [] for c in self.living_cast()],
            peer_axes=[c.get("axes") or c.get("traits") or {} for c in self.living_cast()],
            others=[f"İlgi: {', '.join(c.get('passions') or [])}. {c.get('manner') or ''} {c['portrait']}"
                    for c in self.living_cast() if c.get("portrait")],
            taken_sociability=[(c.get("axes") or c.get("traits") or {}).get("sociability")
                               for c in self.living_cast()],
        )
        if char.get("birth_status") != "born":
            if invite is not None:
                return "identity_pending", {"message": "Karakter henüz hazırlanamadı. Biraz sonra tekrar dene."}
            pending_updates = dict(
                name=name,
                birth_status="pending",
                life_started=False,
            )
            if portal_pin is not None:
                pending_updates["portal_pin"] = portal_pin
            row.update(pending_updates)
            self._save_cast()
            return "identity_pending", {
                "status": "pending_identity",
                "agent_id": aid,
                "name": name,
                "message": "Kişi henüz yazılamadı. Biraz sonra yeniden dene.",
            }
        updates = dict(
            name=name,
            archetype=char["archetype"],
            blurb=char["blurb"],
            portrait=char["portrait"],
            manner=char.get("manner") or "",
            traits=char["traits"],
            axes=char["axes"],
            values=char.get("values") or {},
            values_text=list(char.get("values_text") or []),
            passions=list(char.get("passions") or []),
            age=char.get("age"),
            sleep_need_min=char.get("sleep_need_min"),
            birth_status="born",
            digest="",
            life_started=True,
            viewer_token=own.new_token(),
            # Eski claim linki bir daha kullanılmasın (yeniden isim/bind sızıntısı)
            claim_token=own.new_token(),
            setup_code=None,
            reserved=False,
            claimed_at=datetime.now().isoformat(timespec="seconds"),
        )
        if portal_pin is not None:
            updates["portal_pin"] = portal_pin
        row.update(updates)
        ag = self.world.get_agent(aid, name, char["archetype"])
        if self.career_v2:
            ag["career_v2"] = cv.new_profile()
        ag["name"] = name
        ag["archetype"] = char["archetype"]
        ag["portrait"] = char["portrait"]
        ag["passions"] = list(char.get("passions") or [])
        ag["axes"] = dict(char.get("axes") or {})
        sat = ag.get("passion_sat") if isinstance(ag.get("passion_sat"), dict) else {}
        for p in ag["passions"]:
            sat.setdefault(p, 60.0)
        ag["passion_sat"] = sat
        if char.get("age") is not None:
            ag["age"] = int(char["age"])
        if char.get("sleep_need_min") is not None:
            ag["base_sleep_need_min"] = int(char["sleep_need_min"])
            ag["sleep_need_min"] = int(char["sleep_need_min"])
        if self.self_directed:
            row["values"] = {}
            lch.enable(self.world, aid)
        # Davet ve karakter aynı atomik cast.json yazımında kesinleşir.
        if invite is not None:
            invite.pop("token", None)
            invite.update(status="used", agent_id=aid, name=name)
        self._save_cast()
        self.world.save()
        # Aynı gün motor yeniden kurulur (world guard'ları çift etki engeller) → yeni hayat bugüne katılır.
        self.engine = None
        return None, {
            "status": "active",
            "agent_id": aid,
            "name": name,
            "viewer_token": row["viewer_token"],
            "view_path": f"/web/app.html?view={row['viewer_token']}",
            "note": "İzleme bağlantını sakla; Desp'ine yalnız bu bağlantıyla bakılır.",
        }

    def setup_status(self, code: str) -> tuple[str | None, dict]:
        """OLED'deki 4 haneli kurulum kodunu doğrular (sır sızdırmaz)."""
        want = own.normalize_setup_code(code)
        if len(want) != 4:
            return "invalid_code", {"message": "4 haneli kurulum kodunu gir."}
        with self.lock:
            row = self._row_by_setup_code(want)
            if row is None:
                return "unknown_code", {
                    "message": "Bu kurulum kodu bulunamadı. Cihazının ekranındaki kodu kontrol et."
                }
            return None, {
                "status": "ready",
                "agent_id": row["agent_id"],
                "device_id": row.get("device_id"),
            }

    def setup_activate(self, code: str, raw_name: str, raw_pin: str) -> tuple[str | None, dict]:
        """4 haneli kurulum kodu + isim + kullanıcının seçtiği 4 haneli şifre ile hayatı başlatır."""
        want = own.normalize_setup_code(code)
        if len(want) != 4:
            return "invalid_code", {"message": "4 haneli kurulum kodunu gir."}
        pin_raw = (raw_pin or "").strip()
        pin = own.normalize_portal_pin(pin_raw)
        if len(pin) != 4 or pin != pin_raw:
            return "invalid_pin", {"message": "Şifre 4 rakamdan oluşmalı."}
        with self.lock:
            row = self._row_by_setup_code(want)
            if row is None:
                return "unknown_code", {
                    "message": "Bu kurulum kodu bulunamadı. Cihazının ekranındaki kodu kontrol et."
                }
            err, out = self._activate_slot_unlocked(row, raw_name, portal_pin=pin)
            if err is None:
                self._append_log(f"setup_activate {row['agent_id']}")
            return err, out

    def portal_login(self, user: str, pin: str) -> tuple[str | None, dict]:
        """Desp adı (Türkçe büyük/küçük duyarsız) veya eski portal_user + 4 haneli PIN ile giriş."""
        with self.lock:
            u_legacy = own.normalize_portal_user(user)
            u_name = own.normalize_login_key(user)
            p = own.normalize_portal_pin(pin)
            if (not u_legacy and not u_name) or len(p) < 4:
                return "invalid", {"message": "Desp adı ve 4 haneli şifre gerekli."}
            row = None
            for c in self.cast:
                if c.get("reborn_as"):
                    continue
                if u_legacy and own.normalize_portal_user(str(c.get("portal_user") or "")) == u_legacy:
                    row = c
                    break
            if row is None and u_name:
                for c in self.cast:
                    if c.get("reborn_as") or not own.is_living(c):
                        continue
                    if own.normalize_login_key(str(c.get("name") or "")) == u_name:
                        row = c
                        break
            if row is None:
                return "unknown", {"message": "İsim veya şifre hatalı."}
            have = own.normalize_portal_pin(str(row.get("portal_pin") or ""))
            if not have or not hmac.compare_digest(have, p):
                return "unknown", {"message": "İsim veya şifre hatalı."}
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
            err, out = self._activate_slot_unlocked(row, raw_name)
            if err is None:
                self._append_log(f"claim {row['agent_id']}")
            return err, out

    def bind_device(
        self,
        token: str,
        device_id: str,
        *,
        current_device_secret: str | None = None,
        pair_pin: str | None = None,
        auto_grow: bool = True,
        max_pending_slots: int = 30,
    ) -> tuple[str | None, dict]:
        """Cihaz bağla.

        - Açık token/PIN verilmişse mevcut sözleşme geçerlidir; mevcut bind üzerine yazmak
          için eski device_secret gerekir (viewer tek başına yetmez).
        - Token ve PIN boşsa (yeni sıfır-sürtünme cihaz kurulumu):
          1) admin tarafından bu device_id için işaretlenmiş pending_device_id slotu
          2) aynı device_id ile bağlı slot (yaşamıyorsa yeniden bağla; yaşıyorsa eski secret zorunlu)
          3) ilk boş ve rezervesiz slot
          4) boş slot yoksa auto_grow (max_pending_slots tavanı dahilinde yeni slot)
        """
        did = str(device_id or "").strip()
        if not did or len(did) > 64:
            return "invalid_device", {}
        with self.lock:
            raw = (pair_pin or token or "").strip()
            allow_rebind_without_secret = False
            # 0) Admin tarafından bu device_id için açıkça işaretlenen aktarım/yeniden bağlama:
            # Cihazın NVS'sinde kalmış bayat claim_token gelmiş olsa bile admin ataması önceliklidir.
            row = next(
                (
                    c for c in self.cast
                    if not c.get("reborn_as")
                    and (c.get("pending_device_id") or "").strip() == did
                ),
                None,
            )
            if row is not None:
                allow_rebind_without_secret = True
            elif not raw:
                # 2) Aynı device_id ile zaten bağlı slot
                row = next(
                    (
                        c for c in self.cast
                        if not c.get("reborn_as")
                        and (c.get("device_id") or "").strip() == did
                    ),
                    None,
                )
                if row is not None and not own.is_living(row):
                    allow_rebind_without_secret = True
                # 3) İlk boş ve rezervesiz slot
                if row is None:
                    row = next(
                        (
                            c for c in self.cast
                            if not c.get("reborn_as")
                            and not own.is_living(c)
                            and not (c.get("device_id") or "").strip()
                            and not c.get("reserved")
                        ),
                        None,
                    )
                # 4) Otomatik büyüme
                if row is None:
                    if not auto_grow:
                        return "unknown", {}
                    pending_count = sum(
                        1 for c in self.cast if not c.get("reborn_as") and not own.is_living(c)
                    )
                    if pending_count >= int(max_pending_slots):
                        return "pending_slots_full", {}
                    row = self._create_empty_slot_unlocked(reserved=False)
            elif own.looks_like_pair_pin(raw) or pair_pin:
                pin = own.normalize_portal_pin(pair_pin or raw)
                row = self._row_by_portal_pin(pin)
                if row is None:
                    return "unknown", {}
            else:
                via_viewer_row = self._row_by_token("viewer_token", token)
                via_claim_row = None if via_viewer_row is not None else self._row_by_token("claim_token", token)
                row = via_viewer_row or via_claim_row
                via_claim = via_claim_row is not None
                if row is None:
                    return "unknown", {}
                # Hayat başladıktan sonra claim token ile bind yok (sızıntı kapatma)
                if via_claim and own.is_living(row):
                    return "use_viewer", {}

            existing_id = (row.get("device_id") or "").strip()
            existing_secret = (row.get("device_secret") or "").strip()
            if existing_id and existing_secret and not allow_rebind_without_secret:
                # Yeniden bind: eski sır zorunlu (izleme linki sahiplik çalmaz)
                given = (current_device_secret or "").strip()
                if not given or not hmac.compare_digest(given, existing_secret):
                    return "device_secret_required", {}

            row["device_id"] = did
            row["device_secret"] = own.new_token(24)
            row["pending_device_id"] = None
            setup_code = None
            if not own.is_living(row):
                existing_code = own.normalize_setup_code(str(row.get("setup_code") or ""))
                if len(existing_code) == 4:
                    setup_code = existing_code
                else:
                    setup_code = own.new_setup_code(self._used_setup_codes())
                    row["setup_code"] = setup_code
            self._save_cast()
            self._append_log(f"device_bind {row['agent_id']}")
            out = {
                "agent_id": row["agent_id"],
                "device_secret": row["device_secret"],
                "life_started": bool(row.get("life_started")),
            }
            if setup_code:
                out["setup_code"] = setup_code
            return None, out

    def _hand_over(self, old: dict, new: dict) -> dict:
        """Rebirth: kullanıcının verdiği isim ve tüm anahtarlar halefe geçer, eski satırda null."""
        out = dict(new)
        out["name"] = old.get("name") or new.get("name", "")
        out["life_started"] = True
        out["predecessor"] = old["agent_id"]
        if old.get("claimed_at"):
            out["claimed_at"] = old["claimed_at"]
        for k in ("claim_token", "viewer_token", "device_id", "device_secret", "pending_device_id"):
            out[k] = old.get(k)
            old[k] = None
        out["setup_code"] = None
        old["setup_code"] = None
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

    def start_background(self, poll_seconds: float = 5.0) -> None:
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
            "game_day": self.current_day or self.play_clock().date().isoformat(),
            "game_minute": self.play_minute(),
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

    # ---- Admin Panel API yardımcıları ----

    def resolve_now_doing(self, aid: str, minute: int | None = None) -> dict | None:
        """Şu an ne yapıyor (SSOT): hem /api/home hem /api/admin/overview aynı sonucu kullanır."""
        ag = self.world.get_agent(aid)
        if not ag.get("alive"):
            return None
        use_min = self.play_minute() if minute is None else int(minute)
        agenda = self.today_agenda(aid)
        if agenda is None:
            win = self.continuity_night(aid)
            if win is not None and self.continuity_asleep(aid, use_min):
                wake = int(win.get("wake") or 0)
                bedtime = int(win.get("bedtime") or 0)
                if use_min < wake:
                    s_min, e_min = 0, wake
                else:
                    s_min, e_min = bedtime, 1440
                return {
                    "intent": "sleep",
                    "ai": "none",
                    "atoms": ["uyu"],
                    "room": "Yatak",
                    "start_min": s_min,
                    "end_min": e_min,
                }
            room = ag.get("current_room") or "Salon"
            if win is not None and room == "Yatak":
                room = "Salon"
            return {
                "intent": "idle",
                "ai": "none",
                "atoms": [],
                "room": room,
            }

        import agenda_model as agm
        blocks = agenda.get("blocks") or []
        for b in blocks:
            start = int(b.get("start_min") or 0)
            dur = int(b.get("dur_min") or 0)
            end = start + dur
            in_block = (
                (start <= use_min < end)
                if end <= 1440
                else (use_min >= start or use_min < (end - 1440))
            )
            if in_block:
                place = outp.place_of_block(b) if outp.is_out_block(b) else None
                pres = agm.resolve_presence(agenda, use_min)
                return {
                    "intent": b.get("intent") or "",
                    "activity": b.get("activity") or agm.activity_of(b, self.catalog),
                    "block_id": b.get("block_id") or agm.block_id_for(
                        str(agenda.get("day") or ""), aid, start
                    ),
                    "ai": b.get("ai") or "none",
                    "atoms": list(b.get("atoms") or [])[:4],
                    "room": ws.room_for_block(b, self.catalog),
                    "place": place,
                    "presence": pres["presence"],
                    "away_place": pres["away_place"],
                    "start_min": start,
                    "end_min": min(1440, start + dur),
                    "note": str(b.get("note") or "").strip()[:140],
                }

        if slm.is_life_agenda(agenda):
            run = slm.life_run_at(agenda, use_min)
            if run is None:
                return None
            return {
                "intent": "sleep", "activity": "sleep", "ai": "none", "atoms": ["uyu"],
                "room": "Yatak", "presence": "home", "away_place": None,
                "start_min": int(run["start"]),
                "end_min": int(run["end"]) if run["closed"] else 1440,
            }
        win = slm.sleep_window(agenda)
        if win is not None and slm.in_night_window(use_min, win):
            bedtime = int(win.get("bedtime") or 0)
            wake = int(win.get("wake") or 480)
            sb = next((b for b in reversed(blocks) if slm.is_sleep_block(b)), None)
            if use_min >= bedtime:
                s_min, e_min = bedtime, 1440
            else:
                s_min, e_min = 0, wake
            out = {
                "intent": "sleep",
                "activity": "sleep",
                "ai": "none",
                "atoms": ["uyu"],
                "room": "Yatak",
                "presence": "home",
                "away_place": None,
                "start_min": s_min,
                "end_min": e_min,
            }
            if sb is not None and use_min >= bedtime:
                out["block_id"] = sb.get("block_id") or agm.block_id_for(
                    str(agenda.get("day") or ""), aid, bedtime
                )
                note = str(sb.get("note") or "").strip()[:140]
                if note:
                    out["note"] = note
            return out
        return None

    def _admin_now_doing(self, aid: str, ag: dict) -> dict | None:
        if not ag.get("alive"):
            return None
        nd = self.resolve_now_doing(aid)
        if nd is not None:
            return nd
        return {"intent": "idle", "room": ag.get("current_room") or "Salon", "atoms": []}

    def _admin_slot_row(self, c: dict, now: datetime) -> dict:
        aid = c["agent_id"]
        living = own.is_living(c)
        reborn = bool(c.get("reborn_as"))
        hb = self.device_heartbeats.get(aid) or {}
        dev_online = self._device_fresh(aid, now)
        base = {
            "agent_id": aid,
            "name": c.get("name") or "",
            "life_started": bool(c.get("life_started")),
            "alive": False,
            "status": "empty",
            "claimed_at": c.get("claimed_at"),
            "predecessor": c.get("predecessor"),
            "reborn_as": c.get("reborn_as"),
            "reserved": bool(c.get("reserved")),
            "portal_user": c.get("portal_user") or "",
            "portal_pin": c.get("portal_pin") or "",
            "setup_code": None if (living or reborn) else c.get("setup_code"),
            "pending_device_id": c.get("pending_device_id"),
            "device_id": c.get("device_id"),
            "device_online": dev_online,
            "device_last_seen": hb.get("last_seen_iso"),
            "device_room": hb.get("room"),
            "device_pose": hb.get("pose"),
            "device_fw": hb.get("fw") or None,
            "viewer_token": c.get("viewer_token") if living else None,
            "view_path": (
                f"/web/app.html?view={c['viewer_token']}"
                if c.get("viewer_token") and living else None
            ),
            "claim_path": (
                f"/web/app.html?claim={c['claim_token']}"
                if c.get("claim_token") and not living and not reborn else None
            ),
        }
        if reborn:
            base["status"] = "reborn"
            return base
        if not living:
            base["status"] = "pending_setup" if (c.get("device_id") or c.get("setup_code")) else "empty"
            return base
        ag = self.world.get_agent(aid)
        alive = bool(ag.get("alive", True))
        needs = dict(ag.get("needs") or {})
        bad_th = int(ws.NEED_BANDS["bad"])
        warn_th = int(ws.NEED_BANDS["warn"])
        crit = []
        for key, label in ws.NEED_ALERT_LABELS:
            v = int(needs.get(key) or 0)
            if v < bad_th:
                crit.append({"key": key, "label": label, "value": v, "level": "bad"})
            elif v < warn_th:
                crit.append({"key": key, "label": label, "value": v, "level": "warn"})
        alerts_count = len(ws.agent_alerts(ag))
        career = ag.get("career") or {}
        base.update({
            "alive": alive,
            "status": "active" if alive else "dead",
            "archetype": c.get("archetype") or "",
            "age": ag.get("age"),
            "life_stage": ag.get("life_stage"),
            "retired": bool(ag.get("retired")),
            "career_title": career.get("title") or "",
            "current_room": ag.get("current_room") or "",
            "presence": ag.get("presence") or "home",
            "away_place": ag.get("away_place"),
            "now_doing": self._admin_now_doing(aid, ag),
            "health": ag.get("health"),
            "mood": ag.get("mood"),
            "vitality": ag.get("vitality"),
            "illness": ag.get("illness"),
            "depression": ag.get("depression"),
            "depression_stage": ag.get("depression_stage"),
            "money": ag.get("money"),
            "debt": ag.get("debt"),
            "invested": ag.get("invested"),
            "rent_due_in_days": ag.get("rent_due_in_days"),
            "needs": needs,
            "critical_needs": crit,
            "alerts_count": alerts_count,
            "death_cause": ag.get("death_cause"),
            "death_room": ag.get("death_room"),
        })
        return base

    def admin_overview(self, public_host: str = "") -> dict:
        now = datetime.now()
        with self.lock:
            slots = [self._admin_slot_row(c, now) for c in self.cast]
            active_slots = [s for s in slots if s["status"] != "reborn"]
            summary = {
                "total_slots": len(active_slots),
                "living_count": sum(1 for s in active_slots if s["life_started"]),
                "alive_count": sum(1 for s in active_slots if s["status"] == "active"),
                "dead_count": sum(1 for s in active_slots if s["status"] == "dead"),
                "pending_count": sum(1 for s in active_slots if s["status"] == "pending_setup"),
                "empty_count": sum(1 for s in active_slots if s["status"] == "empty"),
                "online_devices": sum(1 for s in active_slots if s["device_online"]),
                "bound_devices": sum(1 for s in active_slots if s.get("device_id")),
            }
            return {
                "health": self.health_snapshot(),
                "budget": self.budget.snapshot(),
                "public_host": public_host,
                "summary": summary,
                "slots": slots,
                "invites": [dict(i) for i in reversed(self.invites)],
            }

    def admin_create_slot(
        self,
        *,
        portal_user: str | None = None,
        portal_pin: str | None = None,
        reserved: bool | None = None,
    ) -> tuple[str | None, dict]:
        pu_raw = (portal_user or "").strip()
        pp_raw = (portal_pin or "").strip()
        pu = own.normalize_portal_user(pu_raw) if pu_raw else None
        pp = None
        if pp_raw:
            pp_norm = own.normalize_portal_pin(pp_raw)
            if len(pp_norm) != 4 or pp_norm != pp_raw:
                return "invalid_pin", {"message": "PIN 4 rakamdan oluşmalı."}
            pp = pp_norm
        with self.lock:
            if pu:
                for c in self.cast:
                    if not c.get("reborn_as") and own.normalize_portal_user(str(c.get("portal_user") or "")) == pu:
                        return "user_taken", {"message": "Bu kullanıcı adı zaten kullanılıyor."}
            is_reserved = bool(reserved) if reserved is not None else bool(pu or pp)
            slot = self._create_empty_slot_unlocked(
                portal_user=pu,
                portal_pin=pp,
                reserved=is_reserved,
            )
            self._save_cast()
            self._append_log(f"admin_create_slot {slot['agent_id']}")
            return None, self._admin_slot_row(slot, datetime.now())

    def admin_update_credentials(
        self,
        agent_id: str,
        *,
        portal_user: str | None = None,
        portal_pin: str | None = None,
        regenerate_pin: bool = False,
    ) -> tuple[str | None, dict]:
        with self.lock:
            row = self.by_id.get(agent_id)
            if row is None:
                return "not_found", {"message": "Slot bulunamadı."}
            if row.get("reborn_as"):
                return "reborn_slot", {"message": "Bu kayıt eski hayata ait; güncel slotta işlem yapın."}
            if portal_user is not None and str(portal_user).strip():
                pu = own.normalize_portal_user(str(portal_user))
                if not pu or len(pu) > 32:
                    return "invalid_user", {"message": "Geçerli bir kullanıcı adı girin."}
                for c in self.cast:
                    if c is row or c.get("reborn_as"):
                        continue
                    if own.normalize_portal_user(str(c.get("portal_user") or "")) == pu:
                        return "user_taken", {"message": "Bu kullanıcı adı başka bir kullanıcıda kayıtlı."}
                row["portal_user"] = pu
            if regenerate_pin:
                row["portal_pin"] = own.new_portal_pin()
            elif portal_pin is not None and str(portal_pin).strip():
                raw = str(portal_pin).strip()
                norm = own.normalize_portal_pin(raw)
                if len(norm) != 4 or norm != raw:
                    return "invalid_pin", {"message": "PIN 4 rakamdan oluşmalı."}
                row["portal_pin"] = norm
            self._save_cast()
            self._append_log(f"admin_update_credentials {agent_id}")
            return None, self._admin_slot_row(row, datetime.now())

    def admin_unbind_device(self, agent_id: str) -> tuple[str | None, dict]:
        with self.lock:
            row = self.by_id.get(agent_id)
            if row is None:
                return "not_found", {"message": "Slot bulunamadı."}
            row["device_id"] = None
            row["device_secret"] = None
            row["pending_device_id"] = None
            if not own.is_living(row):
                row["setup_code"] = None
            self.device_heartbeats.pop(agent_id, None)
            self._save_cast()
            self._append_log(f"admin_unbind_device {agent_id}")
            return None, self._admin_slot_row(row, datetime.now())

    def admin_assign_device(self, agent_id: str, device_id: str) -> tuple[str | None, dict]:
        did = str(device_id or "").strip()
        if not did or len(did) > 64:
            return "invalid_device", {"message": "Geçerli bir cihaz kimliği girin."}
        with self.lock:
            row = self.by_id.get(agent_id)
            if row is None:
                return "not_found", {"message": "Slot bulunamadı."}
            if row.get("reborn_as"):
                return "reborn_slot", {"message": "Bu kayıt eski hayata ait."}
            # Başka bir yaşayan karakterde kullanılan cihazı çalma
            for other in self.cast:
                if other is row or other.get("reborn_as"):
                    continue
                if (other.get("device_id") or "").strip() == did:
                    if own.is_living(other):
                        return "device_in_use", {
                            "message": f"Bu cihaz şu an {other.get('name') or other['agent_id']} karakterine bağlı. Önce bağlantısını kaldırın."
                        }
                    # Yaşamayan geçici slottan temizce çöz
                    other["device_id"] = None
                    other["device_secret"] = None
                    other["setup_code"] = None
                    self.device_heartbeats.pop(other["agent_id"], None)
                if (other.get("pending_device_id") or "").strip() == did:
                    other["pending_device_id"] = None
            row["pending_device_id"] = did
            row["device_secret"] = None
            self.device_heartbeats.pop(agent_id, None)
            self._save_cast()
            self._append_log(f"admin_assign_device {agent_id} <- {did}")
            return None, self._admin_slot_row(row, datetime.now())

    def admin_rotate_viewer(self, agent_id: str) -> tuple[str | None, dict]:
        with self.lock:
            row = self.by_id.get(agent_id)
            if row is None:
                return "not_found", {"message": "Slot bulunamadı."}
            if not own.is_living(row):
                return "pending_name", {"message": "Henüz yaşamı başlamamış slotun izleme bağlantısı yok."}
            row["viewer_token"] = own.new_token()
            self._save_cast()
            self._append_log(f"admin_rotate_viewer {agent_id}")
            return None, self._admin_slot_row(row, datetime.now())

    def admin_delete_slot(self, agent_id: str) -> tuple[str | None, dict]:
        with self.lock:
            row = self.by_id.get(agent_id)
            if row is None:
                return "not_found", {"message": "Slot bulunamadı."}
            if row.get("life_started") or row.get("reborn_as") or row.get("predecessor"):
                return "cannot_delete_living", {
                    "message": "Hayatı başlamış veya yaşamış bir karakter silinemez."
                }
            self.cast = [c for c in self.cast if c.get("agent_id") != agent_id]
            self.by_id.pop(agent_id, None)
            self.device_heartbeats.pop(agent_id, None)
            self._save_cast()
            self._append_log(f"admin_delete_slot {agent_id}")
            return None, {"deleted": True, "agent_id": agent_id}
