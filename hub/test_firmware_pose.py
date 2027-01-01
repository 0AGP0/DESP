#!/usr/bin/env python3
"""Firmware uyku/poz/kalp atışı sözleşmesi.

C3 Arduino kodu host'ta çalışmaz; test üretim kaynağındaki kırılmayı yakalar.
Her test, düzeltme geri alınırsa kırmızıya dönecek belirli bir satırı kilitler.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src(name: str) -> str:
    return (ROOT / "src" / name).read_text(encoding="utf-8")


def _fn(src: str, start: str, end: str) -> str:
    return src.split(start, 1)[1].split(end, 1)[0]


class FirmwarePoseContractTests(unittest.TestCase):
    def test_lie_seat_drops_hand_prop_so_sleep_cannot_keep_phone(self) -> None:
        """Yatağa uzanınca önceki yatakta_tel cismi Lie üzerinde kalmamalı."""
        anim = _src("agent_anim.cpp")
        seat = _fn(anim, "void applySeat(", "bool isBusyPose(")
        self.assertIn("AgentPose::Lie", seat)
        self.assertIn("s.prop = HandProp::None", seat)
        self.assertIn("s_pendingProp = HandProp::None", seat)

        view = _src("room_view.cpp")
        draw = _fn(view, "void drawHandProp(", "void drawAgentSide(")
        self.assertIn("AgentPose::Lie", draw)
        self.assertIn("HandProp::None", draw)

    def test_sleep_hint_clears_pending_phone(self) -> None:
        """Hub uyu ipucu görünen cismi siler; bekleyen telefon da silinmeli."""
        anim = _src("agent_anim.cpp")
        hint = _fn(anim, "void agentApplyHubPoseHint(", "bool agentIsSeatedAt(")
        uyu = hint.split('!strcmp(pose, "uyu")', 1)[1].split('!strcmp(pose, "idle")', 1)[0]
        self.assertIn("s.prop = HandProp::None", uyu)
        self.assertIn("s_pendingProp = HandProp::None", uyu)

    def test_heartbeat_reports_drawn_pose_not_hub_hint(self) -> None:
        """Kalp atışı hub ipucunu değil, o an çizilen pozu bildirmeli."""
        hub = _src("hub_device.cpp")
        beat = _fn(hub, "bool dispatchHeartbeat()", "void pollHubDone(")
        self.assertIn("agentHeartbeatPose()", beat)
        self.assertNotIn('s_hbPose', beat)

        anim_h = (ROOT / "include" / "agent_anim.h").read_text(encoding="utf-8")
        self.assertIn("agentHeartbeatPose()", anim_h)
        anim = _src("agent_anim.cpp")
        self.assertIn("const char *agentHeartbeatPose()", anim)
        body = _fn(anim, "const char *agentHeartbeatPose()", "bool agentIsSeatedAt(")
        self.assertIn('return "uyu"', body)
        self.assertIn('return "yatakta_tel"', body)
        self.assertIn('return "tel_chat"', body)

    def test_sleep_hint_applies_during_wait_queue(self) -> None:
        """Uyku ipucu, yatakta_tel beklemesi kuyruğu doldururken de uygulanmalı."""
        hub = _src("hub_device.cpp")
        pending = _fn(hub, "void applyPendingPose()", "void notePendingPose(")
        self.assertIn("ActionKind::Wait", pending)
        self.assertIn("actionQueueInterrupt()", pending)
        self.assertIn('"uyu"', pending)
        self.assertIn("AgentPose::Lie", pending)
        self.assertIn("HandProp::None", pending)

    def test_sync_does_not_force_idle_over_agenda_pose(self) -> None:
        """Gündüz ipucu yokken kalp atışı idle'a çekilmemeli; ajanda pozu kalsın."""
        hub = _src("hub_device.cpp")
        sync = _fn(hub, "void applySync(", "void applySyncResult(")
        idle_fallback = sync.split("!hintPose[0] && !haveTlPose", 1)
        self.assertEqual(len(idle_fallback), 2)
        tail = idle_fallback[1].split("if (haveRoom)", 1)[0]
        self.assertNotIn('strncpy(s_hbPose, "idle"', tail)

    def test_sleep_clip_never_draws_phone_even_if_prop_sticks(self) -> None:
        """Uyku karesi görünürken telefon overlay çizilmemeli."""
        view = _src("room_view.cpp")
        draw = _fn(view, "void drawHandProp(", "void drawAgentSide(")
        self.assertIn("AnimClip::Uyu", draw)
        self.assertIn("HandProp::None", draw)

        anim = _src("agent_anim.cpp")
        setter = _fn(anim, "void agentSetHandProp(", "AnimClip agentClipForAtom(")
        self.assertIn("AgentPose::Lie", setter)
        self.assertIn("AnimClip::Uyu", setter)
        self.assertIn("HandProp::None", setter)

    def test_dead_sync_reads_death_cause_for_endl(self) -> None:
        hub = _src("hub_device.cpp")
        sync = _fn(hub, "void applySync(", "void applySyncResult(")
        dead = sync.split("aliveVar.as<bool>() == false", 1)[1].split("roomViewSetDeadFloor(true)", 1)[0]
        self.assertIn("death_cause", dead)
        self.assertIn("crisis_decision", dead)

        sched = (ROOT / "hub" / "live_scheduler.py").read_text(encoding="utf-8")
        payload = sched.split("def device_sync_payload(", 1)[1].split("def ", 1)[0]
        self.assertIn('"death_cause"', payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
