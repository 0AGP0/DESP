#!/usr/bin/env python3
"""Cihaz firmware sunumu: manifest, SHA-256, kısa ömürlü indirme anahtarı."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "firmware" / "esp32c3"
KEY_TTL_SEC = 600

_keys: dict[str, float] = {}


def firmware_dir() -> Path:
    raw = (os.environ.get("DESP_FIRMWARE_DIR") or "").strip()
    return Path(raw) if raw else DEFAULT_DIR


def ota_base_url() -> str:
    return (os.environ.get("DESP_OTA_BASE_URL") or "").strip().rstrip("/")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(directory: Path | None = None) -> dict | None:
    base = directory or firmware_dir()
    man_path = base / "manifest.json"
    bin_path = base / "firmware.bin"
    if not man_path.is_file() or not bin_path.is_file():
        return None
    try:
        data = json.loads(man_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    fw = str(data.get("fw") or "").strip()
    sha = str(data.get("sha256") or "").strip().lower()
    size = int(data.get("size") or 0)
    if not fw or len(sha) != 64 or size <= 0:
        return None
    actual_size = bin_path.stat().st_size
    if actual_size != size:
        return None
    if _sha256_file(bin_path) != sha:
        return None
    return {"fw": fw, "sha256": sha, "size": size, "path": bin_path}


def issue_download_key() -> str:
    now = time.time()
    stale = [k for k, exp in _keys.items() if exp <= now]
    for k in stale:
        _keys.pop(k, None)
    key = secrets.token_urlsafe(18)
    _keys[key] = now + KEY_TTL_SEC
    return key


def check_download_key(key: str | None) -> bool:
    if not key:
        return False
    exp = _keys.get(str(key))
    if exp is None:
        return False
    if exp <= time.time():
        _keys.pop(str(key), None)
        return False
    return True


def secret_matches_any_device(scheduler, given: str | None) -> bool:
    if not given:
        return False
    token = str(given)
    for row in getattr(scheduler, "cast", []) or []:
        expected = (row.get("device_secret") or "").strip()
        if expected and hmac.compare_digest(expected, token):
            return True
    return False


def ota_offer(device_fw: str | None, *, base_url: str | None = None) -> dict | None:
    fw = str(device_fw or "").strip()
    if not fw:
        return None
    man = load_manifest()
    if man is None:
        return None
    if fw == man["fw"]:
        return None
    base = (base_url if base_url is not None else ota_base_url()).rstrip("/")
    if not base.startswith("https://"):
        return None
    key = issue_download_key()
    url = f"{base}/api/device/firmware/{man['fw']}.bin?key={key}"
    return {"fw": man["fw"], "url": url, "sha256": man["sha256"], "size": man["size"]}
