"""Atomik JSON okuma/yazma — yarım dosya ve sessiz sıfırlama yok."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Callable


def atomic_write_json(path: Path | str, obj: Any) -> None:
    """tmp + fsync + os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    data = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def aside_corrupt(path: Path) -> Path | None:
    """Bozuk dosyayı .corrupt-<ts> olarak kenara al. Başarısızsa None."""
    path = Path(path)
    if not path.exists():
        return None
    dest = path.with_name(f"{path.name}.corrupt-{int(time.time())}")
    try:
        path.replace(dest)
        return dest
    except OSError:
        return None


def load_json_or_aside(
    path: Path | str,
    *,
    empty: Callable[[], dict] | None = None,
    on_corrupt: str = "aside",
) -> dict:
    """JSON yükle. Bozuksa kenara al.

    on_corrupt:
      - "aside": kenara al, empty() veya {}
      - "raise": kenara al, CorruptJsonError fırlat
    """
    path = Path(path)
    if not path.exists():
        return empty() if empty else {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("root not dict")
        return data
    except Exception as exc:
        aside_corrupt(path)
        if on_corrupt == "raise":
            raise CorruptJsonError(str(path), exc) from exc
        return empty() if empty else {}


class CorruptJsonError(RuntimeError):
    def __init__(self, path: str, cause: BaseException | None = None):
        super().__init__(f"corrupt json: {path}")
        self.path = path
        self.cause = cause
