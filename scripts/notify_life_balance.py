"""Tek yayın görevinin sonucunu masaüstünde bildir."""
from pathlib import Path
from datetime import datetime
import subprocess
import sys
import time

UNIT = "desp-life-balance-retry.service"


def summary(lines):
    count = next((s.split()[-1] for s in lines if s.startswith("Doğrulanan profil sayısı ")), "")
    if count.isdigit() and any(s.startswith("Yayın sağlıklı") for s in lines):
        return "DESP güncellendi", f"Yeni sürüm canlıda. Hub sağlıklı. {count} karakter profili doğrulandı."
    return "DESP yayını kontrol edilmeli", "Görev durdu. Yayın ve profil kontrollerinin tamamı doğrulanamadı."


def watch(invocation):
    while True:
        state = subprocess.run(["systemctl", "--user", "show", UNIT, "-p", "ActiveState", "-p", "InvocationID"],
                               text=True, capture_output=True)
        if state.returncode:
            break
        if ("InvocationID=" + invocation in state.stdout and
                any("ActiveState=" + s in state.stdout for s in ("active", "activating", "deactivating"))):
            time.sleep(15)
        else:
            break
    time.sleep(3)
    logs = subprocess.run(["journalctl", "--user", "_SYSTEMD_INVOCATION_ID=" + invocation,
                           "--no-pager", "-o", "cat", "-n", "40"], capture_output=True, text=True)
    title, body = summary(logs.stdout.splitlines())
    path = Path.home() / ".local/share/desp/yayin-sonucu.txt"
    path.write_text(datetime.now().strftime("%d.%m.%Y %H.%M") + "\n" + title + "\n" + body + "\n")
    for _ in range(30):
        if not subprocess.call(["notify-send", "-a", "DESP", "-u", "critical", "-t", "0", title, body]):
            return
        time.sleep(30)


if __name__ == "__main__":
    watch(sys.argv[1])
