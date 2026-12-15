# DESP Hub

Desp’ler **burada yaşar** (LLM + sim). ESP yalnızca ambient oda penceresidir; hub metin üretmez cihazda.

## Çalıştırma

```bash
# Geliştirme (LLM’siz / offline iskelet)
python3 hub/server.py --offline --port 8765

# Üretim: secrets/llm.env + canlı scheduler
python3 hub/server.py --port 8765
# opsiyonel: DESP_HUB_TOKEN=... → /web/app.html?token=...
```

Panel: `http://127.0.0.1:8765/web/app.html`  
Lab mock: `/web/lab/sade-ray.html`  
Systemd: [../deploy/README.md](../deploy/README.md)

## Ne var

- LiveScheduler: gün planı, DM, surf, feed, dünya olayı, ölüm/anıt, kalıcı cast/engine
- Sahiplenme: claim → isim kapısı → viewer; cihaz bind + sır; claim rotate / `use_viewer`; rate-limit + gövde sınırı
- Salt-okunur web (K9): Ana / Günlük / DESP / Ekonomi / Kariyer / İlişkiler / Anılar / Dünya
- K10: LLM yoksa içerik yazılmaz → UI “Bekliyor”
- Cihaz API: `/api/device/bind|…/sync|…/heartbeat` (needs cihazdan yazılmaz)

## Test

```bash
python3 -m unittest discover -s hub -p 'test_*.py'
```
