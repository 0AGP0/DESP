#!/usr/bin/env python3
"""DESP Hub Sunucusu + Salt-Okunur Web Takip Yüzeyi (M12, K2, K5, K9, K11, K12, L8).

Sıfır dış bağımlılık (Python stdlib ThreadingHTTPServer).
Sahiplenme (§10.7 — tek seferlik kurulum istisnası):
  GET  /api/claim/<claim_token>          → {status: pending_name|active|unknown}
  POST /api/claim/<claim_token> {name}   → isim kapısı; kişilik doğar, viewer_token döner
  POST /api/device/bind {claim_token|viewer_token, device_id} → device_secret
  GET  /api/admin/claims                 → (admin) slot claim + portal kullanıcı/PIN
  POST /api/portal/login {user, pin}     → izleme veya isim kapısı (önceden tanımlı hesap)
Cihaz API (device_secret tanımlıysa X-Device-Secret / ?device_secret= / JSON zorunlu):
  GET  /api/device/<agent_id>/sync       → plan + oturum zaman çizelgesi (metin YOK, §11.1)
  POST /api/device/<agent_id>/heartbeat  → oda/poz (needs yok; K12 hub SSOT)
Web Read-Only API (K2, K9 — oyun komutu YOK; Desp bağlama izleme bağlamı):
  GET  /api/health
  GET  /api/agents                       → herkese özet; kendi Desp'in / admin için tam satır
  GET  /api/agents/<agent_id>            → (izleyici: yalnız kendi) detail + feed_posts
  GET  /api/home[?agent=]                → (izleyici: yalnız kendi) kişisel Ev özeti
  GET  /api/feed                         → ortak Akış
  GET  /api/threads[?agent=]             → (izleyici: yalnız kendi) kişisel DM
  GET  /api/memorials
  GET  /api/budget
  GET  /api/world                        → takvim + haber + piyasa (L6)
  GET  /  /web/*                         → web takip UI (§10.8; canlı: /web/app.html)

Erişim: ?view=<viewer_token> veya Bearer <viewer_token> → yalnız o Desp.
Admin: DESP_HUB_TOKEN veya --token → Bearer / ?token= (tüm Desp'ler).
Kişisel bağlantı ve admin yoksa home/threads/detay 401.

Çalıştırma:
  python3 hub/server.py --host 0.0.0.0 --port 8765 --data-root ./state
  python3 hub/server.py --offline --port 8765
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import signal
import sys
import threading
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))
DIRECTOR_DIR = ROOT / "tools" / "director"
if str(DIRECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(DIRECTOR_DIR))

import live_scheduler as ls  # noqa: E402
import liveness as lv  # noqa: E402
import sleep_model as slm  # noqa: E402
import memory_model as memm  # noqa: E402
import messaging as msg  # noqa: E402
import ownership as own  # noqa: E402
import personality as pers  # noqa: E402
import rate_limit as rlim  # noqa: E402
import social_state as ss  # noqa: E402
import world_sim as ws  # noqa: E402
import out_places as outp  # noqa: E402


WEB_DIR = HUB_DIR / "web"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def make_handler(
    scheduler: ls.LiveScheduler,
    hub_token: str | None = None,
    *,
    public_host: str | None = None,
    provision_key: str | None = None,
    trust_proxy: bool | None = None,
    max_pending_slots: int | None = None,
):
    open_mode = not hub_token and scheduler.cast_path is not None
    resolved_public_host = (
        public_host if public_host is not None else os.environ.get("DESP_PUBLIC_HOST", "")
    ).strip()
    resolved_provision_key = (
        provision_key if provision_key is not None else os.environ.get("DESP_PROVISION_KEY", "")
    ).strip() or None
    if trust_proxy is None:
        resolved_trust_proxy = os.environ.get("DESP_TRUST_PROXY", "").strip().lower() in ("1", "true", "yes")
    else:
        resolved_trust_proxy = bool(trust_proxy)
    resolved_max_pending = (
        int(max_pending_slots)
        if max_pending_slots is not None
        else int(os.environ.get("DESP_MAX_PENDING_SLOTS", "30") or "30")
    )

    class DespHandler(BaseHTTPRequestHandler):
        def setup(self) -> None:
            super().setup()
            self.connection.settimeout(15.0)

        def log_message(self, fmt, *args):
            return  # temiz stdout

        def _send_sec_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")

        def _send_json(self, obj: dict, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self._send_sec_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, raw: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self._send_sec_headers()
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, path: Path) -> None:
            if not path.is_file():
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return
            # path traversal koruması
            try:
                path.resolve().relative_to(WEB_DIR.resolve())
            except ValueError:
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return
            ctype = MIME.get(path.suffix.lower(), "application/octet-stream")
            self._send_bytes(path.read_bytes(), ctype)

        def _bearer(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                return auth[7:].strip() or None
            return None

        def _is_admin(self) -> bool:
            if not hub_token:
                return False
            b = self._bearer()
            if b and hmac.compare_digest(b, hub_token):
                return True
            qs = parse_qs(urlparse(self.path).query)
            q = (qs.get("token") or [None])[0]
            return bool(q and hmac.compare_digest(q, hub_token))

        def _access(self) -> tuple[str, dict | None]:
            """('admin' | 'viewer' | 'bad_view' | 'anon', izleyici satırı).

            Fixture/test hub'ı (cast_path verilmiş, token yok) eski açık davranışı korur;
            ürün hub'ında anonim istek kişisel veriye erişemez.
            """
            if self._is_admin():
                return "admin", None
            qs = parse_qs(urlparse(self.path).query)
            view = (qs.get("view") or [None])[0]
            if not view:
                b = self._bearer()
                if b and b != hub_token:
                    view = b
            if view:
                with scheduler.lock:
                    row = scheduler.row_for_viewer(view)
                return ("viewer", row) if row is not None else ("bad_view", None)
            if open_mode:
                return "admin", None
            return "anon", None

        def _client_key(self) -> str:
            if resolved_trust_proxy:
                cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
                if cf_ip:
                    return cf_ip
                xff = (self.headers.get("X-Forwarded-For") or "").strip()
                if xff:
                    first = xff.split(",")[0].strip()
                    if first:
                        return first
            return self.client_address[0] if self.client_address else "unknown"

        def _read_json_body(self, max_bytes: int = 65536) -> dict | None:
            """Başarısızsa None. self._body_error = (kod, HTTPStatus) veya None (JSON bozuk)."""
            self._body_error = None
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                self._body_error = ("invalid_length", HTTPStatus.BAD_REQUEST)
                return None
            if length < 0 or length > max_bytes:
                self._body_error = ("body_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return None
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                return None
            return body if isinstance(body, dict) else None

        def _reject_bad_body(self) -> None:
            if self._body_error:
                err, st = self._body_error
                self._send_json({"error": err}, st)
            else:
                self._send_json({"error": "invalid_json"}, HTTPStatus.BAD_REQUEST)

        def _device_gate(self, aid: str, payload: dict | None = None) -> bool:
            """Cihaz: sır tanımlıysa zorunlu; tanımsız (eski fixture) ise eski davranış."""
            if aid not in scheduler.by_id:
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return False
            qs = parse_qs(urlparse(self.path).query)
            given = (
                self.headers.get("X-Device-Secret")
                or (qs.get("device_secret") or [None])[0]
                or ((payload or {}).get("device_secret") if isinstance(payload, dict) else None)
            )
            with scheduler.lock:
                expected = scheduler.device_secret_for(aid)
                ok_secret = scheduler.check_device_secret(aid, given)
                living = own.is_living(scheduler.by_id[aid])
                claimed = bool((scheduler.chain_tail(aid) or {}).get("claimed_at"))
            if expected:
                if ok_secret:
                    return True
                self._send_json({"error": "device_secret_required"}, HTTPStatus.FORBIDDEN)
                return False
            # Sahiplenilmiş Desp bağlanmadan senkron vermez; yalnız eski fixture satırı sırsız çalışır.
            if not living or claimed:
                self._send_json({"error": "device_not_bound"}, HTTPStatus.FORBIDDEN)
                return False
            if hub_token and not self._is_admin():
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return False
            return True

        def _public_agent(self, c: dict) -> dict:
            living = own.is_living(c)
            return {
                "agent_id": c["agent_id"],
                "name": c.get("name", "") if living else "",
                "life_started": bool(c.get("life_started")),
                "alive": bool(living and scheduler.world.get_agent(c["agent_id"])["alive"]),
            }

        def _personal_target(self, access: str, me: dict | None, requested: str | None) -> str | None:
            """Kişisel uç nokta hedefi; yanıt gönderildiyse None."""
            if access in ("anon", "bad_view"):
                self._send_json({"error": "personal_link_required"}, HTTPStatus.UNAUTHORIZED)
                return None
            if access == "viewer":
                if requested and requested != me["agent_id"]:
                    self._send_json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
                    return None
                return me["agent_id"]
            if not requested or requested not in scheduler.by_id:
                self._send_json({"error": "agent_required"}, HTTPStatus.BAD_REQUEST)
                return None
            if not own.is_living(scheduler.by_id[requested]):
                self._send_json({"error": "pending_name"}, HTTPStatus.CONFLICT)
                return None
            return requested

        def _live_now(self) -> tuple:
            """K11: (oyun günü, oyun dakikası). Bundan ilerisi web'e sızmaz."""
            day = scheduler.current_day or datetime.now().date().isoformat()
            return day, int(scheduler.current_minute or 0)

        def _visible_episodes(self, agent_id: str) -> list[dict]:
            """K11: şimdiden ilerideki (ör. start_day'de yazılmış surf) episode'lar görünmez."""
            day, now_min = self._live_now()
            return lv.filter_episodes(scheduler.social.get_agent(agent_id).get("episodes", []), day, now_min)

        def _web_sleep_payload(
            self, ag: dict, agenda: dict | None, live_day: str, live_min: int
        ) -> dict | None:
            """Uyku özeti sonuçtur: gece penceresinde / uyanmadan web'e çıkmaz."""
            last_sleep = ag.get("last_sleep")
            win = slm.sleep_window(agenda) if agenda else None
            asleep_now = bool(win is not None and slm.in_night_window(int(live_min), win))
            if not asleep_now and agenda is None:
                asleep_now = scheduler.continuity_asleep(ag.get("agent_id") or "", int(live_min))
            if asleep_now:
                return None
            if isinstance(last_sleep, dict) and last_sleep:
                return {
                    "efficiency": float(last_sleep.get("efficiency") or 0),
                    "debt": int(ag.get("sleep_debt_min") or last_sleep.get("debt_after") or 0),
                    "collapse": bool(ag.get("collapse_day")),
                    "asleep": int(last_sleep.get("asleep") or 0),
                    "day": last_sleep.get("day"),
                }
            if int(ag.get("sleep_debt_min") or 0) or ag.get("collapse_day"):
                return {
                    "efficiency": None,
                    "debt": int(ag.get("sleep_debt_min") or 0),
                    "collapse": bool(ag.get("collapse_day")),
                    "asleep": None,
                    "day": None,
                }
            return None

        def _agent_surf_packs(self, agent_id: str, days: set[str] | None = None) -> list[dict]:
            """Gezinme paketleri; başarısız üretimler (.pending.json) status:pending olarak dahil.

            Günlük geçmiş günleri de gösterir; o günlerin adımları da yükte olmalı.
            K11: bugün, başlangıç dakikası current_minute'ten ileri olanlar gizlenir.
            """
            live_day, now_min = self._live_now()
            want = set(days or ())
            want.add(live_day)
            packs = []
            for day in sorted(want):
                adir = scheduler.out_root / day / agent_id
                if not adir.exists():
                    continue
                for p in sorted(adir.glob("session_*.json")):
                    try:
                        obj = json.loads(p.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    start = lv.surf_start_minute(p.name, obj if isinstance(obj, dict) else None)
                    if day == live_day and start is not None and start > now_min:
                        continue
                    if p.name.endswith(".pending.json"):
                        done = p.with_name(p.name[: -len(".pending.json")] + ".json")
                        if done.exists() or not isinstance(obj, dict):
                            continue
                        packs.append({
                            "status": obj.get("status") or "pending",
                            "pending": True,
                            "kind": obj.get("kind", "surf"),
                            "ai": "surf",
                            "agent_id": obj.get("agent_id", agent_id),
                            "day": obj.get("day", day),
                            "block_start": obj.get("block_start"),
                            "start_min": start if start is not None else obj.get("block_start"),
                        })
                        continue
                    # Başlangıç dakikası: arayüzde oturumun saati (gelecekteki oturumlar zaten süzüldü)
                    packs.append({**obj, "day": obj.get("day") or day, "start_min": start})
            return packs

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = parse_qs(parsed.query)

            if path == "/":
                self._send_file(WEB_DIR / "index.html")
                return
            if path == "/admin":
                self._send_file(WEB_DIR / "admin.html")
                return
            if path == "/admin":
                self._send_file(WEB_DIR / "admin.html")
                return
            if path.startswith("/web/"):
                rel = path[len("/web/"):]
                target = (WEB_DIR / rel).resolve()
                if target.is_dir():
                    target = target / "index.html"
                self._send_file(target)
                return
            if path == "/web":
                self._send_file(WEB_DIR / "index.html")
                return

            if path.startswith("/api/claim/"):
                tok = path[len("/api/claim/"):]
                self._send_json(scheduler.claim_status(tok))
                return

            if path.startswith("/api/setup/"):
                if not rlim.SETUP_CODE.allow(f"setup:{self._client_key()}"):
                    self._send_json({"error": "rate_limited", "message": "Çok fazla deneme; biraz bekle."}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                code = path[len("/api/setup/"):]
                err, out = scheduler.setup_status(code)
                if err == "invalid_code":
                    self._send_json({"error": err, **out}, HTTPStatus.BAD_REQUEST)
                elif err:
                    self._send_json({"error": err, **out}, HTTPStatus.NOT_FOUND)
                else:
                    self._send_json(out)
                return

            if path.startswith("/api/device/") and path.endswith("/sync"):
                aid = path[len("/api/device/"):-len("/sync")]
                if not self._device_gate(aid):
                    return
                with scheduler.lock:
                    row = scheduler.by_id[aid]
                    living = own.is_living(row)
                    setup_code = None if living else scheduler.ensure_setup_code(row)
                if not living:
                    self._send_json({
                        "agent_id": aid,
                        "life_started": False,
                        "status": "pending_name",
                        "setup_code": setup_code,
                        "portal_host": resolved_public_host,
                    })
                    return
                self._send_json(scheduler.device_sync_payload(aid))
                return

            access, me = self._access()
            # Token'lı hub: anon/bad_view yok. Token'sız ürün: anon yalnız health
            # (open_mode fixture testleri admin'e yükselir).
            if access == "bad_view" or (access == "anon" and hub_token):
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return

            if path == "/api/health":
                with scheduler.lock:
                    self._send_json(scheduler.health_snapshot())
                return

            if access == "anon":
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return

            if path == "/api/admin/overview":
                if access != "admin":
                    self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                    return
                self._send_json(scheduler.admin_overview(public_host=resolved_public_host))
                return

            if path == "/api/admin/claims":
                if access != "admin":
                    self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                    return
                with scheduler.lock:
                    self._send_json({"claims": [
                        {
                            "agent_id": c["agent_id"],
                            "name": c.get("name") or "",
                            "status": "active" if own.is_living(c) else "pending_name",
                            "portal_user": c.get("portal_user") or "",
                            "portal_pin": c.get("portal_pin") or "",
                            "device_id": c.get("device_id"),
                            "claim_path": f"/web/app.html?claim={c['claim_token']}" if c.get("claim_token") else None,
                            "view_path": (
                                f"/web/app.html?view={c['viewer_token']}"
                                if c.get("viewer_token") and own.is_living(c) else None
                            ),
                        }
                        for c in scheduler.cast
                    ]})
                return

            if path == "/api/budget":
                self._send_json(scheduler.budget.snapshot())
                return

            if path == "/api/memorials":
                with scheduler.lock:
                    self._send_json({"memorials": list(scheduler.world.data.get("memorials", []))})
                return

            if path == "/api/world":
                # L6: takvim + haber akışı + piyasa (web Dünya sekmesi)
                with scheduler.lock:
                    import calendar_model as calm
                    day = scheduler.current_day or datetime.now().date().isoformat()
                    cal = calm.ensure_calendar(scheduler.world.data.get("calendar"))
                    eco = scheduler.world.data.get("economy") or {}
                    today_ctx = cal.get("today") or calm.day_context(day)
                    if not isinstance(today_ctx, dict):
                        today_ctx = calm.day_context(day)
                    if "weather" not in today_ctx:
                        today_ctx = dict(today_ctx)
                        today_ctx["weather"] = calm.weather_for_day(
                            day, today_ctx.get("season")
                        )
                    weekly = cal.get("weekly_event")
                    daily = cal.get("daily_bulletin")
                    self._send_json({
                        "day": day,
                        "calendar": today_ctx,
                        "weather": today_ctx.get("weather"),
                        "weekly_event": weekly,
                        "daily_bulletin": daily,
                        "active_event": weekly,  # alias
                        "news": list(cal.get("news") or [])[-20:],
                        "market": eco.get("market"),
                        "inflation_shock": cal.get("inflation_shock", 0),
                        "outage": bool(cal.get("outage")),
                    })
                return

            if path == "/api/agents":
                with scheduler.lock:
                    rows = []
                    for c in scheduler.cast:
                        aid = c["agent_id"]
                        full = own.is_living(c) and (
                            access == "admin" or (access == "viewer" and aid == me["agent_id"])
                        )
                        if not full:
                            rows.append(self._public_agent(c))
                            continue
                        ag = scheduler.world.get_agent(aid)
                        rows.append({
                            "self": access == "viewer",
                            "life_started": True,
                            "agent_id": aid,
                            "name": c.get("name", ""),
                            "archetype": c.get("archetype", ""),
                            "alive": ag["alive"],
                            "current_room": ag["current_room"],
                            "presence": ag.get("presence") or "home",
                            "away_place": ag.get("away_place"),
                            "death_room": ag["death_room"],
                            "death_cause": ag.get("death_cause"),
                            "money": ag["money"],
                            "debt": ag["debt"],
                            "invested": ag["invested"],
                            "rent_due_in_days": ag["rent_due_in_days"],
                            "health": ag["health"],
                            "illness": ag["illness"],
                            "mood": ag["mood"],
                            "depression": ag["depression"],
                            "depression_stage": ag["depression_stage"],
                            "vitality": ag["vitality"],
                            "age": ag.get("age"),
                            "life_stage": ag.get("life_stage"),
                            "retired": bool(ag.get("retired")),
                            "device_online": scheduler._device_fresh(aid, datetime.now()),
                        })
                    self._send_json({"agents": rows})
                return

            if path.startswith("/api/agents/"):
                aid = path.split("/api/agents/", 1)[1]
                if aid not in scheduler.by_id:
                    self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                    return
                if self._personal_target(access, me, aid) is None:
                    return
                with scheduler.lock:
                    c = scheduler.by_id[aid]
                    ag = scheduler.world.get_agent(aid)
                    bonds = []
                    for other in scheduler.living_cast():
                        oid = other["agent_id"]
                        if oid == aid:
                            continue
                        p = scheduler.social.get_pair(aid, oid)
                        bonds.append({
                            "peer": oid,
                            "peer_name": other.get("name", ""),
                            "bond": int(p["bond"]),
                            "stage": ss.bond_stage(int(p["bond"])),
                            "note": scheduler.social.get_bond_note(aid, oid),
                            "open_loops": scheduler.social.open_loop_topics(aid, oid),
                            "relationship_title": p.get("relationship_title"),
                            "conflict": bool(p.get("conflict") and not (p.get("conflict") or {}).get("resolved_day")),
                        })
                    norm_t = pers.normalize_traits(c.get("traits"))
                    ident = pers.identity_for_api(norm_t, ag.get("passions"))
                    self._send_json({
                        "agent_id": aid,
                        "name": c.get("name", ""),
                        "archetype": c.get("archetype", ""),
                        "blurb": c.get("blurb", ""),
                        "traits": norm_t,
                        "descriptors": ident["descriptors"],
                        "punch_line": ident["punch_line"],
                        "identity_paragraphs": ident["identity_paragraphs"],
                        "identity_spectrum": ident["identity_spectrum"],
                        "passions": ident["passions"],
                        "alive": ag["alive"],
                        "current_room": ag["current_room"],
                        "death_room": ag["death_room"],
                        "death_cause": ag.get("death_cause"),
                        "money": ag["money"],
                        "debt": ag["debt"],
                        "invested": ag["invested"],
                        "savings_goal": ag["savings_goal"],
                        "pet": ag.get("pet"),
                        "past_pets": ag.get("past_pets", []),
                        "gambling_stats": ag["gambling_stats"],
                        "rent_due_in_days": ag["rent_due_in_days"],
                        "rent_overdue_days": ag["rent_overdue_days"],
                        "health": ag["health"],
                        "illness": ag["illness"],
                        "mood": ag["mood"],
                        "depression": ag["depression"],
                        "depression_stage": ag["depression_stage"],
                        "age": ag.get("age"),
                        "life_stage": ag.get("life_stage"),
                        "retired": bool(ag.get("retired")),
                        "thoughts": ag["thoughts"],
                        "vitality": ag["vitality"],
                        "needs": ag["needs"],
                        "orders": ag["orders"],
                        "economy_log": ag.get("economy_log", [])[-15:],
                        "discovery": ag["discovery"],
                        "digest": scheduler.social.get_digest(aid, c.get("digest", "")),
                        "digest_day": scheduler.social.get_agent(aid).get("digest_day"),
                        "episodes": self._visible_episodes(aid)[-15:],
                        "memory": scheduler.social.memory_of(aid),
                        "memory_timeline": memm.timeline_for_web(
                            scheduler.social.memory_of(aid),
                            digest=scheduler.social.get_digest(aid, c.get("digest", "")),
                            digest_day=scheduler.social.get_agent(aid).get("digest_day"),
                            episodes=self._visible_episodes(aid),
                        ),
                        "wall_posts": scheduler.social.recent_wall_posts(aid, limit=5),
                        "feed_posts": scheduler.feed.posts_for_agent(aid, limit=24, now=self._live_now()),
                        "bonds": bonds,
                        "surf_packs": self._agent_surf_packs(
                            aid,
                            {str(e.get("day") or "") for e in self._visible_episodes(aid) if e.get("day")},
                        ),
                        "agenda": scheduler.today_agenda(aid),
                    })
                return

            if path == "/api/feed":
                with scheduler.lock:
                    limit = int((qs.get("limit") or ["40"])[0] or 40)
                    before = (qs.get("before") or [None])[0]
                    posts = scheduler.feed.list_posts(limit=limit, before=before, now=self._live_now())
                    self._send_json({"posts": posts})
                return

            if path == "/api/home":
                aid = self._personal_target(access, me, (qs.get("agent") or [None])[0])
                if aid is None:
                    return
                with scheduler.lock:
                    c = scheduler.by_id[aid]
                    ag = scheduler.world.get_agent(aid)
                    memorial = None
                    for m in scheduler.world.data.get("memorials", []):
                        if m.get("agent_id") == aid:
                            memorial = m
                    # Günlük sekmesi yaşam boyu olayları gösterir; son 300 görünür olay (yeni→eski)
                    visible_eps = self._visible_episodes(aid)
                    episodes = visible_eps[-300:]
                    minute = scheduler.current_minute or 0
                    live_day, live_min = self._live_now()
                    agenda = scheduler.today_agenda(aid) if ag.get("alive") else None
                    now_doing = None
                    if agenda is None and ag.get("alive"):
                        win = scheduler.continuity_night(aid)
                        use_min = int(live_min if live_day == (scheduler.current_day or live_day) else minute)
                        if win is not None and scheduler.continuity_asleep(aid, use_min):
                            now_doing = {
                                "intent": "sleep",
                                "ai": "none",
                                "atoms": ["uyu"],
                                "room": "Yatak",
                                "start_min": int(win.get("bedtime") or 0),
                                "end_min": int(win.get("wake") or 0),
                            }
                        else:
                            room = ag.get("current_room") or "Salon"
                            if win is not None and room == "Yatak":
                                room = "Salon"
                            now_doing = {
                                "intent": "dinlen",
                                "ai": "none",
                                "atoms": [],
                                "room": room,
                            }
                    elif agenda:
                        import agenda_model as agm
                        for b in agenda.get("blocks") or []:
                            start = int(b.get("start_min") or 0)
                            dur = int(b.get("dur_min") or 0)
                            end = start + dur
                            in_block = (
                                (start <= minute < end)
                                if end <= 1440
                                else (minute >= start or minute < (end - 1440))
                            )
                            if in_block:
                                place = outp.place_of_block(b) if outp.is_out_block(b) else None
                                pres = agm.resolve_presence(agenda, minute)
                                now_doing = {
                                    "intent": b.get("intent") or "",
                                    "activity": b.get("activity") or agm.activity_of(b, scheduler.catalog),
                                    "block_id": b.get("block_id") or agm.block_id_for(
                                        str(agenda.get("day") or ""), aid, start
                                    ),
                                    "ai": b.get("ai") or "none",
                                    "atoms": list(b.get("atoms") or [])[:4],
                                    "room": ws.room_for_block(b, scheduler.catalog),
                                    "place": place,
                                    "presence": pres["presence"],
                                    "away_place": pres["away_place"],
                                    "start_min": start,
                                    "end_min": start + dur,
                                    "note": str(b.get("note") or "").strip()[:140],
                                }
                                break
                    if now_doing is None and ag.get("alive"):
                        win = ls.slm.sleep_window(agenda) if agenda else None
                        if win is not None and ls.slm.in_night_window(minute, win):
                            now_doing = {
                                "intent": "sleep",
                                "ai": "none",
                                "atoms": ["uyu"],
                                "room": "Yatak",
                                "start_min": int(win.get("bedtime") or 0),
                                "end_min": int(win.get("wake") or 480),
                            }
                    alerts = []
                    needs = ag.get("needs") or {}
                    # watch SSOT — yüksek=iyi; mesane dahil
                    bad_th = int(ws.NEED_BANDS["bad"])
                    warn_th = int(ws.NEED_BANDS["warn"])
                    for key, label in ws.NEED_ALERT_LABELS:
                        v = int(needs.get(key) or 0)
                        if v < bad_th:
                            alerts.append({"level": "bad", "text": f"{label} kritik ({v})"})
                        elif v < warn_th:
                            alerts.append({"level": "warn", "text": f"{label} düşük ({v})"})
                    if int(ag.get("rent_due_in_days") or 99) <= 2:
                        alerts.append({"level": "warn", "text": f"Kira {ag.get('rent_due_in_days')} gün içinde"})
                    if int(ag.get("debt") or 0) > 0:
                        alerts.append({"level": "warn", "text": f"Borç {ag.get('debt')}"})
                    if int(ag.get("depression") or 0) >= 50:
                        alerts.append({"level": "bad", "text": "Ruh hali ağır"})
                    if not ag.get("alive"):
                        alerts = [{"level": "bad", "text": "Vefat etti"}]
                    # Kişisel portal: takip edilebilir tüm mekanikler (layout slotları)
                    bonds = []
                    for other in scheduler.living_cast():
                        oid = other["agent_id"]
                        if oid == aid:
                            continue
                        p = scheduler.social.get_pair(aid, oid)
                        bonds.append({
                            "peer": oid,
                            "peer_name": other.get("name", ""),
                            "bond": int(p["bond"]),
                            "stage": ss.bond_stage(int(p["bond"])),
                            "note": scheduler.social.get_bond_note(aid, oid),
                            "open_loops": scheduler.social.open_loop_topics(aid, oid),
                            "relationship_title": p.get("relationship_title"),
                            "conflict": bool(p.get("conflict") and not (p.get("conflict") or {}).get("resolved_day")),
                        })
                    bonds.sort(key=lambda x: -abs(int(x.get("bond") or 0)))
                    norm_t = pers.normalize_traits(c.get("traits"))
                    ident = pers.identity_for_api(norm_t, ag.get("passions"))
                    agenda_blocks = []
                    if agenda:
                        for b in (agenda.get("blocks") or [])[:32]:
                            agenda_blocks.append({
                                "intent": b.get("intent") or "",
                                "ai": b.get("ai") or "none",
                                "start_min": int(b.get("start_min") or 0),
                                "dur_min": int(b.get("dur_min") or 0),
                                "atoms": list(b.get("atoms") or [])[:6],
                            })
                    sleep_payload = self._web_sleep_payload(ag, agenda, live_day, live_min)
                    self._send_json({
                        "agent": {
                            "agent_id": aid,
                            "name": c.get("name", ""),
                            "alive": ag["alive"],
                            "current_room": ag["current_room"],
                            "presence": ag.get("presence") or "home",
                            "away_place": ag.get("away_place"),
                            "death_room": ag["death_room"],
                            "death_cause": ag.get("death_cause"),
                            "money": ag["money"],
                            "debt": ag["debt"],
                            "invested": ag["invested"],
                            "rent_due_in_days": ag["rent_due_in_days"],
                            "rent_overdue_days": ag.get("rent_overdue_days"),
                            "rent_amount": ag.get("rent_amount"),
                            "health": ag["health"],
                            "illness": ag["illness"],
                            "mood": ag["mood"],
                            "depression": ag["depression"],
                            "depression_stage": ag["depression_stage"],
                            "vitality": ag["vitality"],
                            "age": ag.get("age"),
                            "life_stage": ag.get("life_stage"),
                            "retired": bool(ag.get("retired")),
                            "life_satisfaction": ag.get("life_satisfaction"),
                            "device_online": scheduler._device_fresh(aid, datetime.now()),
                        },
                        "blurb": c.get("blurb", ""),
                        "archetype": c.get("archetype", ""),
                        "traits": norm_t,
                        "descriptors": ident["descriptors"],
                        "punch_line": ident["punch_line"],
                        "identity_paragraphs": ident["identity_paragraphs"],
                        "identity_spectrum": ident["identity_spectrum"],
                        "passions": ident["passions"],
                        "needs": ag["needs"],
                        "need_watch": dict(ws.NEED_BANDS),
                        "now_doing": now_doing,
                        "alerts": alerts[:8],
                        "orders": ag["orders"],
                        "food_stock": list(ag.get("food_stock") or []),
                        "media": ag.get("media"),
                        # İzleyici: komşularda meslek/hedef/oda yok (yalnız isim + alive)
                        "neighbors": [
                            (
                                {
                                    "agent_id": oc["agent_id"],
                                    "name": oc.get("name", ""),
                                    "alive": bool(scheduler.world.get_agent(oc["agent_id"]).get("alive", True)),
                                }
                                if access == "viewer"
                                else {
                                    "agent_id": oc["agent_id"],
                                    "name": oc.get("name", ""),
                                    "alive": bool(scheduler.world.get_agent(oc["agent_id"]).get("alive", True)),
                                    "career_title": (scheduler.world.get_agent(oc["agent_id"]).get("career") or {}).get("title") or "",
                                    "career_tier": (scheduler.world.get_agent(oc["agent_id"]).get("career") or {}).get("tier") or 0,
                                    "goal_title": (scheduler.world.get_agent(oc["agent_id"]).get("life_goal") or {}).get("title") or "",
                                    "room": scheduler.world.get_agent(oc["agent_id"]).get("current_room") or "",
                                }
                            )
                            for oc in scheduler.cast
                            if oc.get("agent_id") != aid and oc.get("life_started")
                        ],
                        "economy_log": list(ag.get("economy_log") or [])[-12:],
                        "gambling_stats": ag.get("gambling_stats") or {},
                        "thoughts": list(ag.get("thoughts") or [])[-8:][::-1],  # en yeniler önce
                        "discovery": ag.get("discovery"),
                        "career": ag.get("career"),
                        "last_work": ag.get("last_work_summary"),
                        "life_goal": ag.get("life_goal"),
                        "completed_goals": list(ag.get("completed_goals") or [])[-5:],
                        "digest": scheduler.social.get_digest(aid, c.get("digest", "")),
                        "digest_day": scheduler.social.get_agent(aid).get("digest_day"),
                        "sleep": sleep_payload,
                        "life_log": list(reversed(episodes)),
                        "memory_timeline": memm.timeline_for_web(
                            scheduler.social.memory_of(aid),
                            episodes=visible_eps,
                        ),
                        "needs_trend": scheduler.world.needs_delta(
                            aid, live_day, live_min, 60, agenda=agenda
                        ),
                        "surf_packs": self._agent_surf_packs(
                            aid,
                            {str(e.get("day") or "") for e in episodes if e.get("day")},
                        ),
                        "wall_posts": scheduler.social.recent_wall_posts(aid, limit=8),
                        "agenda_blocks": agenda_blocks,
                        "bonds": bonds,
                        "memorial": memorial,
                        "pet": ag.get("pet"),
                        "past_pets": list(ag.get("past_pets") or [])[-5:],
                        "savings_goal": ag.get("savings_goal"),
                    })
                return

            if path == "/api/threads":
                filter_agent = (qs.get("agent") or [None])[0]
                if access in ("anon", "bad_view"):
                    self._send_json({"error": "personal_link_required"}, HTTPStatus.UNAUTHORIZED)
                    return
                if access == "viewer":
                    if filter_agent and filter_agent != me["agent_id"]:
                        self._send_json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
                        return
                    filter_agent = me["agent_id"]
                with scheduler.lock:
                    threads = []
                    if scheduler.threads_root.exists():
                        for p in sorted(scheduler.threads_root.glob("*.json")):
                            try:
                                data = json.loads(p.read_text(encoding="utf-8"))
                            except Exception:
                                continue
                            pair = data.get("pair", [])
                            if filter_agent and filter_agent not in pair:
                                continue
                            if len(pair) == 2:
                                b = scheduler.social.bond_of(pair[0], pair[1])
                                st = ss.bond_stage(b)
                            else:
                                b, st = 0, "stranger"
                            threads.append({
                                "pair": pair,
                                "bond": b,
                                "stage": st,
                                "messages": data.get("messages", []),
                            })
                    self._send_json({"threads": threads})
                return

            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")

            if path == "/api/portal/login":
                if not rlim.CLAIM_BIND.allow(f"portal:{self._client_key()}"):
                    self._send_json({"error": "rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                body = self._read_json_body()
                if body is None:
                    self._reject_bad_body()
                    return
                err, out = scheduler.portal_login(
                    str(body.get("user") or body.get("username") or ""),
                    str(body.get("pin") or body.get("password") or ""),
                )
                if err == "invalid":
                    self._send_json({"error": err, **out}, HTTPStatus.BAD_REQUEST)
                elif err:
                    self._send_json({"error": err, **out}, HTTPStatus.UNAUTHORIZED)
                else:
                    self._send_json(out)
                return

            if path.startswith("/api/claim/"):
                if not rlim.CLAIM_BIND.allow(f"claim:{self._client_key()}"):
                    self._send_json({"error": "rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                tok = path[len("/api/claim/"):]
                body = self._read_json_body()
                if body is None:
                    self._reject_bad_body()
                    return
                err, out = scheduler.claim(tok, str(body.get("name") or ""))
                status = {
                    None: HTTPStatus.OK,
                    "unknown": HTTPStatus.NOT_FOUND,
                    "already_claimed": HTTPStatus.CONFLICT,
                    "name_taken": HTTPStatus.CONFLICT,
                    "invalid_name": HTTPStatus.BAD_REQUEST,
                }[err]
                self._send_json(out if err is None else {"error": err, **out}, status)
                return

            if path.startswith("/api/setup/"):
                if not rlim.SETUP_CODE.allow(f"setup:{self._client_key()}"):
                    self._send_json({"error": "rate_limited", "message": "Çok fazla deneme; biraz bekle."}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                code = path[len("/api/setup/"):]
                body = self._read_json_body()
                if body is None:
                    self._reject_bad_body()
                    return
                err, out = scheduler.setup_activate(
                    code,
                    str(body.get("name") or ""),
                    str(body.get("pin") or ""),
                )
                status = {
                    None: HTTPStatus.OK,
                    "invalid_code": HTTPStatus.BAD_REQUEST,
                    "invalid_pin": HTTPStatus.BAD_REQUEST,
                    "invalid_name": HTTPStatus.BAD_REQUEST,
                    "unknown_code": HTTPStatus.NOT_FOUND,
                    "already_claimed": HTTPStatus.CONFLICT,
                    "name_taken": HTTPStatus.CONFLICT,
                }.get(err, HTTPStatus.BAD_REQUEST)
                self._send_json(out if err is None else {"error": err, **out}, status)
                return

            if path == "/api/device/bind":
                if not rlim.CLAIM_BIND.allow(f"bind:{self._client_key()}"):
                    self._send_json({"error": "rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                body = self._read_json_body()
                if body is None:
                    self._reject_bad_body()
                    return
                tok = str(body.get("claim_token") or body.get("viewer_token") or "").strip()
                pair_pin = str(body.get("pair_pin") or body.get("portal_pin") or "").strip()
                # SoftAP "eşleştirme kodu" alanına PIN yazılır → claim_token olarak da gelebilir
                if not pair_pin and tok and own.looks_like_pair_pin(tok):
                    pair_pin = tok
                    tok = ""
                if not tok and not pair_pin and resolved_provision_key:
                    given_pk = (self.headers.get("X-Provision-Key") or "").strip()
                    if not given_pk or not hmac.compare_digest(given_pk, resolved_provision_key):
                        self._send_json({"error": "provision_key_required"}, HTTPStatus.FORBIDDEN)
                        return
                bind_qs = parse_qs(parsed.query)
                cur_secret = (
                    body.get("device_secret")
                    or body.get("current_device_secret")
                    or (bind_qs.get("device_secret") or [None])[0]
                )
                err, out = scheduler.bind_device(
                    tok,
                    str(body.get("device_id") or ""),
                    current_device_secret=str(cur_secret) if cur_secret else None,
                    pair_pin=pair_pin or None,
                    auto_grow=True,
                    max_pending_slots=resolved_max_pending,
                )
                if err == "unknown":
                    self._send_json({"error": "unknown_token"}, HTTPStatus.NOT_FOUND)
                elif err == "pending_slots_full":
                    self._send_json({"error": "pending_slots_full"}, HTTPStatus.TOO_MANY_REQUESTS)
                elif err == "use_viewer":
                    self._send_json(
                        {"error": "use_viewer", "message": "Hayat başladı; izleme kodu ile bağlan."},
                        HTTPStatus.FORBIDDEN,
                    )
                elif err == "device_secret_required":
                    self._send_json(
                        {
                            "error": "device_secret_required",
                            "message": "Cihaz zaten bağlı; yeniden bağlamak için mevcut device_secret gerekli.",
                        },
                        HTTPStatus.FORBIDDEN,
                    )
                elif err:
                    self._send_json({"error": err}, HTTPStatus.BAD_REQUEST)
                else:
                    self._send_json({**out, "portal_host": resolved_public_host})
                return

            if path.startswith("/api/device/") and path.endswith("/heartbeat"):
                aid = path[len("/api/device/"):-len("/heartbeat")]
                payload = self._read_json_body()
                if payload is None:
                    if aid not in scheduler.by_id:
                        self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                    else:
                        self._reject_bad_body()
                    return
                if not self._device_gate(aid, payload):
                    return
                with scheduler.lock:
                    living = own.is_living(scheduler.by_id[aid])
                if not living:
                    self._send_json({"error": "pending_name"}, HTTPStatus.CONFLICT)
                    return
                hb = scheduler.record_heartbeat(aid, payload)
                self._send_json({"ok": True, "heartbeat": hb})
                return

            if path == "/api/admin/slots" or path.startswith("/api/admin/slots/"):
                access, _me = self._access()
                if access != "admin":
                    self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                    return
                body = self._read_json_body()
                if body is None:
                    self._reject_bad_body()
                    return
                if path == "/api/admin/slots":
                    err, out = scheduler.admin_create_slot(
                        portal_user=body.get("portal_user"),
                        portal_pin=body.get("portal_pin"),
                        reserved=body.get("reserved") if "reserved" in body else None,
                    )
                    st = {
                        None: HTTPStatus.CREATED,
                        "invalid_pin": HTTPStatus.BAD_REQUEST,
                        "user_taken": HTTPStatus.CONFLICT,
                    }.get(err, HTTPStatus.BAD_REQUEST)
                    self._send_json(out if err is None else {"error": err, **out}, st)
                    return
                rest = path[len("/api/admin/slots/"):]
                parts = rest.split("/", 1)
                if len(parts) != 2 or not parts[0] or not parts[1]:
                    self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                    return
                aid, action = parts[0], parts[1]
                if action == "credentials":
                    err, out = scheduler.admin_update_credentials(
                        aid,
                        portal_user=body.get("portal_user") if "portal_user" in body else None,
                        portal_pin=body.get("portal_pin") if "portal_pin" in body else None,
                        regenerate_pin=bool(body.get("regenerate_pin")),
                    )
                elif action == "unbind-device":
                    err, out = scheduler.admin_unbind_device(aid)
                elif action == "assign-device":
                    err, out = scheduler.admin_assign_device(aid, str(body.get("device_id") or ""))
                elif action == "rotate-viewer":
                    err, out = scheduler.admin_rotate_viewer(aid)
                elif action == "delete":
                    err, out = scheduler.admin_delete_slot(aid)
                else:
                    self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                    return
                st = {
                    None: HTTPStatus.OK,
                    "not_found": HTTPStatus.NOT_FOUND,
                    "user_taken": HTTPStatus.CONFLICT,
                    "device_in_use": HTTPStatus.CONFLICT,
                    "cannot_delete_living": HTTPStatus.CONFLICT,
                    "reborn_slot": HTTPStatus.CONFLICT,
                    "pending_name": HTTPStatus.CONFLICT,
                    "invalid_pin": HTTPStatus.BAD_REQUEST,
                    "invalid_user": HTTPStatus.BAD_REQUEST,
                    "invalid_device": HTTPStatus.BAD_REQUEST,
                }.get(err, HTTPStatus.BAD_REQUEST)
                self._send_json(out if err is None else {"error": err, **out}, st)
                return

            if hub_token and not self._is_admin():
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)

    return DespHandler


def create_server(
    scheduler: ls.LiveScheduler,
    host: str = "127.0.0.1",
    port: int = 8765,
    hub_token: str | None = None,
    *,
    public_host: str | None = None,
    provision_key: str | None = None,
    trust_proxy: bool | None = None,
    max_pending_slots: int | None = None,
) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(
        (host, port),
        make_handler(
            scheduler,
            hub_token=hub_token,
            public_host=public_host,
            provision_key=provision_key,
            trust_proxy=trust_proxy,
            max_pending_slots=max_pending_slots,
        ),
    )
    srv.daemon_threads = True
    return srv


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--poll", type=float, default=30.0, help="canlı zamanlayıcı yoklama aralığı (sn)")
    ap.add_argument(
        "--data-root",
        type=Path,
        default=None,
        help="kalıcı veri kökü (world/social/budget/threads/out); env DESP_DATA_ROOT",
    )
    ap.add_argument("--budget-limit", type=int, default=None, help="günlük LLM istek tavanı (varsayılan 400)")
    ap.add_argument("--token", default=None, help="opsiyonel erişim token; env DESP_HUB_TOKEN")
    args = ap.parse_args()

    data_root = args.data_root or os.environ.get("DESP_DATA_ROOT") or (ROOT / "state")
    data_root = Path(data_root)
    budget_limit = int(args.budget_limit) if args.budget_limit is not None else int(
        os.environ.get("DESP_BUDGET_LIMIT", "400")
    )
    hub_token = (args.token if args.token is not None else os.environ.get("DESP_HUB_TOKEN", "")).strip() or None

    scheduler = ls.LiveScheduler(
        offline=args.offline,
        data_root=data_root,
        budget_limit=budget_limit,
    )
    scheduler.tick_now()
    scheduler.last_tick_iso = datetime.now().isoformat(timespec="seconds")
    scheduler.start_background(poll_seconds=args.poll)
    srv = create_server(scheduler, args.host, args.port, hub_token=hub_token)
    print(
        f"DESP Hub listening on http://{args.host}:{args.port} "
        f"(offline={args.offline} data_root={data_root} token={'yes' if hub_token else 'no'})",
        flush=True,
    )
    print("  portal giriş: /  (kullanıcı + PIN)", flush=True)
    for c in scheduler.cast:
        pu = c.get("portal_user") or "?"
        pp = c.get("portal_pin") or "?"
        if own.is_living(c):
            print(f"  {c['agent_id']} {c.get('name') or ''} portal={pu}/{pp}", flush=True)
        else:
            print(f"  isim bekliyor {c['agent_id']} portal={pu}/{pp}", flush=True)

    stopping = threading.Event()

    def _shutdown(*_args):
        if stopping.is_set():
            return
        stopping.set()
        print("DESP Hub shutting down…", flush=True)
        # serve_forever başka thread'den shutdown ister
        threading.Thread(target=srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    try:
        srv.serve_forever()
    finally:
        scheduler.stop_background()
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
