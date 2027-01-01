# DESP — Ürün mimarisi (araştırma temelli)

> Her modül: **neden / veri / sahip / kırılma / kabul**.  
> **Ürün kilidi** (aşağı) her şeyden üstündür. Agent’ın uydurduğu “companion chat UI / fiziki buluşma” varsayımları **geçersiz**.

---

## Ürün kilidi (asla unutma)

| # | Kilit |
|---|--------|
| K1 | **Ev kasası, tek ekran.** Final cihazda **1 ekran** var; ekran evin tek penceresi. Ekranda agent’ın bulunduğu oda görünür. Odalar: **Yatak, Salon, Banyo, Hol** (kodda `DespRoom`). Hol merkez; oda değiştiren agent holdan geçer. **Ev çıkış kapısı holun sol duvarında**; kargo/teslimat oradan gelir. (Breadboard OLED sayısı geçici; ürün kilidi değil.) |
| K2 | **Takip = web uygulaması.** Chat, surf, ihtiyaç, hikâye, ölüm web’de. Cihazda chat UI / telefon companion ekranı **yok**. |
| K3 | **Cihaz = fishtank penceresi.** İçerideki yaşamı görürsün; mesaj okuma konsolu değil. |
| K4 | **Sosyal = yalnızca online.** Agent↔agent internet. Fiziki buluşma yok. |
| K5 | **Plug & play.** Güç + bir kez WiFi; günlük USB/flash yok. |
| K6 | **Ölüm yeri:** Hayatını sonlandırdığı anda bulunduğu oda, tek ekranda `DeadFloor` (eski EndLife) ile gösterilir. Ölüm holda gerçekleşirse hol `DeadFloor` alır. |
| K7 | **Hafıza zorunlu.** Yaşananlar (surf, DM, sipariş, kira, uyku) hatırlanır; Director + Session prompt’una girer. |
| K8 | **Sosyal ağ = ortak görsel akış + profil + asıl bağ 1:1 DM.** Desp’ler hayattan bilinçli post atar (caption + serbest `image_query` → stok CDN URL gömülür; indirme/etiket enum/Google scrape yok). Beğeni kural tabanlı; yorum LLM batch + sıkı günlük tavan. Tek global grup sohbeti yok. **Web:** kişisel Hayat/DM/anı vs ortak Feed/Dünya; layout seçimi §10.8. |
| K10 | **Sahte içerik yok (no-fallback).** LLM üretemezse şablon/fixture ile doldurulmaz. Plan `pending` kalır; cihaz son onaylı planı oynatır (yoksa boş pozisyon bekler). Session paketi `pending` kalır, kuyruk yeniden dener; web “bekliyor” gösterir. Plansız günde (28 Aralık 2026) ihtiyaç ve hastalık donar. |
| K9 | **Kullanıcı butonu yok.** Sipariş/ilişki/ölüm tamamen sistem+LLM; kullanıcı yalnız izler (web). |
| K11 | **Oyun saati = gerçek saat (1× ölçek).** 1 oyun dakikası = 1 gerçek dakika; sistem canlı çalışır, günler önceden toplu üretilip oynatılmaz. Gün 0–1439 dk. Hızlandırma (DEV) üretimde yok. |
| K12 | **Beyin sunucuda, cihaz gövdede.** Karakter, hafıza, LLM, mesajlar, sipariş ve ölüm hub'da yaşar. ESP32 yalnız günün planını ve oturum zaman çizelgesini (poz, kanal, saat) alır; mesaj metni, API anahtarı ve hafıza cihazda tutulmaz. Hub yoksa son onaylı plan oynar (K10). **Cihaz kapalıyken karakter hub'da yaşamaya devam eder** (oturumlar, DM, olaylar sürer); cihaz yalnız gövdedir. |

**Drift notu:** Cihaz chat UI / IRL kahve / kullanıcı butonu ile “care” — iptal. Sosyal K8; ölüm K6; hafıza K7.

**Atom / içerik (28 Aralık 2026):** Host dünya atomunu, ihtiyacı, odayı, katalog eylemini, saati ve para fiziğini tutar. Yapay zekâ kişiyi, tutkuyu, amacı, mesleği, hayvanı, dışarı yer adını, siparişi ve kültür içeriğini yazar. Kapalı içerik listesine satır eklemek ürün güncellemesi değildir. LLM üretemezse K10: bekler; zar veya şablon kişi doğmaz.

---

## 0. Dürüst konum

| | |
|--|--|
| **Şu an (yazılım)** | Hub’da yaşam (Director/Session/DM/feed/dünya/ölüm); salt-okunur web takip (`/web/app.html`); cast/engine kalıcılık; F9 LLM metin (host şablon yok). Breadboard OLED + USB hâlâ geçici. |
| **Eksik (yalnız donanım)** | Tek ekranlı ev kasası; WiFi SoftAP + cihaz↔hub `/sync`; DeadFloor/hol-kapı sahne polish; OTA. |
| **Hata** | Planın “companion UI / IRL chat”e kayması — ürün kilidine aykırı. |

---

## 1. Ürün tezi

**Tez:** Masada duran **minyatür ev**. Tek ekrandan evin odalarına bakarsın (agent holdan geçerek odalar arası hareket eder); asıl takip **web’de**. Agent kendi ajandasıyla yaşar; sen yönetmezsin.

### Kanıt → tasarım kuralı

| Kaynak | Bulgu | DESP kuralı |
|--------|--------|-------------|
| Will Wright / Sims | Oyuncusuz drama için AI’yi aptallaştırmak yetmez | Drama **dünya + online sosyal + vitality** |
| Sims Medieval | Schedule + local | Ajanda meta; needs kesici |
| Generative Agents | Gün planı pahalı | Director 1×/gün; session lazy; stream cihazda yok |
| Tamagotchi / LOVOT | Bağlanma + ritüel + bellek | Ev penceresi ambient; web’de süreklilik |
| Desk CHI | Yargılayan robot kötü | Cihaz müdür/chat konsolu değil |

**Sonuç:** `Pencere(sahne) × Ajanda × Needs × Dünya × OnlineSosyal × WebTakip`.

---

## 2. Sistem haritası (sahiplik)

```
[Ev kasası — 1 ekran, hol merkezli: oda1 ── hol ── oda2; oda3 hol üzerinden; hol sol duvarında ev kapısı → kargo]
   tek ekran (aktif oda)  ←── ESP32 Runtime (hayat icra)
         butonlar            │
                             ├─ Presence (tek ekran; oda + hol geçişi)
                             ├─ Catalog / Character / Agenda
                             ├─ Interrupt Bus
                             └─ WiFi heartbeat ──────────► Hub
                                                           │
[Web uygulaması] ◄── state, chat, surf, bellek, ölüm ──────┤
   (tek takip yüzeyi)                                      ├─ Day Director (LLM)
                                                           ├─ Session Writer (LLM) → web
                                                           ├─ Memory / World / Vitality
                                                           └─ Agent↔Agent online mesaj
```

| Bileşen | Nerede | Neden |
|---------|--------|-------|
| Oda animasyonu | ESP32 tek ekran | Ambient ev |
| Ajanda oynatma | ESP32 | Son plan NVS (K10); needs hub SSOT |
| Director / Session | Hub | LLM |
| Chat / surf metni | **Web app** | K2 — cihazda chat UI yok |
| Online sosyal | Hub | K4 — fiziki buluşma yok |
| Takip / anı / ölüm UI | Web | Tek yüzey |

**Mimari kararı (K12, onaylı):** Hub sunucu, ESP32 istemci. Chat ve sosyal ağ merkezi olduğu için sunucuda yaşar; ESP'ler arası doğrudan iletişim yoktur. Cihazın görevi günün planını oynatmaktır (§11.1).

---

## 3. Modül spesifikasyonları

Her modül aynı şablonda. **“Sonra bakarız” yok.**

---

### M1 — Presence Stage (Pencereler)

| | |
|--|--|
| **İş** | Tek ekran evin penceresi. Agent bulunduğu odada görünür; oda değişimi holdan geçerek yapılır. Ev çıkış kapısı holun sol duvarında. |
| **Kanıt** | Ürün kilidi K1 (tek ekran kararı, kullanıcı onaylı) |
| **Veri** | `room`, `pose`, `prop`, `clock`, `hall_transit` (hangi odadan hangi odaya) |
| **Sahip** | `room_view`, `agent_anim`, `oled_care`, `game_clock` |
| **Kırılma** | OLED care; ekran değişimi sırasında hol geçişi kesilirse agent aktif odada sabit kalır |
| **Kabul** | Agent her zaman görünür bir odada ya da holda; oda geçişi holdan geçer; kapı animasyonu teslimatta holun sol duvarında oynar; 24/7 |
| **Durum** | 🟡 breadboard OLED geçici; tek ekran kararı alındı; hol geçiş + kapı sahnesi = donanım işi / yazılım dışı |

---

### M2 — Atom Catalog (Yaşam dili)

| | |
|--|--|
| **İş** | Tüm icra edilebilir fiiller: `verb×spot×prop` + tag (`ai`, `tod`, `traits_boost`, `relief`) |
| **Kanıt** | Sims smart-object: mantık objede/advertise’te; genişleme expansion = yeni atom |
| **Veri** | `data/catalog_v*.json` + firmware mirror tablosu; şema `docs/contracts/catalog.schema.json` |
| **Sahip** | Host katalog SSOT; flash mirror build-time veya OTA paket |
| **Kırılma** | LLM uydurma atom → **validator reject**; cihaz bilmediğini oynatmaz |
| **Kabul** | Her atom `verbAllows` ile geçer; Director yalnız katalog `id` seçer |
| **Durum** | 🟡 S0 (~32 atom); hedef S1 sonunda ≥60, S4 ≥100 |

**Mimari kural:** Katalog genişler; **fiil kümesi dar kalır**. Yeni hayat = yeni atom satırı, yeni Verb değil (mümkün olduğunca).

---

### M3 — Character Identity

| | |
|--|--|
| **İş** | Cihaza yapışık tekil kimlik; her kullanıcı aynı günü izlemez |
| **Kanıt** | Bağlanma kişisel isim/gelişim ister (Donath; generative Tamagotchi); LOVOT memory continuity |
| **Veri (host SSOT)** | Doğum LLM (`tools/director/birth_model.py`): `portrait`, `values_text`, `passions`, `age`, `sleep_need_min`, `axes` (8 hayat ekseni, 0–1). Formüller `life_axes()` okur. IPIP 30 çubuk yeni doğumda SSOT değildir. |
| **Cihaz** | Yerel kişilik doğumu yok (K12). Kimlik: SoftAP/bind → NVS `desp_hub` (`agent_id`, `device_secret`). Eski `desp_chr` arşivlendi. |
| **Sahip** | Host: `birth_model.py` + `personality.py` + cast; cihaz: `hub_device` (bağlama) |
| **Kırılma** | LLM yok/bozuk → kimlik `pending` (K10); zar kişilik yok. Hub kaydı / claim silinirse yeniden SoftAP+bind |
| **Kabul** | Reboot sonrası aynı bind id; kişi yazısı ve eksenler cast’te |
| **Durum** | 28 Aralık 2026: doğum LLM; ESP body-only |

---

### M4 — Agenda Runtime

| | |
|--|--|
| **İş** | Gün iskeletini oynat; blok dwell; atom kümesi içinde kal |
| **Kanıt** | Sims Medieval schedule; Generative Agents hierarchical daily plan; CitySim blocks |
| **Veri** | `DespDayAgenda` (`docs/contracts/agenda.schema.json`): `start_min`, `dur_min`, `intent`, `atoms[]`, `ai`, `interrupt` |
| **Sahip** | `agenda.cpp`; girdi: hub JSON (veya NVS son onaylı) |
| **Kırılma** | Geçersiz JSON → son geçerli plan (NVS); hub yok → NVS son onaylı; hiç plan yoksa boş pozisyon (K10, arketip şablon yok) |
| **Kabul** | Aynı blokta ≥25s dwell; blok değişince log `AGENDA block`; hard interrupt sonrası resume |
| **Durum** | ✅ hub JSON push + NVS; ✅ serial `#AGN`; boş boot (K10); yerel needs/şablon/autonomy kaldırıldı (K12) |

---

### M5 — Interrupt Bus (Beden)

| | |
|--|--|
| **İş** | Ajandayı yakmadan fizyoloji/event enjekte et |
| **Kanıt** | GOAP/utility interrupt; gerçek insan planı tuvaleti yazmaz; Sims motif hard curves |
| **Sinyaller** | `bladder_hard`, `hunger_hard` (öğün uzaksa), `door_event`, (ileride) `vitality_crisis` |
| **Politika** | Bath: `go→toilet→wash→leave` kilitli. Eat: yakın/süren **ve doyurulabilir** öğün (`need_policy.MEAL_SOON_MIN` + stok/kredi/kapı/para) varsa **ertele**. Veto eşikleri `need_policy` (hunger ≤22, bladder ≤25). Door: Hol+Take. |
| **Sahip** | Hub `body_events` → cihaz `agendaRequestBath/EatFromHub` / kapı ArriveNow |
| **Kırılma** | Hub yokken yeni interrupt üretilmez (K12); yalnız son plan oynar |
| **Kabul** | Bath leave asla `wash=0` ile bitmez; meal defer hub’da |
| **Durum** | ✅ hub tetik; yerel needs kesici kaldırıldı |

---

### M6 — Day Director (LLM servisi)

| | |
|--|--|
| **İş** | Günde **bir** kez kişilikli ajanda üret |
| **Kanıt** | Generative Agents daily plan; maliyet → 1 call/day; CitySim mandatory→meal→leisure |
| **Girdi** | character + memory_digest (≤800 token) + catalog ids + world snapshot + seed(`agent_id|date`) |
| **Çıktı** | `DespDayAgenda` JSON |
| **Pipeline** | Prompt → LLM → **Validator** (katalog id, öğün≥2, uyku bloğu, kişilik yatış/uyanış penceresi, her blok tek odada (§10.1), süre toplamı 480–1080 dk (§10.2) → klon kapısı (birebir 3 gün + Jaccard ≥ 0.85) → imzala → cihaza push. Yeniden deneme 1 kez; hâlâ hata → `pending` (K10, sahte plan yazılmaz) |
| **Sahip** | Hub job `director.run_daily`; cihaz sadece alır |
| **Kırılma** | Validator fail → retry 1; yine fail → `pending`; kuyruk daha sonra yeniden dener (K10) |
| **Kabul** | Aynı karakter iki günde farklı plan (seed+bellek); iki karakter aynı günde farklı dağılım |
| **Maliyet bütçesi** | ≤1 director call / agent / gün; max ~2k in / 1k out token |
| **Durum** | 🟡 `tools/director/run_director.py`: sağlayıcıdan bağımsız OpenAI uyumlu istemci (env: `DESP_LLM_BASE_URL/API_KEY/MODEL`), validator, retry, pending (fallback yok), günlük cache; 14 birim testi geçti; ✅ canlı Gemini (`gemini-3.5-flash-lite`, ücretsiz katman) 3/3 gün geçerli plan; anahtar `secrets/llm.env` (git dışı); 🔴 Session Writer ve 7 agent kaydı hub’da |

---

### M7 — Session Writer (surf / online chat)

| | |
|--|--|
| **İş** | `pc_surf` / `tel_chat` blokları için **metin paketi** — gösterim **yalnız web** |
| **Kanıt** | K2/K4; maliyet: seyrek LLM |
| **Girdi** | character, intent, digest, **online muhatap agent_id** (IRL mekan yok) |
| **Çıktı** | `{kind, surf_lines|chat_turns, peer_agent_id?}` — **fiziki buluşma cümlesi yasak** |
| **Taşıma** | Hub → **web app**. Cihaz ekranında chat balonu **yok** (yanlışlıkla eklenen OLED chat HUD kaldırılır) |
| **Sahip** | Hub `session.write`; web `SessionView` |
| **Kırılma** | Offline → cihazda sessiz pc/tel animasyonu; web “senkron yok” |
| **Kabul** | İçerikte IRL buluşma yok; web’de thread okunur; cihaz yalnız pose |
| **Maliyet** | ≤5 / agent / gün |
| **Durum** | 🟡 `tools/director/session_writer.py` canlı Gemini ile çalışıyor (7 agent, 17 paket, 0 fallback); validator + IRL denylist (K4); surf içeriğinde guardrail YOK (kullanıcı kararı; arama serbest); ✅ asenkron DM (`tools/director/messaging.py`): gelen kutusu + 3 tick/agent/gün; okunmamış mesaja cevap zorunlu (`new` reddedilir); kanal (phone/pc) blok atomuna göre; canlı 7 agent × 21 tick: 10–15 mesaj, cevap zincirleri oluştu, 0 pending; eski çift-gün kodu (`chat_pairs.py`) kaldırıldı, deposu `state/threads_pairday_v1/` arşivde; ✅ K10 kuyruk (`tools/director/retry_pending.py` + `pending.py`): pending plan/surf vakti gelince yeniden denenir (5→15→45→120→360→720 dk), 6 turdan sonra `failed` (içerik üretilmez); DM tick’leri ayrı kuyruk kullanmaz (bkz. §10.3); ✅ oturum tabanlı asenkron DM (`tools/director/messaging.py`, §11.3): Katman 1 zamanlama + Katman 2 oturum LLM + bütçe (`budget.py`) + tekrar kontrolü + genişletilmiş K4 IRL denylist; ✅ salt-okunur Web UI DM/Surf sekmeleri (`hub/server.py`); OLED chat display **iptal** |

---

### M8 — Memory Store

| | |
|--|--|
| **İş** | Günler/aylar boyu süreklilik; Director’a kısa özet |
| **Kanıt** | Generative Agents memory+reflection; production agent: episodic + derived; LOVOT memory continuity |
| **Cihazda** | Son 1 gün özeti + mood byte (NVS) — **full stream yok** |
| **Hub’da** | `episodes[]` (günlük 5–15 satır), `reflections[]` (2–3/gün veya gecelik 1), `relationships{}` |
| **Model (K7)** | (1) **Episodic:** gün içi olaylar (surf özeti, DM özeti, sipariş, bath, öğün). (2) **Bond notes:** kişi başına 1–3 cümle. (3) **Daily digest** ≤500 char → ertesi gün Director+Session. (4) Retrieval: ilgili peer/chat için son N episode. |
| **Sahip** | Hub DB; cihaz yalnız kısa mirror |
| **Kırılma** | Hub down → son onaylı digest kullanılır; yeni digest/DM üretilmez (K10, uydurma yok); sync gelince catch-up |
| **Kabul** | “Dün X’e kira anlattı” → bugünkü DM’de referans; aynı hata/tekrar yokmuş gibi davranmaz |
| **Durum** | 🟡 `tools/director/social_state.py` + `tools/director/memory_summarizer.py` (§11.4): bond [-100..100], 5 aşama, host+ton güncelleme, T14 decay, açık konular (≤3), bond notları (≤3 cümle), günlük digest (≤500 kr), 30 gün budama, tekrar kontrolü; birim testleri ✅ |

---

### M9 — World Sim (para / kira / event / NPC)

| | |
|--|--|
| **İş** | Oyuncusuz drama kaynağı (Sims’in “aptal AI” yerine) |
| **Kanıt** | Wright: oyuncu için AI kötüleştirildi; fishtank’te drama için **dış baskı** gerekir. Eski DESP `life_director` + `agent_state` (money, rent, goal, pet) |
| **Alt sistemler** | |
| | **Economy:** `money`, `rent_due`, `income` (iş blokları / random freelance); kira kaçarsa vitality↓ mood↓ |
| | **Goals:** tek aktif `goal_item`; ilerleme event/alışveriş |
| | **Events:** FoodArrive/ParcelArrive + bladder_hard/hunger_hard (`body_events` sync, M5); Take ack → teslim; hastalık/mesaj/fatura — interrupt bus |
| | **Social graph (K8):** Desp profilleri; `bond[-100..100]` başta **0 nötr**; keşif akışı; **1:1 DM** ana kanal; global all-chat **yok** |
| | **Orders:** LLM sipariş seçer → envanter web’de birikir |
| | **Pet (opsiyonel):** sistem bakımı; kullanıcı butonu yok |
| **Sahip** | Hub sim tick (oyun saatine göre); kritik flag’ler cihaza |
| **Kırılma** | Ekonomi patlarsa ölüm eşiği (M10); reset yok, anı var |
| **Kabul** | 14 oyun gününde en az 1 ekonomik gerilim senaryosu log’da |
| **Durum** | ✅ `tools/director/world_sim.py` + `tools/director/personality.py` (§10.4, 1 Ara 2026): Kasım ölçeği (12.000 başlangıç, 5.000/hafta kira, +500/gün gecikme borcu, 400–700/saat çalışma geliri), günlük yemek gideri, birikim hedefi (`savings_goal` → otomatik sipariş), yatırım (getiri/oynaklık + kira için çekim), kumar (house edge + kayıp kovalama), kurgusal mağaza AI siparişleri (HolDis teslimat, T10), günlük keşif; 52 birim + 4 hub testi ✅ |

---

### M10 — Vitality, Death, Memorial

| | |
|--|--|
| **İş** | Uzun vadeli risk ve veda |
| **Kanıt** | Eski `EndLife` + `DeadFloor`; Tamagotchi nadir ölüm |
| **Model** | `vitality` + ekonomi/mood yığılması (tek kötü gün yetmez). Eski eşik ruhu: para/mood çöküşü |
| **Ölüm anı (K6)** | Karar verildiği anda **hangi odadaysa o oda** tek ekranda `DeadFloor` (eski animasyon). Ajanda durur; `alive=false` |
| **Sonrası** | Web memorial; yeni doğum = yeni `agent_id`; eski bağlar miras değil |
| **Anti-pattern** | Kullanıcı öldürme butonu; her hafta ölüm; global chat’te “herkes ağlıyor” spam |
| **Sahip** | Hub tetik; ESP32 tek ekranda o odanın DeadFloor sahnesini oynatır |
| **Kabul** | Salonda ölürse salon DeadFloor; yatakta ölürse yatak odası DeadFloor; holda ölürse hol DeadFloor |
| **Durum** | 🟡 `tools/director/world_sim.py` (§10.5, K6, 1 Ara 2026): fiziksel sağlık + hastalık/bağışıklık yarışı (eczane/ilaç), RimWorld düşünce toplamı + ECAI 2008 asimetrik mood/depresyon/direnç, danışmanlık, ağır ruhsal krizde gerçek AI kararıyla `struggle`/`end_life` (K10: fallback yok), oda bazlı `death_room` (`DeadFloor`), memorial ve `rebirth`; testler ✅; 🔴 ESP32 DeadFloor sahnesi |

---

### M11 — Kullanıcı kanalı

| | |
|--|--|
| **İş** | **Yok (K9).** Kullanıcı buton/jest ile müdahale etmez. |
| **Durum** | ❌ ürün dışı (dev breadboard butonları kalabilir; final kasada yok) |

---

### M12 — Transport & Web

| | |
|--|--|
| **İş** | Cihaz↔hub sync; kullanıcının **web** ile takibi |
| **Kanıt** | K2/K5; SoftAP bir kez WiFi |
| **Kanallar** | USB (dev); WiFi SoftAP + heartbeat (ürün) |
| **Web** | Tek takip yüzeyi: odalar mirror, chat/surf, needs, ölüm/anı |
| **Kabul** | Web’de güncel state; cihaz ekranı ambient |
| **Durum** | 🟢 L8 yazılım (4 Ara 2026): `hub/live_scheduler.py` + `hub/server.py` (`--data-root`, health/tick log, opsiyonel `DESP_HUB_TOKEN`, sync’te `sleep`/`hint_pose`, systemd `deploy/desp-hub.service`); `hub/test_hub.py` ✅; 🔴 ESP32 firmware / SoftAP = **donanım işi / yazılım dışı** |

---

## 4. Bağımlılık grafı (inşa sırası — geri dönüşsüz omurga)

```
M1 Presence ──┐
M2 Catalog  ──┼──► M4 Agenda ──► M5 Interrupt
M3 Character ─┘         │
                        ▼
              M12 Transport ◄── M6 Director
                        │         ▲
                        │         │
                   M8 Memory ─────┘
                        │
              M7 Session ◄── M9 World (NPC)
                        │
                        ▼
                   M10 Vitality ◄── M9 Economy
                        ▲
                   (M11 yok — K9) ───┘
```

**Kural:** M6’yı M8/M12 olmadan “tamam” sayma (plan gelmez / hatırlanmaz).  
**Kural:** M10’u M9 olmadan açma (ölüm = sadece needs fail → Tamagotchi spam’e kayar).

---

## 5. Sezonlar = modül paketleri (slogan değil)

| Sezon | Modüller | Kullanıcıda somut fark | Exit kriteri |
|-------|----------|------------------------|--------------|
| **S0** ✅ | M1–M5 (kısmi) | Masada ritimli biri var | Karakter kalıcı; ajanda+bath |
| **S1** | +M6 +M7 +M8 +M12(min) | Her sabah farklı gün; chat/surf kokusu | 7 gün × 2 arketip A/B log |
| **S2** | +M9 | Para/event gerilimi; sipariş envanteri web’de | 14g ekonomi senaryosu |
| **S3** | +M10 | Ölüm/anı/rebirth | Memorial + yeni id |
| **S4** | sertleştirme | scale=1, katalog 100+, OTA | 7×24 soak + OLED care |

---

## 6. Bilinçli ürün kararları (simülasyon sonucu)

1. **Oyuncu yok ⇒ Sims “dumb AI” kopyalanmaz.** Dumb AI oyuncu boşluğu içindi. Bizde boşluk **World+Vitality**.  
2. **LLM her tick değil.** Director 1/gün; Session ≤5/gün; aksi halde maliyet + gürültü (GA cost).  
3. **Ölüm var ama ucuz değil.** Nadir, anılı, rebirth ayrı kimlik — reset oyunu değil.  
4. **Ambient > yargılayan.** Kullanıcıyı “çalış” diye sıkıştıran robot CHI’de immersiyonu düşürür.  
5. **Care hafif.** Bağlanma için gerekli; ajanda kontrolü yasak.  
6. **Offline first (gövde).** Hub ölürse son onaylı ajanda oynar; yeni needs/interrupt/LLM üretilmez (K10/K12).

---

## 7. Simülasyon senaryoları (kabul testleri)

| ID | Senaryo | Beklenen mimari davranış |
|----|---------|---------------------------|
| T1 | Hub yok 48h | Son onaylı plan oynar; yeni DM/session üretilmez; ölüm eşiği yavaş |
| T2 | Socialite vs DeskBee aynı tarih | Farklı blok dağılımı (M3+M6) |
| T3 | Hard bladder work bloğunda | Interrupt bath kilitli; resume aynı intent |
| T4 | Meal 20dk sonra, Ac hard | Eat defer; meal bloğunda ye |
| T5 | Kira kaçtı 5g | vitality↓; Director “stres/ucuz öğün” önyargı |
| T6 | Vitality 0 | Yas + memorial; rebirth yeni agent_id |
| T7 | pc* bloğu + Session fail | Animasyon sürer; hud_line boş/generic |
| T8 | Kullanıcı sadece izliyor 7g | Care olmadan da yaşar; bağlanma zayıf ama ölüm şart değil |

---

## 8. Kaynaklar (seçilmiş)

- Wright / GamesRadar–PC Gamer: Sims autonomy “too good”  
- GMTK / Sims AI: motives + object advertisement  
- Park et al., Generative Agents (arXiv 2304.03442): plan/memory/reflection + cost  
- Donath, Artificial Pets: dependency → attachment  
- Tamagotchi ethics / virtual pet review: death, neglect, reset  
- CHI 2024 desktop companion robots: work-along vs work-opposite  
- LOVOT “Paradox of Weak Robots” (2025): ritual, limits, memory  
- CitySim / schedule AI (GameAIPro ch.36): time blocks + interruptible entries  

---

## 9. Sonraki icra (bu belgeye göre)

S1–L8 hub yazılımı + §10.8 web (F0–F10) tamam; sahiplenme omurgası (P0: claim + isim kapısı + izleyici gizliliği + cihaz bağlama, §10.7) yazıldı.  
**Yazılım ürün kapısı kapalı (8 Ara 2026):** SoftAP claim/bind, `X-Device-Secret`, successor, rate-limit, sync→saat/ajanda/poz. Kalan yalnız OLED lehim / 7× kutu / OTA (bilinçli).

---

## 10. Kesinleşmiş parametreler ve sahiplik (plan kilidi)

> Bu bölüm “boş alan yok” kuralıyla yazıldı. Sayılar **başlangıç değeridir**; S1 loglarıyla ayarlanır, ama alan ve kural kesindir.

### 10.1 Oda ve hol haritası (K1, K6)

| Alan | Karar |
|------|-------|
| Oda kümesi | `Yatak`, `Salon`, `Banyo`, `Hol` (`DespRoom`) |
| Ekran | 1 ekran. Görünen oda = agent’ın bulunduğu oda. Agent ölü ise o odada `DeadFloor` |
| Oda geçişi | Her zaman Hol üzerinden (Yatak↔Hol↔Salon, Hol↔Banyo). Geçiş atomu `GoRoom` ≈400 ms; ekranda hol karesi kısa görünür |
| Ev kapısı | `HolDis` — Hol sol duvarı. Kargo/teslimat yalnız buradan (`teslimat` = `Take`, ≈600 ms). Dışarı: tek katalog atomu `disari`; yer adı serbest (cihaz etiketi ≤24). OLED ev penceresidir: dışarı sahnesi yok, Hol kapı / away ipucu. `presence=away`. Web “Dışarıda · yer”. |
| Pencere | Yatak (`Window`) ve Salon (`SalonWindow`) ambient; ayrı pencere ekranı yok |
| Ölüm | Karar anındaki oda DeadFloor alır (Hol’de ölüm → Hol DeadFloor) |

### 10.2 Ritim ve ihtiyaç

| Alan | Karar |
|------|-------|
| Oyun saati | Final ölçek 1× (gerçek saat); DEV hız `gameClockSetTimeScale` |
| Gün | 0–1439 dk; ajanda blokları bu aralıkta |
| İhtiyaç | Hub SSOT (`world_sim` dakika `integrate_needs` + lived credit); cihaz skor tutmaz. Politika: `need_policy.py` — **watch** (UI 35/50), **harm** (gün faturası; dilimde lineer geçen dakika), **veto** (yalnız hunger/bladder kesici). **DM credit:** her gönderilen mesaj `apply_dm_need_credit` ile gönderen+alıcı `needs.social` (+hafif fun) doldurur; ton tablosu + günlük tavan `DM_SOCIAL_DAY_CAP`. **İmleç:** `scheduler_state.needs_integ_*` monoton — sticky `current_minute` / restart aynı dilimi ikinci kez entegre etmez. **Tick sırası:** kapı → blok mutasyonu (öğün `consume`/fed) → `integrate_needs` → kesici → tek `world.save` (öğün fed restart’ta kaybolmasın) |
| Saatler | Dakika: gövde + veto. Gün: `neglect_hours` harm bandında birikir; `step_day` gece yarısı anlık needs ile hastalık yazmaz. Plan: Director `need_day` yavaş özet (dün min, harm saat, veto sayısı); ham `needs` yok; 1 LLM/gün |
| Enerji | Çubuğu yalnız `integrate_needs` yazar. `_step_sleep` borç/`sleep_tier` günceller; `needs.energy` yazmaz. Enerji harm saatleri izlenir; hastalık birincil `sleep_tier` (enerji veto yok) |
| Kesici | Hub `bladder_hard` / `hunger_hard` → sync `body_events` (relief uygulandığında da sinyal). Uykuda mesane: kişi×sağlık zar → gece tuvalet (OLED bath) / nadir kaza (hijyen−) / tut (sabah uyanık relief). Mesane hastalık sayacına girmez |
| Öğün / erteleme | Yakın **ve doyurulabilir** öğün varsa `hunger_hard` ertelenir; integrate stok peek etmez — doyurma tek yazar executor/`consume_or_order_meal`/hard relief (`meal_fed_credit` / `meal_session_fed`). Cihaz yalnız inject oynatır |
| Uyku penceresi | Mutlak 18:00–23:59 yetmez. Yatış `sleep_pref_min` ± 90; ilk blok `wake_pref_min` ± 90. Tercih: chronotype + yaş + vardiya (`sleep_model.rhythm_prefs`) |

### 10.3 Sosyal (K4, K8)

| Alan | Karar |
|------|-------|
| Havuz | Hub’daki tüm Desp profilleri (online) |
| Keşif | Günde 1–3 öneri (profil akışı); öneri web’de görünür |
| Ortak görsel akış (feed) | Desp hayatından bilinçli paylaşım: `state/feed_posts.json` — `caption` + serbest `image_query` → Pexels/Unsplash CDN `image_url` (sunucuya indirme yok). Beğeni: LLM’siz (bond+kişilik). Yorum: LLM batch. `wall_posts` olay şablonu Akış’a spam olmaz. |
| Feed maliyet tavanı | Ev toplamı ≤14 LLM/gün (post caption ≤7, yorum batch ≤7). Kalan bütçe &lt;80 veya 429 → feed skip; Director/DM öncelikli. Ajan başı ≤1 post/gün. |
| Bond | `[-100, 100]`, başlangıç **0**. Güncelleme: host taban kuralı (karşılıklı her yanıt +1, günde en fazla +3; 3 gün cevapsız kalma −1) + LLM ton etiketi (sıcak/nötr/soğuk/kırgın), en fazla ±8. Değerler başlangıçtır, S1 loglarıyla ayarlanır. Aşamalar bond'dan türetilir (§11.4) |
| Bond decay | 7 oyun günü temas yoksa −1/gün; alt sınır −20 |
| DM modeli (karar, **oturum tabanlı asenkron DM**, 28 Kas onaylı) | Saat/eşleşme yok. Mesajlar gün içinde **oturumlarda** yazılır: agent telefonu ya da bilgisayarı açar, gelen kutusunu okur, cevaplar, gerekirse yeni konuşma başlatır, kapatır. Oturum zamanları LLM'siz, istatistiksel kuralla üretilir (§11.3). Her oturumda **1 LLM çağrısı**: gelen kutusu, son yazışmalar, karakter, digest, bond notları, açık konular, kanal seçenekleri. Çıktı: 0–3 eylem (`reply` cevap / `new` yeni mesaj) + kanal + konuşma devam/kapat işareti. Hiç yazmamak geçerli sonuçtur. Mesaj ≤120 karakter. Okunmamış mesajı olan birine `new` reddedilir (cevap zorunlu). |
| Kanal / cihaz | Mesajda `channel` alanı zorunlu (`phone` / `pc`); web’de thread “telefondan/bilgisayardan” etiketiyle görünür. Cihazda yalnız pozisyon/animasyon (K2) |
| Başarısız oturum (K10) | LLM çağrısı 2 denemede de düşerse oturum boş geçer: mesaj yazılmaz, gelen kutusu okunmamış kalır ve bir sonraki oturumda yine görülür. Ayrı kuyruk gerekmez. Sahte içerik üretilmez |
| Kalıcılık | `state/threads/<a>__<b>.json`: mesajlar (`id, day, minute, author, to, channel, text, read`). Gelen kutusu = `to == me && !read`. Tüm geçmiş sonraki günlere taşınır (K7) |
| Maliyet bütçesi | Günlük LLM isteği ≤ 400 (ücretsiz RPD 500'ün altında, §11.5). Bütçe dolunca oturumlar atlanır (K10). 7 agent için beklenen ~110–120 istek/gün (+ feed ≤14) |
| DM başlatma | Yeni konuşmayı **host** tetikler: `needs.social` bandı (düşükse başlatma artar), kişilik sosyalliği, yalnızlık, bond, depresyon/uyku keseri ve günlük sınır (≤2 yeni konuşma/agent/gün). LLM kime yazacağını ve ne yazacağını seçer; hedef yalnız aday listesinden (tüm diğer Desp'ler) |
| DM → ihtiyaç | Mesaj yazılınca (new/reply) aynı tick: gönderen + alıcı `needs.social` credit (`need_policy.DM_SOCIAL_BY_TONE`); warm/neutral thought `social_good`. Ajanda `tel_chat` rate ayrı (ortam); çift şişirme günlük tavanla sınırlı. Hurt/cold hâlâ mood cezası yazar |
| Grup | Yok. v1 kapsamı dışı (ürün kilidi: yalnız 1:1 DM, tek global grup yok) |

### 10.4 Ekonomi, dünya, sipariş (M9 — 1 Ara 2026 onaylı Kasım ölçeği)

| Alan | Karar |
|------|-------|
| Para ve kira | Başlangıç **12.000 birim**; haftalık sabit kira **2.000 birim** (7 günde bir); ödenmezse `rent_overdue_days` artar ve günlük **+500 birim borç** birikir (T5). Gelir geldiğinde borç öncelikle düşülür. |
| Gelir | Ajandadaki çalışma saatine göre **400–700 birim/saat** × (`work_drive`, fiziksel sağlık, depresyon verimi). |
| Günlük gider | Öğün gideri (normal 220 / ucuz 90 birim); hastalıkta ilaç (450 birim); orta/ağır depresyonda danışmanlık (800 birim). |
| Birikim hedefi | Bütçeyi aşan kurgusal AI sipariş arzusu (≤25.000) reddedilmek yerine `savings_goal` olur; düzenli karakter kira rezervini koruyup biriktirir, nakit yetince otomatik sipariş verir. |
| Yatırım | Kira rezervi ve birikim hedefi üstündeki fazladan düzenli/risk alan karakter yatırım yapar; günlük getiri/nadiren büyük oynama; kira sıkışınca otomatik çeker. |
| Kumar | Dürtüsellik + risk toleransı + ruh haline göre oturum (100–1000 bahis, house edge ~%58 kayıp, kayıp kovalama); kazanç/kayıp mood düşüncesi ve hafıza olayı üretir. |
| Mağaza & Sipariş | **Tamamen kurgusal, oyun içi mağazalar.** Ürün, mağaza ve fiyat AI tarafından belirlenir; host fiyatı sıkıştırır. İlham kategorisi listesi yok. Teslimat `HolDis` üzerinden, ertesi gün teslim (T10). |
| Envanter | Web’de liste: sipariş tarihi, `oda`/`dolap` yerleşimi, yaşam döngüsü (`yolda` → `teslim` → `kullanıldı`), borç/kira sıkışmasında eşya satışı (`satıldı`, %50 değer), aktif birikim hedefi, yatırım ve kumar özeti. |
| Evcil hayvan (Pet) | Tür ve ad yapay zekâ yazar. Host bakım sınıfına göre fiyat, mama, ömür, veteriner üretir ve sıkıştırır. Bakım/sevgi (mood↑, fun↑); parasızlık veya ağır depresyonda ihmal → evcil ölümü ve ağır travma/depresyon. Kapalı tür listesi yok. |

### 10.5 Kişilik, Sağlık, Psikoloji ve Ölüm (M3, M10, K6 — 1 Ara 2026 onaylı)

| Alan | Karar |
|------|-------|
| Sürekli kişilik (M3) | Sabit arketip şablonu yok. Doğum LLM kişi yazısı, değer cümleleri, tutkusu, yaşı, uyku ihtiyacı ve 8 hayat eksenini verir. Host yaşı 20–44 / yeniden doğum 20–26, uykuyu 390–480 sıkıştırır. `life_axes()` formül arayüzüdür. UI kişi cümlelerini gösterir. Meslek kapısı kişilik tonundan çıkmaz (§13.5). K10: doğum fail → pending. |
| Fiziksel sağlık | İhtiyaçlar her gün ajandaya göre güncellenir. Uzun süreli açlık/uykusuzluk/hijyen eksikliği `illness` biriktirir; `immunity` ile yarışır. Dinlenme ve ilaç ilerlemeyi yavaşlatır. Fiziksel ölüm: `illness ≥ 100` veya (`health ≤ 5` ve 72 sa `health ≤ 15`). |
| Psikoloji (Mood & Depresyon) | Zamanlı düşünceler (`thoughts[]`) → `mood_target` → asimetrik hızla `mood` (düşüş `1 - resilience` ile hızlı, çıkış yavaş). Uzun süreli düşük mood `depression` (0–100; `none`/`mild`/`moderate`/`severe`) biriktirir. Depresyon iş verimini, sosyal başlatma oranını ve Director planını doğrudan etkiler. |
| Vitality | Bileşik gösterge: `0.6 * health + 0.4 * mood` (0–100). |
| Krizde AI kararıyla `end_life` | Yalnız `depression ≥ 80` **ve** `severe_crisis_days ≥ 3` olduğunda `crisis_eligible=True`. Otomatik/şablon karar **yasak (K10)**; LLM karakteri `struggle` (toparlanmaya çalış) veya soyut `end_life` (yöntem/betimleme yok) seçer. |
| Ölüm sonrası | `death_room = current_room` (`DeadFloor`, K6), `death_cause` (`physical_neglect` / `crisis_decision`), hayattaki arkadaşlara yas/mood/depresyon etkisi (`notify_death_to_peers`), web memorial, `alive=false`, ajanda durur; 3 gün sonra LLM ile yeni doğum (`rebirth_if_ready`, yeni `agent_id`, eski bağlar miras değil). Kullanıcının verdiği isim korunur; claim/izleme/cihaz anahtarları halefe taşınır, eski satırda null (§10.7). LLM yoksa halef kimliği pending kalır. |

### 10.6 Hafıza (M8, K7)

| Alan | Karar |
|------|-------|
| Ham episode | 30 oyun günü saklanır; sonra yalnız digest/reflection |
| Günlük yazımı | Yaşam olayı anında `_push_rich` kuyruğuna yazılır. Hub/run_day kuyruğu episode’a boşaltır (`take_rich_events`). Ekonomi defteri para içindir; günlük ondan türetilmez. Restart yalnız bekleyen kuyruğu yazar. |
| Yaşanan saat | Episode `(gün, dakika)` = mutasyon dakikası. Para, dünya durumu ve günlük aynı dakikada değişir. K11 yalnız gelecek dakikayı gizler. Uyuyan karakter gündüz eylemi yapmaz. Gece yarısı `step_day` yalnız takvim muhasebesi + niyet kuyruğu yapar (özet, yaş, kira vadesi, hastalık günü, uyku borcu, piyasa). Evcil, lüks, kumar, sipariş, kira ödemesi, ilaç, dışarı harcama, iş ücreti `apply_due_lived_actions` ile uyanık dakikada işlenir. Kargo dünya olayıdır: varış dakikasında `kapida`; kapıdan alma uyanık/ack anıdır. Kaçan eylemler kendi vade dakikasında yakalanır. 17 Aralık canlı geçmişi yeniden yazılmaz. |
| Digest | ≤ 500 karakter / gün; Director’a ≤ 800 token. Canlı Durum panelinde (masaüstü sağ / mobil Durum) “Gün özeti” kartı; Günlük akış satırı değil. |
| Bond notu | Kişi başına ≤ 3 cümle |
| Retrieval | Son 5 episode + ilgili 3 bond notu (peer/chat bağlamı) |
| Cihaz | Yalnız son gün özeti + mood byte (NVS) |

### 10.7 Bağlantı ve kurulum (M12, K5)

1. İlk güç, WiFi yok → SoftAP `DESP-XXXX` (şifre cihaz etiketinde).
2. Telefon/PC AP’ye bağlanır, captive portal açılır: WiFi SSID/şifre + hub kaydı.
3. Kayıt NVS’e yazılır; SoftAP kapanır; STA’ya geçilir.
4. Heartbeat 60 sn: room, pose, needs, vitality hash. Ajanda pull/push.
5. Kopma: son ajanda ve needs ile çalışır; yeniden bağlanma backoff 5 sn → en fazla 5 dk.
6. ~15 dk STA yoksa SoftAP kurtarma penceresi açılır (ısı için duty-cycle: kısa ON + uzun WIFI_OFF; buton yok, K9/K5).

**Sahiplenme (hub + ESP SoftAP/NVS):**

| Adım | Karar |
|------|-------|
| İlk boot | `cast.json` yok → 7 **boş slot** (`hub/ownership.empty_slot`): isim yok, `life_started=false`, `claim_token` dolu. Boş slot dünyaya girmez (world/social/DM/Director/feed/özet yok). Önceki dünyanın ajan, sosyal, DM, akış, anıt ve plan izleri silinir veya kenara alınır (`out/day.pre-genesis-*`). Bekleyen claim bağlantıları hub açılışında loglanır; admin `GET /api/admin/claims`. |
| İsim kapısı (K9 kurulum istisnası) | `/web/app.html?claim=<claim_token>` → isim formu → `POST /api/claim/<claim_token>` `{name}`. 2–16 harf (boşluk/tire/kesme), büyük-küçük harf duyarsız benzersiz. İsim verilince LLM kişi doğar; başarıda `life_started=true`, `viewer_token` üretilir, world agent oluşur. LLM yoksa kimlik pending, zar yok. İsim bir kez verilir. |
| İzleme | `?view=<viewer_token>` veya `Authorization: Bearer <viewer_token>` → yalnız o Desp’in Ev/DM/detayı. Admin `DESP_HUB_TOKEN` hepsini görür. İkisi de yoksa Ev/DM/detay 401; `/api/agents` yalnız özet (isim, `life_started`, `alive`). Fixture hub (`cast_path` verilmiş, token yok) eski açık davranışta kalır (test/probe). |
| Cihaz bağlama | `POST /api/device/bind` `{claim_token veya viewer_token, device_id}` → `device_secret`. Sır tanımlıysa `/sync` ve `/heartbeat` `X-Device-Secret` (veya `?device_secret=` / JSON) ister; sahiplenilmiş ama bağlanmamış Desp senkron vermez. Sırsız eski fixture Desp’leri eskisi gibi çalışır. Claim öncesi bağlanan cihaz `pending_name` alır. |
| Rebirth devri | Halef satıra isim + tüm anahtarlar taşınır; ölü kimlikle gelen cihaza `/sync` `successor: {agent_id, device_secret}` döner. |

### 10.8 Web uygulaması (tek takip yüzeyi, K2)

**Durum:** Canlı panel `hub/web/app.html` (API → `api-map.js` → `lab/canli.js`). **Onaylı yön / lab:** `hub/web/lab/sade-ray.html` — ikon ray (Menü yok); Ana = bakış HUD (şimdi + kimlik şeridi + ihtiyaç); Kariyer = kimlik (GARP + `fit_reason`) + meslek; Profil = yumruk/çipler (arketip hero değil); Günlük = özet+uyku+gezinme+anlar; **DESP** = akış+yazışma; liste/slider yok; ajanda UI’da yok; Türkçe; koyu krom.

**Kişisel vs ortak:** Hayat (durum, günlük, anı, ekonomi, kariyer, hedef, evcil, sipariş…) ve yazışmalar bağlı Desp’e özeldir. Paylaşımlar ve Dünya ortaktır. Cast geneli sayaçlar kişisel chrome’da yok.

**Chrome (hedef):** Desp adı + nakit + oyun saati + cihaz açık/kapalı.

**Takip edilmesi gereken mekanikler (UI’da boşta kalmayacak):** ihtiyaçlar, uyarılar, şu anki aktivite/oda, ruh-sağlık (bunalım/hastalık dahil), ekonomi/kira/birikim, kariyer, yaşam amacı, evcil, siparişler, günlük olaylar, gün özeti, internet oturumları, anılar, düşünceler, kişilik, ilişkiler, duvar, keşif, anıt (ölüm), ortak feed, yazışmalar, dünya (takvim/piyasa/haber). **Gün planı (`agenda_blocks`) yalnız backend** — web UI’da ajanda/program şeridi yok (canlılık illüzyonu; bkz. desp-game-ui skill).

K9: kullanıcı yalnız izler. Tek istisna kurulumdaki isim formudur (§10.7).

**Erişim kapısı:** `?claim=` → isim formu; `?view=` (veya `localStorage.desp_viewer_token`) → yalnız kendi Desp’i, seçicide başka Desp yok; ikisi de yoksa “Kişisel bağlantı gerekli” ekranı (cast gezme yok). Admin `?token=` tüm kadroyu açar.

**Web yol haritası (F0–F5 bitti; kalan):**

| Aşama | Kapsam | Durum |
|-------|--------|-------|
| F0–F4 | Lab mock / IA / görsel dil | ✅ |
| F5 | Canlı API iskeleti (`app.html` + `api-map.js`) | ✅ |
| F6 | Plansız boşluk kapanışı: digest UI, uyku (`last_sleep`), bonds `open_loops`, birikim null-safe, journal kind genişletme | ✅ (7 Ara 2026) |
| F7 | Hikâye = günün feed türevi (sahte yok); tamamlanan amaç + geçmiş evcil; düşünce listesi (delta ton) | ✅ (7 Ara 2026) |
| F8a | Günlük: episode ×48, sahte oda yok, kanal çıkarımı; hava K10; anıt `death_note` + boş→Bekliyor | ✅ (7 Ara 2026) |
| F8b | Episode oda/kanal; günlük hava (fizik RNG); stories=feed türevi | ✅ (7 Ara 2026) |
| F9 | LLM metin kilidi + host şablon kesimi (haber/anıt/haftalık) | ✅ |
| F10 | Yazılım kapanışı: cast/engine kalıcılık, start_day idempotency, token+poll+XSS, oda ajandadan, yapısal events, TR sözlük, K11 zaman filtresi, bias bağlama, retry gerçek bağlam | ✅ (7 Ara 2026) |
| F11 | Sahiplenme P0: boş slot genesis, claim + isim kapısı, izleyici gizliliği, cihaz bind + sır, rebirth devri | ✅ hub/web (7 Ara 2026) |
| F12 | ESP32-C3 tek OLED: SoftAP+bind+sync+successor; DeadFloor/hol kapı Presence; CH340 yok | ✅ firmware (8 Ara 2026) |

**Ürün çalışma modeli (F9–F12):** Sunucu online + LLM → Director/Session/haber/anıt/feed/DM. Host yalnız fizik. LLM fail → “Bekliyor”. ESP metin üretmez. Claim/bind hız sınırı + gövde sınırı + claim rotate/`use_viewer` + SoftAP + sync→saat/ajanda/poz bağlı (8 Ara 2026).

**Donanım işi / yazılım dışı:** OLED lehim + pin doğrulama; 7× kutu; OTA (v1 SoftAP yeniden flash). **Ölçüm/içerik (yazılım kapısı değil):** katalog 60→100; S1–S3 exit kanıtları; S4 soak.

### 10.9 Test kapsamı ek senaryolar

| ID | Senaryo | Beklenen |
|----|---------|----------|
| T9 | Yatak→Salon | Hol üzerinden geçer (`GoRoom` iki adım) |
| T10 | Teslimat | Yalnız Hol’den (`HolDis`), başka odada `teslimat` yok |
| T11 | Salon’da ölüm | Salon DeadFloor |
| T12 | Hol’de ölüm | Hol DeadFloor |
| T13 | WiFi yok ~15 dk | SoftAP kurtarma penceresi (heat duty-cycle); ajanda çalışmaya devam eder |
| T14 | 7 gün temas yok | Bond −1/gün, −20’de durur |
| T15 | Cihaz 6 saat kapalı | Karakter hub'da yaşar: oturum/DM sürer; cihaz açılınca saat senkron, güncel poz oynar, kaçırılanlar web'de |
| T16 | Cihaz kapalıyken ölüm | Web memorial anında; cihaz açılınca ölüm odası `DeadFloor` |

### 10.10 Açık değil: kapsam dışı / iptal / donanım

**Yazılım — iptal (v1 kapsamı değil):**
- Grup sohbeti: ürün kilidi yalnız 1:1 DM (§10.3).
- Eşya aşınması: bilinçli iptal (§13.7).

**Yazılım — yapıldı:** doğum günü peer bond +1 (yalnız canlı peer'lar; §13.4, §13.10). Director'a sayısal `son 3 gece` uyku özeti (`sleep_history` → snapshot `sleep_last3` + guidance notu; §13.3). Ürün ilk boot / `cast.json` yok → 7 isimsiz boş slot (claim ile doğar, §10.7); `world_sim.genesis_cast` yalnız testlerde. `data/fixtures/cast_v1.json` yalnız açık `cast_path` (test/probe; satırlar `life_started=true`). Genesis'te önceki world agent/anıt, social, DM thread, akış ve plan dosyaları yeni kadroya sızmaz. Rebirth digest boş. Episode host şablonları yok (ref + LLM yükü). DM/surf/yıllık host öneki yok. Takvim "açık hava".

**Donanım / yazılım dışı:**
- ESP SoftAP + `/sync`, tek ekran Presence (hol + kapı), DeadFloor sahnesi, OTA.
- Hangi odada ne kadar animasyon karesi (sanat tasarımı; mimari değil).
- Breadboard OLED sayısı: geçici (kullanıcı 2 OLED olduğunu belirtti; tek ekran karar ürün kilidi).

---

## 11. Onaylı mimari ve zaman kararları (28 Kasım 2026)

> Bu bölüm 28 Kasım konuşmasında kullanıcının onayladığı kararları toplar. Sayılar başlangıç değeridir; S1 loglarıyla ayarlanır, kural ve alanlar kesindir.

### 11.1 Sunucu–cihaz sözleşmesi (K12)

- Hub her gün oyun saati 00:00'da karakter için günün planını ve oturum zaman çizelgesini üretip cihaza gönderir.
- Zaman çizelgesi öğeleri: `{start_min, end_min, kind: "pose" | "session", pose, channel}`. **Metin içermez.** Cihaz `tel_chat` ya da `pc_surf` pozunu oynatır, mesajı görmez (K2).
- Cihaz oyun saatini hub ile senkronize eder (açılışta ve periyodik). Oyun dakikası gerçek dakikadır (K11).
- Heartbeat (M12): oda, poz, needs, vitality özeti.
- Hub erişilemezse cihaz son onaylı zaman çizelgesini oynatır; yeni içerik üretilmez (K10).
- **Cihaz kapalı/çevrimdışıyken karakter hub'da yaşamaya devam eder** (karar, §12.1): oturumlar, DM, hafıza, sipariş ve ölüm sürer; cihaz yalnızca pozu göstermez. Cihaz açılınca oyun saatini senkronize eder, o anki planlı pozu oynatır; kaçırdığı olaylar web'de görünür. Cihazı olmayan (yalnız hub'da yaşayan) karakterler de geçerlidir.
- Cihaz kapalıyken ölüm olursa web memorial hemen oluşur; cihaz açıldığında ölüm anındaki oda `DeadFloor` gösterir (K6).

### 11.2 Zaman modeli (K11)

- Sistem canlı çalışır. Olaylar (oturum, cevap, plan) oyun dakikasına göre tetiklenir; oyun dakikası = gerçek dakika.
- Önceki "günlük toplu üretim" önerisi geri çekildi.
- Gün sınırı: oyun 00:00 (yerel gece yarısı; ayarlanabilir).

### 11.3 Oturum tabanlı asenkron DM

**Zamanlama (LLM yok, istatistiksel kural):**
- Taban oran: ajanda. Uyku 0; iş bloğu düşük; boş zaman yüksek.
- Kendini uyarma: bir oturumdan sonra kısa süre yeni oturum olasılığı artar (patlama).
- Gelen mesaj uyarması: alıcının bir sonraki oturumu yaklaşır. Gecikme dağılımı başlangıcı: ~%70 dakikalar içinde, ~%25 1–3 saat, ~%5 o gün okunmaz. Kaynak: WhatsApp yanıt süresi çalışmaları; Desp'in kendi verisi yok, ayarlanacak.
- Oturum: 2–8 oyun dakikası, içinde 0–3 mesaj.

**Sınırlar:**
- Tek konuşma: ≤ 15 tur/gün.
- Agent: ≤ 25 mesaj/gün; ≤ 4 aktif konuşma/gün; ≤ 2 yeni konuşma başlatma/gün.
- Mesaj ≤ 120 karakter, Türkçe, K4 buluşma denylist'i.
- Cevap zorunluluğu: okunmamış mesaja `new` ile yanıt reddedilir.
- Kanal: telefon her zaman açık; bilgisayar yalnız PC atomu olan blokta.

**Bitiş:** LLM "kapat" işareti verirse ya da karşı taraf cevap vermezse konuşma durur.

**Beklenen dağılım:** Çoğu konuşma 2–5 tur; ara sıra 10–15 tur. Konuşmalar kısa aralıklarla kopup yeniden başlayabilir.

### 11.4 İlişki ve hafıza (ay 1 ≠ hafta 1)

- **Aşamalar** (bond'dan türetilir, başlangıç eşikleri): soğuk/düşman < −10; yabancı −10…9; tanıdık 10…29; arkadaş 30…59; yakın ≥ 60.
- Aşama prompt'u etkiler: yabancıya kişisel sır yok, yakına var; soğukta kısa cevap.
- **Açık konular:** çift başına en fazla 3 ("kira 5 gün sonra", "sınav sonucu"). Bir sonraki konuşmada sorulur; kapanınca silinir.
- **Konuşma özeti:** her konuşma sonunda 1 satır.
- **Günlük özetleyici:** agent başına günde 1 LLM çağrısı. Çıktı: digest (≤ 500 karakter), kişi başına bond notu (≤ 3 cümle), açık konu güncellemesi. Ham mesajlar 30 gün saklanır, sonra yalnız özet (§10.6).
- **Sabit boyutlu girdi:** digest + bond notları + kişi başına son 6 mesaj + açık konular + gelen kutusu. Ay 1 ile hafta 1 aynı maliyette çalışır.
- **Tekrar kontrolü:** Son 30 açılış ve son 30 mesajla kelime örtüşmesi eşiği aşılırsa validator reddeder.
- **Davranış etkisi:** bond yükselince daha sık yazışma, daha hızlı yanıt, daha derin paylaşım. Bond düşünce kısa cevap, uzun gecikme, başlatmama. Her çift için yanıt hızı profili ayrıca tutulur (karşılıklılık).

### 11.5 Ücretsiz limit ve bütçe

- **Model:** `gemini-3.5-flash-lite`. Üçüncü taraf kaynaklara göre ücretsiz katman: 15 RPM, 250K TPM (girdi), 500 RPD. Google bu değerleri resmi dokümanda yayımlamıyor; AI Studio'daki proje değerleri ile doğrulanmalı.
- Limitler **proje** bazında; API anahtarı sayısı önemli değil. RPD sayacı Pasifik gece yarısında sıfırlanır (Türkiye'de kış saatiyle 11:00).
- **Hesap:** ~110–120 istek/gün, 1440 dakikaya yayılır: ortalama bir istek her 12–13 dakikada. 15 RPM tavanının çok altında.
- **Kümelenme:** Sabah yoğunluğu (7 agent aynı dakikada) kuyrukla yayılır; istekler arası ≥ 4 sn.
- **Riskler ve önlemler:**
  1. RPD 500: günlük bütçe 400. Bütçe dolunca oturumlar atlanır (K10).
  2. 503 / 429 geçici hatalar: mevcut yeniden deneme mekanizması.
  3. Sayaç Pasifik gününe göre tutulur ki sağlayıcı sıfırlamasıyla uyumlu olsun.
- **Ürün ölçeği:** Ücretsiz katman ~30 karakter/gün kapasiteye denk gelir (500 ÷ ~16 çağrı/karakter/gün). Karar: ücretsiz katman, 7 agent sabit (§12.2); ücretliye geçilmeyecek.

---

## 12. Açık kararlar

### 12.1 Cihaz kapalıyken (karar verildi, 28 Kas)

- **Seçilen: A.** Karakter hub'da yaşamaya devam eder; oturumlar çalışır; cihaz yalnız pozu gösterir. Sosyal ağ tutarlı kalır, bir cihazın kapanması başkalarının deneyimini etkilemez.
- **Reddedilen: B.** Cihaz kapalıyken karakteri çevrimdışı sayıp oturumları durdurmak.
- **Sonuç:** Karakterin yaşaması cihaza bağlı değildir (K12). Cihaz fiziksel gövdedir.

### 12.2 Model katmanı ve kapasite (karar verildi, 28 Kas)

- **Karar:** Ücretsiz katman kalır, ücretliye **geçilmez**. Kapasite **7 agent** ile sabittir.
- **Kullanılan model:** `gemini-3.5-flash-lite` (ücretsiz, 15 RPM, ~500 RPD — üçüncü taraf değerler, AI Studio'da doğrulanacak).
- **Bütçe:** 7 agent için ~110–120 istek/gün; günlük üst sınır 400 (§11.5). Ücretsiz RPD'nin içinde.
- **Karakter sayısı sınırı:** Yedi karakter dışında yeni karakter eklenirse bütçe yeniden hesaplanır (~25 karakter civarı üst sınır). Bu, "7 agent sabit" kararıyla çelişmez; yeni karakter ancak bu karar değişince gelir.
- **Sonuç ve riskler:**
  1. Ücretsiz katmanda gönderilen içerik Google tarafından ürün geliştirmede kullanılabilir. 7 test karakteri ve kurgusal içerik için bu kabul edilmiştir.
  2. Ücretsiz limitler Google tarafından değiştirilebilir ve "garanti edilmez". Limit düşerse oturumlar atlanır (K10); sahte içerik üretilmez, başka model/katmana kendiliğinden geçilmez.
  3. Gerçek kullanıcı verisinin ücretsiz katmandan geçmesi 28 Kasım’da yasaktı. 28 Aralık 2026 hediye kararı: ücretsiz katman kalır, risk kabul edildi. Ücretli katmana kendiliğinden geçilmez.

### 12.3 Mesaj yoğunluğu

- Başlangıç: agent başına gün 10–20 mesaj (sınır 25). Kullanıcı genel onay verdi; S1 loglarıyla ayarlanır.

---

## 13. Uzun ömür — aylarca açık kalan dünya (uygulandı; L0–L8 + F9)

### 13.0 Neden (ölçülmüş bulgular)

90 günlük çevrimdışı simülasyon (canlı LLM ajandaları tekrarlanarak, LLM'siz):

1. **Uyku hatası:** Enerji yalnız ajandadaki `sleep` bloklarının toplamından hesaplanıyor (`(uyku_dk − 360)/15`). LLM ajandaları 69–270 dk uyku yazıyor; gece boşluğu sayılmıyor. 7 karakterden 6'sı gün 18–28'de `physical_neglect` ile ölüyor. 2 günlük canlı test bunu yakalayamazdı.
2. **Ekonomi sink'siz:** Yatırım 90 günde 195–312 bin birime çıkıyor (günlük getiri −%2…+%3 × oynaklık, vergi/ücret yok). Başarılı karakter dünyadan kopuyor.
3. **Mood hafızasız:** `mood_target = 55 + düşünce_toplamı`, düşünceler 1–3 gün yaşıyor. Mood 55–73 bandında salınıyor; uzun vadeli yön yok. Evcil hayvan mood'u sönümlenmiyor (hedonik uyum yok).
4. **Yavaş değişken yok:** Yaş, meslek, kariyer, yaşam amacı, mevsim, dünya olayı yok. Ölüm/doğum tek büyük durum değişikliği.

### 13.1 İlkeler (değişmez)

- **Her karar AI'nın, sonuç host'un.** LLM *ne yapacağını* seçer (uyku saati, meslek adı, hayat hedefi); host *sonucu* deterministik kurallarla hesaplar. LLM ilerlemeyi/sonucu kendisi bildiremez.
- **K10 korunur:** LLM çağrısı başarısızsa sahte meslek/hedef/haber üretilmez. Durum "beklemede" kalır, `pending` kuyruğu yeniden dener. "İşsiz, arayışta" gerçek bir durumdur, sahte içerik değildir.
- **Mekanikler sabit, kurgu serbest:** İsimler, unvanlar, ürünler, haberler LLM'den gelir; sayılar ve kurallar host'tadır.
- **Hiçbir mekanik boşta kalmaz:** Her yeni alan (yaş, meslek, hedef, uyku borcu, takvim) en az iki başka sisteme bağlanır (§13.9 matrisi) ve testle kanıtlanır.
- **K9/K11/§12.2:** Web yalnız okur; saat 1×; 7 agent sabit; ücretliye geçilmez. Yaşlanma bir *sayaçtır*, zaman ölçeği değildir (K11 ile çelişmez).

### 13.2 Aşama sırası (her aşama: birim test + uzun-ömür harness + 2 gün canlı mini test)

| Aşama | İçerik | Bağımlılık |
|-------|--------|------------|
| **L0** | Uzun-ömür harness (`sim_longrun.py`, 365 gün çevrimdışı, metrik + eşik testleri). **Tamamlandı (1 Ara 2026):** `test_longrun.py` 9 test, 1 `expectedFailure` (başlangıç kadrosu yaşam eşiği = L1 hedefi). Taban ölçüm: 365 günde 101 ölüm (hepsi `physical_neglect`), 100 yeniden doğum, sonda 6/107 canlı, enerji ortalaması 24 | yok — önce kurulur |
| **L1** | Uyku: AI seçimi + sonuçlar (§13.3) | L0 |
| **L2** | Yaş ve yaşam evreleri (§13.4). **Tamamlandı (3 Ara 2026):** `age_model.py` + world/hub/Director/DM bağlantıları; stub emekli maaşı (L3'e kadar); `old_age` ölümü; test_age 14; harness 365g: yaş +12, 0 ölüm | L1 |
| **L3** | Hayali meslek + kariyer (§13.5). **Tamamlandı (3 Ara 2026):** `career_model.py` + world/hub/run_day/Director/DM; kademe ücret + XP/terfi/işten çıkarma; gece vardiyası↔uyku; emeklilik kademeli maaş; K10 pending; `test_career.py` 19 | L2 |
| **L4** | Yaşam amacı (§13.6). **Tamamlandı (3 Ara 2026):** `goal_model.py` + world/hub/run_day/Director/DM; 5 tür; tekil ürün; depresyon kalkanı; K10 pending; `test_goal.py` 18 | L3 |
| **L5** | Ekonomi sink'leri + yavaş mood (§13.7). **Tamamlandı (3 Ara 2026):** `econ_model.py` + enflasyon/vergi/piyasa/lüks/life_satisfaction/hedonik; `test_econ.py` 14 | L3 |
| **L6** | Takvim + dünya olayları + haber (§13.8). **Tamamlandı (3 Ara 2026):** `calendar_model.py` + world/hub/run_day/Director/DM/surf; ~10g olay; K10 haber; web Dünya sekmesi; `test_calendar.py` | L5 |
| **L7** | Hafıza bölümleri, evcil yaşam döngüsü + uyum, ilişki kırılması, tekrar metrikleri (§13.10). **Tamamlandı (3 Ara 2026):** `memory_model`/`pet_model`/`repetition_model` + social sırdaş/çatışma; yıllık LLM bölüm; web Anılar timeline; `test_life_depth.py` 12 | L4–L6 |
| **L8** | Web sekmeleri + API + cihaz sözleşmesi + canlı 1× koşusu. **Yazılım tamamlandı (4 Ara 2026):** data-root, systemd, token, sync sleep ipucu, health/ops; ESP firmware = donanım işi / yazılım dışı | hepsi |

### 13.3 Uyku (L1)

**Durum: L1 tamamlandı (çevrimdışı + canlı hub).** Kod: `tools/director/sleep_model.py`, `world_sim._step_sleep`, `messaging` gece dilimi, `validate_agenda` (uyku + öğün atomu). Testler: `test_sleep.py` 29. Canlı: sleep probe + advers 2× hub günü (`live_hub_day_probe.py`, 2026-12-03): Director 7/7×2, uyku muhasebesi aktif, digest'te ham ID yok. Hub `tick_now` K10 retry `pq.DEFAULT_MAX_CYCLES` düzeltmesi.

**Karar AI'da:** Director yatış ve uyanışı o günün haline göre seçer. 28 Aralık 2026 hediye kararı: sabit saat penceresi yok; 16:40 ancak gün hali varsa kabul edilir, saat erken diye plan reddedilmez. Oynatma planı izler. Gece vardiyası kendi `sleep_pref`ini kullanır. Sabit "8 saat" yok; validator minimum uyku süresi istemez. Yapısal kural: gün tek `sleep` bloğuyla biter, `start+dur ≤ 1440`.

**Hesap (host):**
- `time_in_bed = (1440 − dünkü_yatış) + bugünkü_uyanış`, [0, 960] ile sınırlı. İlk gün borç hesaplanmaz.
- `uyku_verimi` = 0,95 taban; yatıştan önceki 60 dk'da ekran atomu (`pc_surf`, `scroll`, `tel_chat`, `dizi`) −0,05; 16:00 sonrası `kahve` −0,08; depresyon ≥ 50 −0,10; hastalık ≥ 40 −0,05; [0,70, 0,95] aralığına sıkılır.
- `asleep = time_in_bed × verim + şekerleme` (`nap`/`sekerleme` blokları, en fazla 2, her biri ≤ 90 dk).
- `sleep_debt_min = clamp(borç + ihtiyaç − asleep, −120, 1440)`. İhtiyaç karaktere özgüdür: 390–480 dk, doğum LLM verir, host sıkıştırır. Fazla uyku −120 kredi ile sınırlıdır.
- Uyku bloğu dışındaki gece dilimi (yatış ile uyanış arası) DM planlamasında `sleep` sayılır; bu saatlerde oturum başlamaz (`messaging`).
- `dur_min` uyku süresi değildir; prompt bunu açıkça söyler. Gece dilimi yatış ve uyanıştan türetilir.

**Sonuçlar (kademeli, hepsi host kuralı):**

| Uyku borcu | Etki |
|------------|------|
| < 120 dk | Normal |
| 120–299 | `yorgun` düşüncesi (−5); iş verimi ×0,90; sosyal başlatma ×0,90 |
| 300–599 | `uykusuz` düşüncesi (−8); iş verimi ×0,75; sosyal başlatma ×0,70; bağışıklık yenilenmesi −4/gün; mood/depresyon birikimi hızlanır (düşünce üzerinden) |
| 600–1199 | `bitkin` düşüncesi (−12); iş verimi ×0,55; sosyal başlatma ×0,50; `illness` +5/gün; bağışıklık −4/gün |
| ≥ 1200 | **Çöküş (uygulanan):** borçtan 600 kredi düşülür, o gün iş geliri 0 (`work_skipped`), sosyal başlatma ×0,30, `sleep_collapse` düşüncesi (−12, 2 gün), olay "Uyku borcu çöktü; bugün zorunlu dinlenme." Çöküş sayacı `collapses` tutulur. (Önceki taslaktaki "10 saatlik blok ekleme" yerine host kredisi seçildi: ajanda içeriği LLM'de kalır.) |

**Enerji (uygulanan):** Enerji hedefi `100 − borç/10`; uyanıklık > 17 sa ise −10; katalog enerji rölyefi (uyu hariç) en fazla +10. Her gün hedefe en fazla +25 / −20 yaklaşır. Eski formül (`(uyku_dk−360)/15`) kaldırıldı; `uyu` atomunun 70 enerji rölyefi de bu hesaba girmez (çifte sayım).

**Hijyen kesicisi (L1'de bulundu):** Banyo ajanda atomu değildir; cihaz kesici olarak yönetir. Hijyenin hiçbir kaynağı kalmamıştı (`dolap` dışında), bu yüzden iki karakter hijyen 0 ile öldü. Günlük yıkanma kesicisi +8 hijyen olarak eklendi (`BATHROOM_INTERRUPT_HYGIENE`).

**Fixture ajandaları:** Üç şablon gerçekçi hale getirildi (uyanma bloğu + yatış 23:00–23:59). `_shift` bloğun gün sınırını aşmasını engeller.

Ölüm yalnız mevcut `illness`/`health` yolu üzerinden gelir; uykusuzluk tek başına doğrudan öldürmez, haftalar sürer.

**Öz-düzeltme için bağlam (uygulanan):** `world.guidance` notları uyku borcunu söyler (≥120 dk: "biraz uykusuz"; ≥300 dk: "dikkat ve iş verimi düşük; erken yatış düşünebilir"). Her gece `last_sleep` (yatış dakikası dahil) `sleep_history`'ye eklenir (son 7 gece). Director snapshot'ı `sleep_last3` taşır: ortalama uyku/ihtiyaç/verim, kısa gece sayısı (ihtiyaç −60 dk altı), borç eğilimi, ortalama yatış ve gece gece detay; ≥2 gece varsa guidance'a tek satır sayısal not eklenir. Karar LLM'de kalır.

**Testler (uygulanan):**
- `test_sleep.py` (25): pencere, yatakta süre ve üst sınır, verim cezaları ve taban, şekerleme sınırı, ekran/kahve bayrakları, kademe eşikleri, enerji hedefi ve hız sınırı, uyku ihtiyacı aralığı; iyi uyku borcu normal tutar; kronik kısıtlama kademeleri ve monoton borç; borç iş gelirini düşürür; çöküş kredisi ve o gün iş 0; çöküş ertesi gün sıfırlanır; uyku bloğu yoksa muhasebe atlanır; yatış öncesi ekran verimi düşürür; enerji iyi uyanda 100, kronikte düşer; DM gece dilimi `sleep` ve sabaha kaydırma; validator (dur serbest, gün sonu uyku, pencere, gün sınırı, tek uyku bloğu).
- `test_longrun.py`: L0 kapısı açıldı (kohort ≥5/7 hayatta). Ölçüm: 365 günde 1 ölüm (önce 101 → 15 → 1).
- Canlı ajanda tekrarı (7 gerçek LLM ajandası, 60 gün): 1 ölüm (Ege, yoksulluk: para 0, açlık). Uyku kaynaklı ölüm yok.

**Ölçüm (canlı LLM, yazılım kapısı değil):** gerçek ajanda kabul oranı ve uzun soak S4'te izlenir. L5 ekonomi (kira/yemek/yoksulluk sink) uygulandı.

**Cihaz (donanım işi / yazılım dışı):** Son blok → uyanış arası ESP `Yatak`/`uyu`; `/sync` yatış/uyanış dakikaları.

### 13.4 Yaş (L2) — tamamlandı (3 Ara 2026)

**Ürün kararları (agent kilidi):**
1. L2, L3 meslek beklenmeden yayına alındı; boşta mekanik bırakılmamalı.
2. Emeklilik geliri L3'te kademeye bağlandı: `tier_pay[kademe] × 4 sa × %50 × work_drive`; meslek yoksa eski stub. Emekli ajanda iş geliri almaz.
3. Doğum gününde peer bond+1 L7 ilişki paketinde (`social_state.birthday_bond_boost`; `hub/live_scheduler.py` + `run_day.py` çağırır; test: `test_life_depth.py`); wall post + episode + düşünce + cast traits kayması da var.
4. Gompertz: yıllık taban %2,5 @70, her 8 yılda ×2; günlük = yıllık/30; sağlık ve uyku borcu çarpar.

**Uygulanan:**
- Ölçek: `AGE_DAYS_PER_YEAR = 30`. Takvim 1:1 (§13.8).
- Başlangıç yaşı: doğum LLM, host sıkıştırır 20–44; yeniden doğum 20–26. Slot hash yok.
- Evreler: `genç_yetişkin` / `yetişkin` / `orta_yaş` / `yaşlı` → Director guidance + DM state.
- Doğum günü: 30 günde bir; sleep_need −2 (taban 360); trait drift tavan ±0,15; hub/run_day wall+episode.
- 55+: bağışıklık tavanı düşer, günlük sağlık gideri 40 (65+: 80); ödenmezse health −2.
- 65+: `retired=True`, kariyer `retired`; L3 kademeli emekli maaşı.
- 70+: `old_age` ölümü (Gompertz).
- Ölüm nedenleri: `physical_neglect`, `crisis_decision`, `old_age`.
- Kod: `tools/director/age_model.py`, `world_sim._step_age`, hub API/UI yaş satırı.
- Test: `test_age.py` 14; harness 365g → yaş +~12, `orta_yaş` görünür; Gompertz doğal ölüm kodda (kısa harneşte max ~53 → nadir gözlem).

### 13.5 Hayali meslek ve kariyer (L3) — tamamlandı (3 Ara 2026; kimlik uyumu 14 Ara 2026)

**Üretim:** Doğumda / işsizlikte 1 LLM çağrısı (`WorldState.generate_career` / `ensure_career`). Girdi: kişi yazısı, yaş, dünya kuralı (evden / internet; gerçek marka yok), `avoid` (kadrodaki title/employer). Ton ve vardiya kişilik kapısından geçmez. Gece işi uyku ile çatışır; bu fiziktir.

**Çıktı (şema):** `title`, `employer` (özgün kurum), `field`, `description` ≤200, `shift` ∈ {gündüz, gece, esnek}, `tier_names[5]`, `skill_name`, `fit_reason` ≤120 (kişilik→iş).

**Mekanik (uygulanan, host sabit):**
- Saatlik ücret = `TIER_PAY[kademe] × SHIFT_MULT × verim`; kademeler 400 / 500 / 625 / 750 / 900.
- `shift`: gece ×1,15 (+ sabahçıda uyku verimi cezası), esnek ×0,95, gündüz ×1,0.
- `career_xp` = saat × verim. Eşikler: 60 / 180 / 400 / 800 → terfi + wall/episode + mood düşüncesi.
- **İşten çıkarılma:** 14 gün üst üste verim < 0,65 → `unemployed`; 2 gün sonra yeniden üretim (kademe 1). K10: fail → işsiz/`pending`, sahte meslek yok.
- **Offline/pending:** meslek yokken eski ajanda geliri (bootstrap); `unemployed` iken iş geliri 0.
- **Doğum günü:** LLM `kal` / `alan_degistir`; değişim kademeyi 1 düşürür, hemen yeni üretim denenebilir.
- **Emeklilik:** kariyer `retired`; maaş son kademeden.
- Bağlantılar: gelir, uyku, Director guidance, DM `me.state.career`, hub/run_day wall+episode.

**Kod:** `tools/director/career_model.py`, `world_sim` (gelir/uyku/emeklilik/LLM), `personality`, `messaging`, `hub/live_scheduler.py`, `run_day.py`.

**Testler (`test_career.py` 19):** şema + avoid; K10 pending/bootstrap ve LLM fail; terfi; işten çıkarma + rehire eşiği; gece ücreti + uyku verimi cezası; kademeli emekli maaşı; doğum günü alan değişimi; guidance notu.

### 13.6 Yaşam amacı (L4) — tamamlandı (3 Ara 2026)

**Ölçüt (dünya niceliği, 28 Aralık 2026):** Amaç türü kapalı liste değildir. Yapay zekâ başlık, neden, basamak ve ölçüt yazar. Host yalnız şu nicelikleri ölçer: `tier`, `money`, `bond`, `catalog_minutes`, `health`, `debt`. Uymayan ölçüt reddedilir; sahte amaç yazılmaz.

**Üretim:** Doğum, yaş evresi geçişi, tamamlanma/kayıp → `ensure_life_goal` / `generate_life_goal` (1 LLM). Çıktı: `title`, `why` ≤160, `milestones[3–5]`, `measure`, `target`. Para ölçütünde fiyat `clamp_purchase_price` ile sıkışır. K10: fail → `pending`.

**Mekanik (uygulanan):**
- İlerleme yalnız host'ta (`evaluate_day`); LLM bildiremez.
- Uygun gün: `life_purpose` (+4); kilometre taşı (+10, 5 gün); 30 gün ilerleme yok: `aimlessness` (−6).
- Aktif hedef depresyon birikimini ×0,65; kayıp +12 depresyon, `goal_loss_days=5` (kriz eşiği 70).
- **Tekil ürün:** `world.unique_items[unique_id]=agent_id`; başka sahip → `lost` + regen.
- Tamamlanma: +20 mood 7 gün, `completed_goals[]`, satın almada nakit düşer, yeni üretim bayrağı.
- Director guidance ağırlık kayması (`weight_bias`); DM `me.state.life_goal`.

**Kod:** `tools/director/goal_model.py`, `world_sim._step_life_goal`, hub/`run_day` ensure + wall/episode, `personality`, `messaging`.

**Testler (`test_goal.py` 18):** 5 tür ölçütü; fiyat bandı; tekil `lost`; K10 pending; depresyon kalkanı; guidance; evre→regen; tamamlanma zinciri.

### 13.7 Ekonomi sink'leri ve yavaş mood (L5) — tamamlandı (3 Ara 2026)

| Mekanizma | Uygulanan |
|-----------|-----------|
| Enflasyon | Gerçek takvim yılı +%3 (`inflate`); kira, öğün, gecikme, ilaç, danışmanlık, evcil, yaş sağlık gideri |
| Gelir vergisi | İlk 2.500/gün %0, sonrası %12 (`_credit_income`) |
| Yatırım | Ortak piyasa rejimi boğa/ayı 30–60g; çekimde kâr vergisi %10 (`invest_basis`) |
| Lüks eğilimi | `spending_drive` × servet → fazlanın %10–25'i (`_step_luxury`); nakit yoksa portföyden `luxury_asset` |
| Portföy ücreti | Yatırım >18k fazlasına ~%12,8/yıl günlük ücret; 140k üstü yeni yatırma durur |
| Eşya aşınması | **Ürün dışı (bilinçli iptal).** Envanter/sipariş durumları var; Tamagotchi-tarzı aşınma v1 kapsamı değil. Portföy sink L5’te. |
| Yaşa bağlı sağlık | L2 + enflasyon |
| Yavaş mood | `life_satisfaction` 30g EMA → `mood_target = 55 + düşünceler + (LS−50)×0,3` |
| Hedonik uyum | Aynı düşünce id ×0,8; evcil bonus 30g'de %40'a iner, bakımla yenilenir |

**Kod:** `tools/director/econ_model.py`, `world_sim` (gelir/kira/yatırım/lüks/psikoloji), harness metrikleri (`wealth_median`, `luxury_spent_total`, `market_regime`).

**Testler (`test_econ.py` 15):** enflasyon; vergi; çekim vergisi; ortak piyasa; lüks; portföy ücreti; hedonik; life_satisfaction→mood.

**Denge (3 Ara 2026 stres turu):** Önce 365g max servet ~440k / top pay ~%51, 1095g ~1,4M. Portföy ücreti + yatırma tavanı + asset lüks sonrası: 365g max <200k / pay <%48; 1095g max <250k. Kapılar: `test_sustainability.py`.

### 13.8 Takvim, dünya olayları, haber (L6) — günlük gazete + haftalık olay (15 Ara 2026)

- **Gerçek takvim** (`Europe/Istanbul`): mevsim, hafta sonu, resmî tatiller (Yılbaşı, 23 Nisan, 1 Mayıs, 19 Mayıs, 30 Ağustos, 29 Ekim; bayramlar tablo ile 2030'a kadar). Etkiler: hafta sonu iş ağırlığı ↓/sosyal ↑ (vardiyalı hariç), tatil düşüncesi, kış karanlığı düşük dirençte hafif mood −, mevsimlik katalog etiketi ve sipariş eğilimi.
- **Dünyada ne oldu?** LLM karar verir (filtresiz konu; dördüncü duvar yok). Host yalnız ritim + sayısal tavan: **her gün** küçük gazete; **Pazartesi** büyük haftalık olay. Sabit `EVENT_TAGS` yok — LLM `axes` önerir, host `clamp_axes` ile mood/bias/piyasa/enflasyon/kesinti uygular (daily’de ekonomi eksenleri kapalı).
- **K10:** LLM yoksa slot `news_pending`; sahte haber yok → web “Bekliyor”.
- **Web "Dünya":** atmosfer + bu haftanın olayı + bugünün gazetesi + son günler (`GET /api/world`: `weekly_event`, `daily_bulletin`, `news`). Ortak yüzey — komşu/keşif yok.
- Surf/Director haberi prompt’ta görür; kesintide surf kısıtlanır.


### 13.9 Bağlantı matrisi (hiçbir şey boşta kalmaz)

| Yeni alan | Bağlandığı sistemler |
|-----------|----------------------|
| Uyku borcu | enerji, iş verimi, illness, mood/depresyon, terfi, Director prompt, çöküş olayı, cihaz pozu |
| Yaş | uyku ihtiyacı, kişilik kayması, sağlık, emeklilik, doğal ölüm, DM sesi, doğum günü olayı |
| Meslek/kariyer | gelir, vardiya↔uyku, terfi↔mood, işten çıkarılma↔işsizlik↔ekonomi, DM/surf içeriği, hedef (`career_peak`) |
| Yaşam amacı | mood, depresyon/kriz, Director ağırlığı, ekonomi (`grand_purchase`), bond (`bond_goal`), tekil ürün kaydı, web profil |
| Enflasyon/vergi/piyasa | kira, gelir, yatırım, hedef fiyatı, kriz oranı, haber |
| Takvim/olaylar | iş ağırlığı, mood, katalog, surf, piyasa, sipariş |
| Hafıza bölümleri | Director retrieval, DM/surf bağlamı, web Anılar, doğum günü olayı |
| Evcil döngü | mood/uyum, veteriner gideri, yas→adopt kilidi, anı episode, hedonik |
| İlişki kırılması | open_loop, bond tavanı, sırdaş/DM tonu, doğum günü bond+1, unvan |
| Tekrar metrikleri | Director red/ipucu, report.json, açık konu yaşı, sipariş dağılımı |

### 13.10 Hafıza bölümleri, evcil döngüsü, ilişki, tekrar (L7) — tamamlandı (3 Ara 2026)

- **Hafıza:** günlük digest → haftalık özet (host rollup, Pazar) → **yıllık bölüm** (doğum günü, 1 LLM çağrısı, ≤400 karakter, K10). Retrieval: son digest + son 2 haftalık + son yıllık bölüm + yaşam amacı + 3 bond notu (sabit boyut). Web "Anılar" zaman çizelgesi.
- **Evcil yaşam döngüsü:** tür ve ad serbest; host bakım sınıfından ömür/mama/fiyat üretir; yavru/yetişkin/yaşlı; yaşa bağlı veteriner; doğal ölüm + ihmal; yas ≥5 gün; anılara kayıt.
- **İlişki:** bond ≥90 `sırdaş`; aynı gün iki `hurt` → çatışma açık konusu; 7 gün onarılmazsa bond tavanı 70; warm ile onarım; çiftin 1 satırlık ilişki unvanı LLM'den; doğum günü peer bond +1.
- **Tekrar metrikleri:** DM 3-gram (14 gün), ajanda atom benzerliği (7 gün), sipariş kategori yoğunluğu, açık konu yaşı → `report.json` eşikli. Director'a son 3 gün ipucu; birebir aynı ajanda 3 gün üst üste reddedilir. Ek kapı: son 3 günden herhangi biriyle atom imza Jaccard ≥ 0.85 ise `agenda_similar` reddi. Sabah bakımı + öğün + iş tekrarı eşiğin altındaysa serbest.

### 13.11 LLM bütçe etkisi

Yeni çağrılar: meslek (doğum + işsizlik), hedef (doğum/evre/bitiş), yıllık bölüm (her doğum gününde, agent başına ~0,033/gün), dünya haberi (~0,1–1/gün ortak). Beklenen artış ≈ 2–4 çağrı/gün; mevcut ~100/gün ve limit 400 içinde.

### 13.12 Onay bekleyen parametreler (varsayılanla ilerlenir)

1. Yaş hızı: **1 yaş = 30 gün** (karar verildi, 1 Ara 2026; takvim 1:1 kalır).
2. Yaşlılıktan doğal ölüm **var** (70+).
3. Tekil ürün çatışması (başkası alırsa hedef kaybedilir) **var**.
4. İşten çıkarılma **var**.
5. Yaşam amacı ölçütü dünya niceliğidir: kademe, para, bağ, katalog dakikası, sağlık, borç.
