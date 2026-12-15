# Agenda wire protocol (M12 — USB/serial)

Host → device, satır tabanlı ASCII. JSON parse cihazda yok; **validator host’ta**.

## Komutlar

```
#AGN BEGIN <block_count>
#AGN B <start_min> <dur_min> <ai> <intent> <atom,atom,...>
#AGN END
#AGN CLEAR
```

| Alan | Kural |
|------|--------|
| `block_count` | 1..16 |
| `start_min` | 0..1439 |
| `dur_min` | 5..480 |
| `ai` | `none` \| `surf` \| `chat` |
| `intent` | `[a-z0-9_]{1,23}` (boşluksuz) |
| `atoms` | katalog `id`, virgülle, 1..5 adet |

## Cihaz yanıtları

```
DESP AGENDA_RX begin n=<n>
DESP AGENDA_RX block i=<i> ok
DESP AGENDA_RX ok source=push blocks=<n>
DESP AGENDA_RX err <reason>
DESP AGENDA_RX cleared source=template
```

Hata olursa önceki ajanda **değişmez** (all-or-nothing).

## Akış

1. `tools/director/fixture_agenda.py` veya LLM → `agenda.json`
2. `validate_agenda.py` (şema + katalog + kurallar)
3. `push_agenda.py --port /dev/ttyUSB1 agenda.json`
