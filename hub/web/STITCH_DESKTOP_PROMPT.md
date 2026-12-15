# Google Stitch — DESP Desktop (her sayfa)

Mobil set zaten onaylı. Bu prompt **yalnız desktop** (≥1280×800, ideal 1440×1024). Aynı “Warm Nocturnal Hardware” dilini kullan; mobil ekranları genişleterek bozma — gerçek desktop IA.

---

## Prompt

Design a complete **desktop web portal** for **DESP** (personal life companion). **Desktop only** — frame size **1440×1024** (also show 1280×800 variants if useful). Do **not** redesign mobile. Match the existing approved mobile visual language; expand layout for wide screens properly.

### Product rules (hard)
- User only **watches** a living Desp — read-only. No order buttons, no edit forms, no chat composer for the human user.
- Turkish UI only. No English tabs. No XP/HP/DM jargon — use Deneyim / Sağlık / Yazışmalar.
- No agenda / future schedule / day planner.
- Empty states = `Bekliyor`. Never fake filler.
- No purple AI gradients, glassmorphism, neon glow, emoji clutter, overlapping absolute cards.

### Design system (same as mobile — Warm Nocturnal Hardware)
- Colors: bg `#0c0c0e`, surface `#141417`, panel `#1a1a1f`, lift `#222228`, line `#2c2c34`, text `#f3efe8`, secondary `#a0a0aa`, tertiary `#7a7a86`, primary/amber `#e8b84a`, good `#3ecf8e`, bad `#ff5a5f`, warn `#f0a35a`, link `#4d9fff`, error `#ef7a6b`.
- Type: Syne for brand + headlines (28 / 22); DM Sans for body/labels (15 / 13 / 12).
- Radius: card 14px, control 10px. Borders 1px `#2c2c34`. No drop shadows.
- Subtle warm radial glow top-left on auth only; in-app uses flat dark chrome.

### Desktop chrome (shared on every life screen)
**Left rail 72px fixed:**
- Top: circular Desp avatar (opens cast/profile picker), amber ring when active.
- Divider.
- 7 icon buttons (exact order/titles): Ana · Günlük · DESP · Ekonomi · Kariyer · İlişkiler · Dünya.
- Active = amber icon + lift background. Unread pip amber on DESP.
- No bottom mobile nav on desktop.

**Top bar (full remaining width, sticky):**
- Left: `DESP` brand mark (amber uppercase tracking) · | · Desp name button + expand.
- Right: nakit amber (`10.214 ₺`) · oyun saati · green/red pip + `Cihaz açık` / `Cihaz kapalı`.
- Content max-width ~1120–1200px centered in the main column; horizontal padding 32px; vertical gap 24px between cards.

### Desktop layout principles
1. Use **intentional 2-column grids** where density helps — never stretch a single skinny mobile column in the middle of a huge empty black void.
2. Prefer `grid` with named areas; cards must **not overlap**; rows size to content or use internal scroll panels with clear max-height.
3. Viewport-fit pages (Ana, Günlük, DESP, Ekonomi, Kariyer): main column fills height under top bar; lists scroll **inside** panels, not endless page stretch when avoidable.
4. Keep generous card padding (24px). Hierarchy: headline-lg for primary state, headline-md for section titles.

---

Generate **separate desktop frames** for each screen:

### D1 — Shell / chrome empty
Rail + top bar + empty main with short note card: “İçerik alanı”. Cast picker modal open: list of Desps + CTA `Profili aç`.

### D2 — Ana (Ev) — CRITICAL
Two-column desktop board (not mobile stack stretched):
- **Left (~55–60%):**  
  1) **Şimdi** card — live pip, huge `Uyuyor`, amber room `Yatak`, thoughts box, 3 status meters (Sağlık / Ruh hali / Canlılık) in a row.  
  2) **Az önce** card below — fills remaining left height, internal scroll, time + one-line events.
- **Right (~40–45%):**  
  **İhtiyaçlar** card — full height, six need bars stacked (Tokluk, Enerji, Temizlik, Eğlence, Sosyal ihtiyaç, Mesane) with `%nn · Durum` and colored bars.
- No empty black side margins inside the content max-width; columns align top.

### D3 — Günlük
- Top sticky filter chips: Tümü / İş / Sosyal / Bakım / Gezinme / Eğlence / Diğer.
- Main journal panel max-width ~720–800px centered OR left-aligned in content well — day sticky headers + dense rows (dot · title · time right · one-line summary). Internal scroll. Comfortable line length (not full 1200px text width).

### D4 — DESP Akış
- Mode switch top: `Akış` | `Mesajlar`.
- Stories row full content width.
- Feed centered column ~600–680px (Instagram desktop feel) inside the shell; posts with image + caption + counts. Vertical scroll. Not a stretched ultra-wide post.

### D5 — DESP Yazışmalar
True desktop split:
- Left inbox ~320–360px (peer list, unread pips).
- Right thread flex-1 (header with peer + channel chip Telefondan/Bilgisayardan, bubble history).
- **No composer** (watch-only). Empty thread state: `Bir yazışma seç`.

### D6 — Ekonomi
Desktop bank layout:
- Top row: nakit / borç / kira cards in 3 columns.
- Below: **2 columns** — left statement (day-grouped ledger, internal scroll); right stack: Birikim, Yatırım, Kumar, Eşyalar/Siparişler (status chips), Evcil.
- No overlapping panels; clear grid gaps 24px.

### D7 — Kariyer — CRITICAL (fix mobile overlap pattern)
Stable **2×2 grid** under top bar, equal gaps, no overlap:
- Top-left: Job identity (title, employer, field, shift, description, tier chips, age, life satisfaction, kademe + deneyim).
- Top-right: Yaşam amacı (label, why, progress, milestones).
- Bottom-left: Kişilik trait meters (2-col trait grid inside).
- Bottom-right: Kültür ve hobi (kitap/dizi/müzik rows).
Each cell is a card with internal scroll if content overflows. **Never** absolute stack cards on top of each other.

### D8 — İlişkiler
Responsive card grid: 2 columns (≥1280) of bond cards (avatar, name, stage/title chips, strength meter, conflict, ≤3 topics). Page or panel scroll.

### D9 — Dünya
- Top: atmosphere + market strip full width.
- Below 2 columns: events list | neighbors + discovery.
Internal scrolls as needed.

### D10 — Anılar
Centered timeline well ~720px OR two-pane (year nav | episodes). Day→week→year layers. Vertical scroll.

### D11 — Profil overlay (desktop)
Modal/drawer centered max ~560–640px over dimmed shell (or full main column). Back `Geri`, avatar, name, archetype, chips, bio, wall, shares, life goal. Not a mobile sheet stuck left.

### D12 — Anıt overlay
Sparse memorial desktop: centered narrow column, solemn. Cause · room · date · text.

### D13 — Auth desktop (Giriş)
Same login card as mobile but on desktop canvas: warm radial atmosphere, content top-padded (~72px), card max-width 22rem **centered horizontally**, still top-aligned (not vertically centered in the middle of the screen). Title `Giriş`, fields, amber `Giriş yap`.

### D14 — Auth desktop (İsim ver)
Same pattern as D13 for claim: `Desp’ine isim ver`, field İsim, `Hayatı başlat`.

### D15 — Gate errors desktop
`Giriş gerekli` / `Şu an sessiz` / `Bağlantı geçersiz` as centered auth cards on atmosphere background.

### D16 — Bekliyor desktop
Shell + skeleton cards in Ana-like 2-col layout with `Bekliyor` labels.

---

### Sample content
Desp **Haldun Fikret**, nakit `10.214 ₺`, `Uyuyor` / `Yatak`, job `Bellek Ayıklama Uzmanı`, life goal `Zihinsel Sükunet ve Denge`. Short Turkish copy; meters over paragraphs.

### Deliverables
1. All D1–D16 as separate **desktop** frames (1440×1024).
2. Shared component callouts: desktop rail, desktop top bar, card, need bar, meter, bond card, feed column, DM split, auth card.
3. Explicit annotation on D2/D6/D7 grid areas so engineering can map CSS grid without overlap.
4. Do **not** output mobile frames in this batch.

### Anti-patterns
- Mobile bottom nav on desktop
- Single 390px-wide column floating in a sea of black
- Overlapping kariyer cards
- Ultra-wide unreadable text lines (>80ch)
- Three-column soup with no hierarchy
- English labels, QR, signup, purple dashboard look
