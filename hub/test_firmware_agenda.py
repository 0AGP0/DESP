#!/usr/bin/env python3
"""Firmware ajanda tavan sözleşmesi.

C3 Arduino kodu host'ta çalışmaz; test üretim kaynağındaki kırılmayı yakalar.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src(name: str) -> str:
    return (ROOT / "src" / name).read_text(encoding="utf-8")


class FirmwareAgendaContractTests(unittest.TestCase):
    def test_sleep_duration_cap_is_1440_in_json_and_wire(self) -> None:
        src = _src("agenda.cpp")
        self.assertNotRegex(src, r"dur\s*>\s*960\)\s*return false")
        self.assertNotRegex(src, r"dur\s*>\s*960\)\s*continue")
        self.assertRegex(src, r"durationOk\s*\(")
        self.assertIn("1440", src)
        self.assertIn('"sleep"', src)
        wire = src.split("bool parseBlockLine", 1)[1].split("void handleAgnLine", 1)[0]
        self.assertIn("durationOk", wire)
        json_fn = src.split("bool applyHubAgendaObject", 1)[1]
        self.assertIn("durationOk", json_fn)

    def test_invalid_hub_agenda_clears_stale_plan(self) -> None:
        hub = _src("hub_device.cpp")
        apply = hub.split('if (!doc["agenda"].isNull())', 1)[1].split('JsonArray bevs', 1)[0]
        fail_at = apply.find("else if (!agendaApplyHubJson(agenda))")
        self.assertGreaterEqual(fail_at, 0)
        fail_branch = apply[fail_at:].split("} else {", 1)[0]
        self.assertIn("agendaClearFromHub()", fail_branch)
        self.assertNotIn("temizleme yok", fail_branch)

    def test_device_block_cap_stays_16(self) -> None:
        src = _src("agenda.cpp")
        self.assertIn("constexpr uint8_t kMaxBlocks = 16;", src)
        hub = (ROOT / "hub" / "live_scheduler.py").read_text(encoding="utf-8")
        self.assertIn("DEVICE_AGENDA_WINDOW = 16", hub)

    def test_hard_interrupt_ignores_repeat_after_complete(self) -> None:
        """Hub eski yazılımda aynı krizi tekrar bassa da duş/yemek yeniden kesilmesin."""
        src = _src("agenda.cpp")
        bath = src.split("void agendaRequestBathFromHub()", 1)[1].split("void agendaRequestEatFromHub()", 1)[0]
        eat = src.split("void agendaRequestEatFromHub()", 1)[1].split("void agendaAckDoorTake", 1)[0]
        self.assertIn("s_bathCoolUntilMin", bath)
        self.assertIn("s_eatCoolUntilMin", eat)
        self.assertIn("agendaInterruptActive", src)

    def test_night_hint_does_not_yank_during_interrupt(self) -> None:
        hub = _src("hub_device.cpp")
        self.assertIn("agendaInterruptActive()", hub)


if __name__ == "__main__":
    unittest.main(verbosity=2)
