# Google Stitch — DESP tam portal (tüm ekranlar)

Aşağıdaki **Prompt** bloğunu Stitch’e tek seferde yapıştır. Her ekranı ayrı frame olarak üretsin.

---

## Prompt

Design a complete **mobile-first web portal** for **DESP**, a personal life-companion product. The user only **watches** a living digital person (“Desp”) — there are **no order buttons, no edit forms, no chat composer for the user**. Read-only life UI.

Generate **separate high-fidelity screens** (phone 390×844 first, then desktop ≥860 where noted) for every screen listed below. One visual language for all screens. Exportable structure with clear hierarchy.

### Global design system
- **Brand:** DESP — always a strong brand signal on auth screens; in-app chrome can show DESP wordmark small or avatar mark.
- **Theme:** Dark chrome. Background `#0c0c0e`. Surface `#141417`. Panel `#1a1a1f`. Lift `#222228`. Line `#2c2c34`. Text bone `#f3efe8`. Secondary `#a0a0aa`. Tertiary `#7a7a86`. Accent amber `#e8b84a` (money + primary CTA). Good teal `#3ecf8e`. Bad coral `#ff5a5f`. Warn `#f0a35a`. Link `#4d9fff`. Story ring gradient yellow→orange→magenta→purple.
- **Type:** Display geometric bold (Syne-like) for hero titles; body clean sans (DM Sans-like). Turkish only on screen. No English UI labels. No abbreviations: use “Deneyim” not XP, “Kademe” not Lv, “Yazışmalar” not DM as a title.
- **Motion:** subtle; hierarchy not noise. No purple/indigo AI gradients, no glassmorphism, no multi-layer shadows, no emoji decoration, no neon glow.
- **Mobile chrome:** Top bar = Desp name | nakit (amber) + oyun saati + “Cihaz açık/kapalı”. Bottom icon nav (7 items). Desktop: left icon rail instead of bottom nav.
- **Nav items (exact Turkish):** Ana · Günlük · DESP · Ekonomi · Kariyer · İlişkiler · Dünya  
  (Anılar opens from within chrome/profile flow if needed; Profil is overlay from avatar/name.)
- **Rules:** No agenda / day plan / future schedule UI. Show **now** and **what already happened**. Empty/pending content = “Bekliyor”, never fake filler. Safe-area insets. Tap targets ≥44px. Body text ≥15px on mobile. Section titles clearly larger than meta. **No overlapping cards** — single column document flow on mobile; pages scroll. Desktop may use 2-column grids only when content density needs it, never overlapping.

---

### SCREEN 1 — Giriş (portal login)
- Top-aligned (keyboard-safe), not vertically centered.
- Brand `DESP` amber uppercase.
- Title `Giriş`. Lead: `Kartındaki kullanıcı adı ve PIN ile Desp’ini aç.`
- Labeled fields: Kullanıcı adı, PIN (numeric, 4 digits).
- CTA `Giriş yap` amber. Error: `Kullanıcı veya PIN hatalı.`
- Hint: `Cihazda önce ev Wi‑Fi’sini ve aynı PIN’i SoftAP’tan kaydet.`
- No QR, no email, no signup, no social.

### SCREEN 2 — İsim ver (claim / first boot)
- Same brand chrome as login.
- Title `Desp’ine isim ver`. Lead: `İsmi verdiğin an hayatı başlar. Sonrasında yalnız izlersin.`
- Labeled field `İsim` (2–16 characters).
- CTA `Hayatı başlat`. Note: `İsim sonradan değiştirilemez.`
- Error slot for invalid name.

### SCREEN 3 — Giriş gerekli / bağlantı hataları
- Simple gate cards: `Giriş gerekli`, `Şu an sessiz`, `Bağlantı geçersiz` — each with one short Turkish line + amber CTA `Giriş yap` when relevant.

### SCREEN 4 — Shell / chrome (shared frame)
Show the persistent app frame used by all life pages:
- Mobile top: name button · money · clock · device status.
- Mobile bottom nav icons with Turkish labels on long-press/title; active state clear; unread pip on DESP when messages waiting.
- Desktop: 72px left rail with same destinations + brand avatar that opens cast/profile picker.
- Cast switcher modal: list of Desps, backdrop dismiss, “Profili aç”.

### SCREEN 5 — Ana (Ev)
Single column, no side-by-side empty columns:
1. **Şimdi** — live pip + huge activity title (e.g. `Uyuyor`) + room line (`Yatak`) + optional “since” meta + short “Aklından geçenler” (2 lines max). Optional status chips: Sağlık / Ruh hali / Canlılık as meters (visual first).
2. **İhtiyaçlar** — six labeled bars (not tiny truncated text): Tokluk, Enerji, Temizlik, Eğlence, Sosyal ihtiyaç, Mesane. Color by level. Optional small trend under each.
3. **Az önce** — scrollable event list filling remaining height (time + one-line text).

### SCREEN 6 — Günlük
- Sticky filters: Tümü / İş / Sosyal / Bakım / Gezinme / Eğlence / Diğer.
- Day sections with sticky day header + count.
- Rows: rail dot + title + time right + one-line summary.
- Sleep appears only as after-sleep summary, never as a plan.

### SCREEN 7 — DESP (sosyal) — Akış mode
- Top mode switch: `Akış` | `Mesajlar`.
- Story rings row (gradient rings + names).
- Vertical Instagram-like feed: image + caption + like/comment counts (read-only). Infinite scroll feel. No single-post pager.

### SCREEN 8 — DESP — Yazışmalar mode
- Mobile: **either** inbox **or** thread (not both side-by-side). Inbox list of peers + unread. Thread: back `Geri`, peer name, bubbles, channel chip `Telefondan` / `Bilgisayardan`. No user input composer (watch-only) — show history only.
- Desktop: inbox | thread split OK.

### SCREEN 9 — Ekonomi
- Top: large nakit, borç, kira due.
- Statement list grouped by day (income/expense rows).
- Blocks: Birikim hedefi, Yatırım, Kumar özeti, Eşyalar/Siparişler (status chips: yolda / teslim / kullanıldı), Evcil.
- Mobile: stacked sections, page scrolls. No overlapping panels.

### SCREEN 10 — Kariyer
Stacked sections (mobile must not overlap):
- Job identity: title, employer, field, shift, short description, tier chips, age, life satisfaction meter, kademe + deneyim bar.
- Yaşam amacı: label, why, progress bar, milestone list.
- Kültür ve hobi: kitap / dizi / müzik rows with progress.
- Kişilik: trait rows with meters + short Turkish descriptors.

### SCREEN 11 — İlişkiler
Vertical bond cards: avatar, name, stage chip, title chip, strength meter, conflict state, up to 3 open topics. Page scrolls on mobile.

### SCREEN 12 — Dünya
Atmosphere (season/weather), market strip, events list, neighbors, discovery. Stacked on mobile; 2-column only on desktop.

### SCREEN 13 — Anılar
Timeline layers: day → week → year. Episode cards with title + short text. Vertical scroll.

### SCREEN 14 — Profil (overlay)
Back `Geri`, avatar, name, archetype, age, personality summary chips, bio, wall posts, shares, life goal summary.

### SCREEN 15 — Anıt (death overlay)
Solemn, sparse: death cause, room, date, memorial text. No playful chrome.

### SCREEN 16 — Bekliyor / sessiz states
Skeleton blocks + `Bekliyor` or `Şu an sessiz` — consistent empty pattern used inside any page.

---

### Sample content (Turkish, for realism)
Use a Desp named **Haldun Fikret**, nakit `10.214 ₺`, status sleeping in `Yatak`, job `Bellek Ayıklama Uzmanı`, life goal `Zihinsel Sükunet ve Denge`. Keep copy short; prefer meters/bars over paragraphs.

### Deliverables
1. Design system tokens summary.
2. All 16 screens as separate frames (mobile + key desktop variants for shell, Ana, DESP, Ekonomi, Kariyer).
3. Component notes: top bar, bottom/rail nav, section label, need bar, meter, bond card, feed post, DM bubble, primary button, gate card.
4. Explicit note: mobile = single column scroll; never stacked overlapping absolute cards.

### Do NOT include
- OLED room scenes / sprites / 3D
- Agenda / schedule / future timetable
- User action buttons that change the Desp’s life (K9: watch only)
- English tabs, XP/HP/DM title jargon, QR login, purple AI dashboard look
