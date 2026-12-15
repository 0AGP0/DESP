#!/usr/bin/env bash
# VM üzerinde çalışır (deploy.sh çağırır, elle de çalıştırılabilir). Tekrar çalıştırmak güvenli.
# Yapar: desp kullanıcısı, /opt/desp, admin token (ilk seferde), systemd servisi.
set -euo pipefail

APP=/opt/desp
ENV_FILE=/etc/desp-hub.env
UNIT_SRC="$APP/deploy/gcp/desp-hub.service"

if [ "$(id -u)" -ne 0 ]; then
  echo "sudo ile çalıştır: sudo bash $0" >&2
  exit 1
fi

id -u desp >/dev/null 2>&1 || useradd --system --home "$APP" --shell /usr/sbin/nologin desp
mkdir -p "$APP/state"
chown -R desp:desp "$APP"

if [ ! -f "$ENV_FILE" ]; then
  TOKEN="$(openssl rand -hex 24)"
  umask 077
  printf 'DESP_HUB_TOKEN=%s\n' "$TOKEN" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "Admin token oluşturuldu ($ENV_FILE). Okumak için: sudo cat $ENV_FILE"
fi

if [ ! -f "$UNIT_SRC" ]; then
  echo "Servis dosyası yok: $UNIT_SRC (önce deploy.sh ile kodu gönder)" >&2
  exit 1
fi
install -m 644 "$UNIT_SRC" /etc/systemd/system/desp-hub.service
systemctl daemon-reload
systemctl enable desp-hub >/dev/null
systemctl restart desp-hub

TOKEN_VAL="$(sed -n 's/^DESP_HUB_TOKEN=//p' "$ENV_FILE")"
for _ in $(seq 1 20); do
  if curl -sf -H "Authorization: Bearer $TOKEN_VAL" http://127.0.0.1:8080/api/health >/dev/null; then
    echo "Hub ayakta (token ile sağlık OK)."
    exit 0
  fi
  sleep 1
done
echo "Hub sağlık kontrolünden geçmedi. Log: sudo journalctl -u desp-hub -n 50" >&2
exit 1
