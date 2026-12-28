#!/usr/bin/env python3
"""Hediye sıfırlama: kuru çalışma, kilit, yedek, 7 boş slot."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
SCRIPT = HUB_DIR / "gift_reset.py"


def _seed_lived_world(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "threads").mkdir(exist_ok=True)
    (root / "out" / "day").mkdir(parents=True, exist_ok=True)
    (root / "cast.json").write_text(
        json.dumps(
            {
                "version": 1,
                "agents": [
                    {
                        "agent_id": "desp-cast-01",
                        "name": "Haldun",
                        "life_started": True,
                        "portal_user": "u01",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "world.json").write_text(
        json.dumps({"agents": {"desp-cast-01": {"name": "Haldun", "alive": True}}, "memorials": []}),
        encoding="utf-8",
    )
    (root / "social.json").write_text(
        json.dumps({"agents": {"desp-cast-01": {}}, "pairs": {}, "newspaper": ["Haldun eski gazete"]}),
        encoding="utf-8",
    )
    (root / "budget.json").write_text(json.dumps({"requests": 12}), encoding="utf-8")
    (root / "feed_posts.json").write_text(json.dumps({"posts": [{"text": "eski"}]}), encoding="utf-8")
    (root / "threads" / "a_b.json").write_text(json.dumps({"messages": [1]}), encoding="utf-8")
    (root / "out" / "day" / "agenda.json").write_text("{}", encoding="utf-8")


def _run(args: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=merged,
    )


class GiftResetTests(unittest.TestCase):
    def test_dry_run_does_not_change_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "state"
            _seed_lived_world(root)
            before = (root / "cast.json").read_text(encoding="utf-8")
            proc = _run(["--data-root", str(root)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual((root / "cast.json").read_text(encoding="utf-8"), before)
            self.assertIn("Haldun", proc.stdout)
            self.assertFalse(any(root.parent.glob("gift-reset-backup-*")))

    def test_apply_without_lock_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "state"
            _seed_lived_world(root)
            before = (root / "world.json").read_text(encoding="utf-8")
            proc = _run(["--data-root", str(root), "--apply"])
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual((root / "world.json").read_text(encoding="utf-8"), before)

    def test_locked_apply_makes_seven_empty_slots_and_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "state"
            _seed_lived_world(root)
            proc = _run(
                ["--data-root", str(root), "--apply", "--i-understand-gift-reset"],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            backups = list(Path(tmp).glob("gift-reset-backup-*"))
            self.assertEqual(len(backups), 1)
            self.assertTrue((backups[0] / "world.json").is_file())
            self.assertTrue((backups[0] / "cast.json").is_file())
            cast = json.loads((root / "cast.json").read_text(encoding="utf-8"))
            agents = cast["agents"]
            self.assertEqual(len(agents), 7)
            self.assertTrue(all(not a.get("life_started") for a in agents))
            self.assertTrue(all(not a.get("name") for a in agents))
            world = json.loads((root / "world.json").read_text(encoding="utf-8"))
            living = [
                a for a in (world.get("agents") or {}).values()
                if a.get("alive") and a.get("name")
            ]
            self.assertEqual(len(living), 0)
            blob = (root / "cast.json").read_text(encoding="utf-8") + (root / "world.json").read_text(encoding="utf-8")
            self.assertNotIn("Haldun", blob)
            self.assertNotIn("Refik", blob)
            social = json.loads((root / "social.json").read_text(encoding="utf-8"))
            self.assertNotIn("Haldun eski gazete", json.dumps(social, ensure_ascii=False))
            self.assertFalse((root / "threads" / "a_b.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
