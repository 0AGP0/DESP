#!/usr/bin/env bash
# Yerel repo → GCP VM. Kullanım:
#   bash deploy/gcp/deploy.sh                 # yalnız kod (hub/, deploy/) gönderilir, state dokunulmaz
#   bash deploy/gcp/deploy.sh --with-state    # state/ de gönderilir (İLK KURULUM veya taşıma)
#
# Önce: gcloud kurulu ve giriş yapılmış, VM oluşturulmuş (bkz. kurulum adımları).
# --with-state YALNIZ bir kez: VM'deki canlı state'in üzerine yazar. Yerel hub'ı önce durdur.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VM="${DESP_VM:-desp-hub}"
ZONE="${DESP_ZONE:-us-central1-a}"
WITH_STATE=0
[ "${1:-}" = "--with-state" ] && WITH_STATE=1

TMP=/tmp/desp-upload
cd "$ROOT"

# secrets/llm.env bu script ile kopyalanmaz (bilinçli). VM'de yoksa hub LLM'siz
# (K10 pending) çalışır — ilk kurulumda secrets'ı elle scp edin.
echo "== gönderiliyor: $VM ($ZONE) state=$WITH_STATE"
gcloud compute ssh "$VM" --zone "$ZONE" --command "rm -rf $TMP && mkdir -p $TMP"

ITEMS=(hub deploy data tools/director)
[ "$WITH_STATE" -eq 1 ] && ITEMS+=(state)
tar --exclude='__pycache__' --exclude='*.pyc' -czf - "${ITEMS[@]}" | \
  gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "rm -rf $TMP && mkdir -p $TMP && tar -xzf - -C $TMP"

STATE_CMD=""
if [ "$WITH_STATE" -eq 1 ]; then
  STATE_CMD="sudo rm -rf /opt/desp/state && sudo cp -r $TMP/state /opt/desp/state &&"
fi

gcloud compute ssh "$VM" --zone "$ZONE" --quiet --command "
  sudo mkdir -p /opt/desp/tools &&
  sudo rm -rf /opt/desp/hub /opt/desp/deploy /opt/desp/data /opt/desp/tools/director &&
  sudo cp -r $TMP/hub $TMP/deploy $TMP/data /opt/desp/ &&
  sudo cp -r $TMP/tools/director /opt/desp/tools/ &&
  $STATE_CMD
  sudo bash /opt/desp/deploy/gcp/setup_vm.sh
"
echo "== bitti"
