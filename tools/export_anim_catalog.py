#!/usr/bin/env python3
"""DESP OLED animasyon kataloğu — firmware sprite + oda + mekanik.

Çıktı: docs/animasyon-katalog.html (tek dosya, görseller gömülü).
Kaynak: include/agent_sprites.h, src/room_bitmaps.cpp, src/room_view.cpp,
        src/spots.cpp, data/catalog_v1.json
"""

from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "animasyon-katalog.html"

W, H = 20, 24
ROW = 3
FLOOR_Y = 63
OLED_W, OLED_H = 128, 64

RELIEF_TR = {
    "energy": "enerji",
    "fun": "eğlence",
    "social": "sosyal",
    "hunger": "açlık",
    "hygiene": "hijyen",
    "bladder": "mesane",
}

TOD_TR = {
    "Sleep": "uyku",
    "Fun": "eğlence",
    "Social": "sosyal",
    "Work": "iş / üretim",
    "Eat": "yemek",
    "Hygiene": "hijyen",
    "Transit": "geçiş",
    "None": "bakım / vurgu",
}

AI_TR = {
    "none": "yok",
    "chat": "yazışma",
    "surf": "bilgisayar gezinmesi",
}

LABEL_TR = {
    "uyu": "Uyku",
    "kestir": "Kestirme",
    "dinlen": "Dinlenme",
    "dizi": "Dizi izleme",
    "muzik": "Müzik",
    "tel*": "Telefonda yazışma",
    "scroll": "Telefonda kaydırma",
    "kitap": "Kitap okuma",
    "yatakta oku": "Yatakta okuma",
    "yatakta tel": "Yatakta telefon",
    "yatakta muzik": "Yatakta müzik",
    "giyin": "Giyinme",
    "pc*": "Bilgisayarda gezinme",
    "mail": "Posta",
    "ders": "Ders",
    "ye masa": "Masada yemek",
    "atistir": "Atıştırma",
    "yika": "Yıkanma",
    "dus": "Duş",
    "tuvalet": "Tuvalet",
    "pencere": "Pencereden bakma",
    "cam": "Camdan bakma",
    "egzersiz": "Egzersiz",
    "sehpa": "Sehpa",
    "kahve": "Kahve",
    "dolap": "Dolap",
    "komodin": "Komodin",
    "lamba": "Lamba",
    "salona": "Salona geçiş",
    "banyoya": "Banyoya geçiş",
    "yataga": "Yatağa geçiş",
    "hol": "Hole geçiş",
    "teslimat": "Teslimat",
    "Cizim": "Çizim",
    "Hikaye": "Hikâye yazma",
    "Turnuva": "Turnuva",
    "Bilmece": "Bilmece",
    "Urun bak": "Ürün bakma",
    "Masa topla": "Masa toplama",
    "Goz molasi": "Göz molası",
    "Sehpa sil": "Sehpa silme",
    "Yatak topla": "Yatak toplama",
    "Dolap ayik": "Dolap ayıklama",
    "Sudoku": "Sudoku",
    "Gunluk": "Günlük",
    "Foto arsiv": "Fotoğraf arşivi",
    "Ortak oyku": "Ortak öykü",
    "Nefes": "Nefes",
    "Dis fircala": "Diş fırçalama",
    "Cilt bakim": "Cilt bakımı",
    "Tirnak kes": "Tırnak kesme",
    "Lavabo sil": "Lavabo silme",
    "Disari": "Dışarı çıkma",
}

SPOTS = {
    "Bed": dict(room="Yatak", x=38, drop=7, facing=1, name="yatak"),
    "Night": dict(room="Yatak", x=60, drop=0, facing=1, name="komodin"),
    "Desk": dict(room="Salon", x=106, drop=-2, facing=1, name="masa-pc"),
    "Closet": dict(room="Yatak", x=114, drop=0, facing=1, name="dolap"),
    "Door": dict(room="Yatak", x=10, drop=0, facing=-1, name="kapı"),
    "Window": dict(room="Yatak", x=83, drop=0, facing=1, name="pencere"),
    "Lamp": dict(room="Yatak", x=14, drop=0, facing=-1, name="lamba"),
    "Sofa": dict(room="Salon", x=50, drop=6, facing=1, name="kanepe"),
    "Table": dict(room="Salon", x=70, drop=0, facing=1, name="sehpa"),
    "Sink": dict(room="Banyo", x=22, drop=0, facing=1, name="lavabo"),
    "Shower": dict(room="Banyo", x=102, drop=0, facing=1, name="duş"),
    "Toilet": dict(room="Banyo", x=65, drop=5, facing=1, name="tuvalet"),
    "SalonDoor": dict(room="Salon", x=10, drop=0, facing=-1, name="salon kapısı"),
    "SalonWindow": dict(room="Salon", x=88, drop=0, facing=1, name="salon penceresi"),
    "BanyoDoor": dict(room="Banyo", x=10, drop=0, facing=-1, name="banyo kapısı"),
    "HolYatak": dict(room="Hol", x=22, drop=0, facing=-1, name="hol-yatak kapısı"),
    "HolBanyo": dict(room="Hol", x=64, drop=0, facing=1, name="hol-banyo kapısı"),
    "HolSalon": dict(room="Hol", x=104, drop=0, facing=1, name="hol-salon kapısı"),
    "HolDis": dict(room="Hol", x=8, drop=0, facing=-1, name="dış kapı"),
}


def parse_bytes(block: str) -> list[int]:
    return [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", block)]


def parse_agent_sheets(text: str) -> dict[str, list[list[int]]]:
    sheets = {}
    for name, n in re.findall(
        r"static const uint8_t (kAgent\w+)\[(\d+)\]\[72\]", text
    ):
        m = re.search(
            rf"static const uint8_t {name}\[\d+\]\[72\] PROGMEM = \{{(.*?)^\}};",
            text,
            re.S | re.M,
        )
        if not m:
            raise SystemExit(f"sheet missing: {name}")
        frames_src = re.split(r"\{\s*//\s*\d+", m.group(1))[1:]
        frames = []
        for fr in frames_src:
            b = parse_bytes(fr)
            if len(b) != 72:
                raise SystemExit(f"{name} frame bytes {len(b)}")
            frames.append(b)
        if len(frames) != int(n):
            raise SystemExit(f"{name} expected {n} got {len(frames)}")
        sheets[name] = frames
    return sheets


def parse_rooms(text: str) -> dict[str, list[int]]:
    rooms = {}
    for key, arr in (
        ("Yatak", "kRoomBmp_yatak"),
        ("Salon", "kRoomBmp_salon"),
        ("Banyo", "kRoomBmp_banyo"),
        ("Hol", "kRoomBmp_hol"),
    ):
        m = re.search(
            rf"static const uint8_t {arr}\[1024\] PROGMEM = \{{(.*?)^\}};",
            text,
            re.S | re.M,
        )
        b = parse_bytes(m.group(1))
        if len(b) != 1024:
            raise SystemExit(f"{arr} bytes {len(b)}")
        rooms[key] = b
    return rooms


def pixel_on(frame: list[int], x: int, y: int) -> bool:
    if x < 0 or y < 0 or x >= W or y >= H:
        return False
    byte = frame[y * ROW + (x >> 3)]
    return bool(byte & (0x80 >> (x & 7)))


def decode_room(bmp: list[int]) -> Image.Image:
    im = Image.new("1", (OLED_W, OLED_H), 0)
    px = im.load()
    for y in range(OLED_H):
        for x in range(OLED_W):
            byte = bmp[y * 16 + (x >> 3)]
            if byte & (0x80 >> (x & 7)):
                px[x, y] = 1
    return im.convert("RGB")


def blit_agent(canvas: Image.Image, frame: list[int], left: int, top: int, flip: bool) -> None:
    px = canvas.load()
    on = []
    for y in range(H):
        for x in range(W):
            if not pixel_on(frame, x, y):
                continue
            bx = left + (W - 1 - x) if flip else left + x
            by = top + y
            on.append((bx, by))
    for bx, by in on:
        for oy in range(-1, 2):
            for ox in range(-1, 2):
                dx, dy = bx + ox, by + oy
                if 0 <= dx < OLED_W and 0 <= dy < OLED_H:
                    px[dx, dy] = (0, 0, 0)
    for bx, by in on:
        if 0 <= bx < OLED_W and 0 <= by < OLED_H:
            px[bx, by] = (255, 255, 255)


def blob(canvas: Image.Image, x0: int, y0: int, w: int, h: int) -> None:
    d = ImageDraw.Draw(canvas)
    d.rectangle([x0 - 1, y0 - 1, x0 + w, y0 + h], fill=(0, 0, 0))
    d.rectangle([x0, y0, x0 + w - 1, y0 + h - 1], fill=(255, 255, 255))


def draw_mask_prop(
    canvas: Image.Image,
    left: int,
    top: int,
    flip: bool,
    ox: int,
    oy: int,
    rows: tuple[str, ...],
) -> None:
    px = canvas.load()
    h, w = len(rows), len(rows[0])

    def bx(lx: int) -> int:
        return left + (W - 1 - lx) if flip else left + lx

    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != "#":
                continue
            dx, dy = bx(ox + x), top + oy + y
            for hy in range(-1, 2):
                for hx in range(-1, 2):
                    xx, yy = dx + hx, dy + hy
                    if 0 <= xx < OLED_W and 0 <= yy < OLED_H:
                        px[xx, yy] = (0, 0, 0)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            dx, dy = bx(ox + x), top + oy + y
            if 0 <= dx < OLED_W and 0 <= dy < OLED_H:
                px[dx, dy] = (255, 255, 255) if ch == "#" else (0, 0, 0)


def draw_prop(canvas: Image.Image, pose: str, prop: str, holding: bool, left: int, top: int, flip: bool, bob: int) -> None:
    def sx(lx: int) -> int:
        return left + (W - 1 - lx) if flip else left + lx

    if holding:
        blob(canvas, sx(16), top + 11, 5, 6)
    p = prop
    if pose == "Lie":
        p = "None"
    if p == "None" and pose in ("SitEatFront", "SitEatSide"):
        p = "Food"
    if p == "None":
        return
    if p == "Food":
        side = pose in ("SitEatSide", "SitSide")
        blob(canvas, sx(16 if side else 15), top + 5 + ((bob // 14) & 1), 4, 3)
    elif p == "Book":
        draw_mask_prop(
            canvas, left, top, flip, 4, 13,
            (
                ".##......##.",
                "#.########.#",
                "#.########.#",
                "#.########.#",
                "#.##.##.##.#",
                "####.##.####",
                "..##....##..",
                "....####....",
            ),
        )
    elif p == "Phone":
        draw_mask_prop(
            canvas, left, top, flip, 8, 12,
            ("####", "#..#", "#..#", "#..#", "#..#", "####"),
        )


def draw_shower(canvas: Image.Image, bob: int) -> None:
    hx = SPOTS["Shower"]["x"]
    hy = 24
    px = canvas.load()
    for i in range(14):
        x = hx - 4 + ((bob * 3 + i * 5) % 16)
        y = hy + ((bob * 2 + i * 7) % 28)
        if 0 <= x < OLED_W and 0 <= y < OLED_H:
            px[x, y] = (255, 255, 255)
            if ((i + bob) & 1) and x + 1 < OLED_W:
                px[x + 1, y] = (255, 255, 255)
    for i in range(6):
        x = hx - 6 + ((bob + i * 11) % 18)
        y = hy + 8 + ((bob // 2 + i * 6) % 20)
        if 1 <= x < OLED_W - 1 and 1 <= y < OLED_H - 1:
            px[x, y - 1] = (255, 255, 255)
            px[x - 1, y] = (255, 255, 255)
            px[x + 1, y] = (255, 255, 255)
            px[x, y + 1] = (255, 255, 255)


def hol_handle(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 37, 1, 40], fill=(255, 255, 255))
    d.line([(2, 38), (4, 38)], fill=(255, 255, 255))


def pose_frame(sheets: dict, pose: str, bob: int) -> list[int] | None:
    if pose == "Walk":
        return sheets["kAgentWalk"][(bob // 2) % 8]
    if pose == "SitFront":
        return sheets["kAgentSit"][(bob // 12) % 2]
    if pose == "SitCompact":
        return sheets["kAgentSitToilet"][(bob // 12) % 2]
    if pose == "SitSide":
        return sheets["kAgentSitType"][(bob // 12) % 2]
    if pose == "SitEatFront":
        return sheets["kAgentSitEat"][(bob // 12) % 2]
    if pose == "SitEatSide":
        return sheets["kAgentEatDesk"][(bob // 12) % 2]
    if pose == "Lie":
        return sheets["kAgentLie"][(bob // 10) % 4]
    if pose == "Use":
        return sheets["kAgentUse"][(bob // 4) % 4]
    if pose == "Wash":
        return sheets["kAgentWash"][(bob // 4) % 4]
    if pose == "Look":
        return sheets["kAgentIdle"][(bob // 6) % 8]
    if pose == "Idle":
        return sheets["kAgentIdle"][(bob // 4) % 8]
    if pose == "Shower":
        return None
    return sheets["kAgentIdle"][0]


def should_flip(pose: str, facing: int) -> bool:
    no_flip = pose in ("SitFront", "SitCompact", "SitEatFront", "SitEatSide", "Look")
    return (not no_flip) and facing < 0


def compose_scene(
    rooms: dict[str, Image.Image],
    sheets: dict,
    room: str,
    x: int,
    pose: str,
    prop: str = "None",
    facing: int = 1,
    drop: int = 0,
    holding: bool = False,
    bob: int = 0,
    package: bool = False,
    dead: bool = False,
    away: bool = False,
    away_place: str = "",
) -> Image.Image:
    canvas = rooms[room].copy()
    d = ImageDraw.Draw(canvas)
    if dead:
        px = canvas.load()
        for y in range(OLED_H):
            for xx in range(y & 1, OLED_W, 2):
                px[xx, y] = (0, 0, 0)
        fy = 58
        d.line([(40, fy), (88, fy)], fill=(255, 255, 255))
        cx, cy, r = 64, fy - 10, 6
        px = canvas.load()
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    if 0 <= xx < OLED_W and 0 <= yy < OLED_H:
                        px[xx, yy] = (255, 255, 255)
        d.rectangle([58, fy - 4, 69, fy - 1], fill=(255, 255, 255))
        return canvas
    if away:
        if room == "Hol":
            hol_handle(canvas)
        d.rectangle([18, 22, 109, 45], fill=(0, 0, 0), outline=(255, 255, 255))
        try:
            font = ImageFont.load_default()
        except Exception:
            font = None
        d.text((28, 24), "Disarida", fill=(255, 255, 255), font=font)
        if away_place:
            d.text((28, 34), away_place[:12], fill=(255, 255, 255), font=font)
        return canvas

    if pose == "Shower":
        draw_shower(canvas, bob)
    else:
        src = pose_frame(sheets, pose, bob)
        flip = should_flip(pose, facing)
        feet = FLOOR_Y
        top = feet - H + 1 - drop
        if top < 0:
            top = 0
        left = x - W // 2
        if left < 1:
            left = 1
        if left > OLED_W - W - 1:
            left = OLED_W - W - 1
        blit_agent(canvas, src, left, top, flip)
        draw_prop(canvas, pose, prop, holding, left, top, flip, bob)

    if room == "Hol":
        hol_handle(canvas)
        if package:
            d.rectangle([12, 44, 21, 51], fill=(255, 255, 255), outline=(0, 0, 0))
            d.line([(12, 48), (21, 48)], fill=(0, 0, 0))
    return canvas


def sprite_rgba(frame: list[int], scale: int = 8, flip: bool = False) -> Image.Image:
    im = Image.new("RGB", (W, H), (0, 0, 0))
    px = im.load()
    for y in range(H):
        for x in range(W):
            if pixel_on(frame, x, y):
                px[W - 1 - x if flip else x, y] = (255, 255, 255)
    return im.resize((W * scale, H * scale), Image.NEAREST)


def sheet_image(frames: list[list[int]], scale: int = 8, gap: int = 8, labels: bool = True) -> Image.Image:
    fw, fh = W * scale, H * scale
    n = len(frames)
    pad_top = 16 if labels else 0
    im = Image.new("RGB", (n * fw + (n + 1) * gap, fh + gap * 2 + pad_top), (18, 18, 18))
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default()
    for i, fr in enumerate(frames):
        x = gap + i * (fw + gap)
        y = gap + pad_top
        im.paste(sprite_rgba(fr, scale), (x, y))
        if labels:
            d.text((x, 2), str(i), fill=(180, 180, 180), font=font)
    return im


def master_sheet(anims: list[tuple[str, list[list[int]]]], scale: int = 6) -> Image.Image:
    fw, fh = W * scale, H * scale
    gap = 6
    label_w = 92
    row_h = fh + gap
    im = Image.new(
        "RGB",
        (label_w + 8 * (fw + gap) + gap, len(anims) * row_h + gap),
        (12, 12, 12),
    )
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default()
    for r, (name, frames) in enumerate(anims):
        y = gap + r * row_h
        d.text((6, y + fh // 2 - 4), name, fill=(210, 210, 210), font=font)
        for i, fr in enumerate(frames):
            x = label_w + i * (fw + gap)
            im.paste(sprite_rgba(fr, scale), (x, y))
    return im


def scale_oled(im: Image.Image, s: int = 4) -> Image.Image:
    return im.resize((OLED_W * s, OLED_H * s), Image.NEAREST)


def crop_agent(scene: Image.Image, x: int, drop: int, pose: str) -> Image.Image:
    if pose == "Shower":
        left = max(0, SPOTS["Shower"]["x"] - 16)
        top = 16
        box = (left, top, min(OLED_W, left + 32), min(OLED_H, top + 40))
    else:
        top = FLOOR_Y - H + 1 - drop
        if top < 0:
            top = 0
        left = x - W // 2 - 4
        if left < 0:
            left = 0
        box = (left, max(0, top - 4), min(OLED_W, left + W + 10), min(OLED_H, top + H + 6))
    crop = scene.crop(box)
    return crop.resize((crop.width * 6, crop.height * 6), Image.NEAREST)


def png_b64(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def pose_for_atom(verb: str, spot: str) -> tuple[str, int, str]:
    sp = SPOTS[spot]
    drop = 0
    if verb == "Sleep":
        return "Lie", sp["drop"], "None"
    if verb == "Eat":
        pose = "SitEatSide" if spot == "Desk" else "SitEatFront"
        return pose, sp["drop"], "Food"
    if verb == "SitUse":
        if spot == "Desk":
            pose = "SitSide"
        elif spot == "Toilet":
            pose = "SitCompact"
        else:
            pose = "SitFront"
        return pose, sp["drop"], "keep"
    if verb == "StandUse":
        if spot == "Shower":
            pose = "Shower"
        elif spot == "Sink":
            pose = "Wash"
        elif spot in ("Window", "SalonWindow"):
            pose = "Look"
        else:
            pose = "Use"
        return pose, drop, "None"
    if verb == "Take":
        return "Use", 0, "None"
    if verb == "GoRoom":
        return "Use", 0, "None"
    return "Idle", 0, "None"


def mechanics(atom: dict) -> str:
    bits = []
    tod = TOD_TR.get(atom.get("tod", "None"), atom.get("tod", ""))
    if tod:
        bits.append(tod)
    relief = atom.get("relief") or {}
    if relief:
        parts = [f"{RELIEF_TR.get(k, k)} +{v}" for k, v in relief.items()]
        bits.append("ihtiyaç: " + ", ".join(parts))
    else:
        bits.append("ihtiyaç etkisi yok")
    ai = atom.get("ai", "none")
    if ai != "none":
        bits.append("oturum: " + AI_TR.get(ai, ai))
    role = atom.get("role", "primary")
    bits.append("rol: " + ("ana" if role == "primary" else "vurgu"))
    return " · ".join(bits)


def html_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def main() -> None:
    sprites_h = (ROOT / "include" / "agent_sprites.h").read_text()
    rooms_cpp = (ROOT / "src" / "room_bitmaps.cpp").read_text()
    catalog = json.loads((ROOT / "data" / "catalog_v1.json").read_text())
    sheets = parse_agent_sheets(sprites_h)
    room_bytes = parse_rooms(rooms_cpp)
    rooms = {k: decode_room(v) for k, v in room_bytes.items()}

    anim_meta = [
        ("idle", "kAgentIdle", "Ayakta bekleme", "Tüm odalar", "Serbest dolaşma, kapı arası, bakışın tabanı. 8 kare."),
        ("walk", "kAgentWalk", "Yürüme", "Tüm odalar", "Oda içi hedefe yürüme ve oda geçişinden önce kapıya yürüme. 8 kare, yön çevirilir."),
        ("sit-front", "kAgentSit", "Önden oturma", "Yatak, Salon", "Kanepe ve yatak kenarı oturuşu. Ekranda ilk 2 kare nefes olarak döner."),
        ("sit-compact", "kAgentSitToilet", "Kompakt oturma", "Banyo", "Tuvalet. Ekranda ilk 2 kare döner."),
        ("sit-type", "kAgentSitType", "Yan oturup yazma", "Salon", "Bilgisayar masası. Ekranda ilk 2 kare döner."),
        ("sit-eat", "kAgentSitEat", "Önden yemek", "Salon", "Kanepe atıştırması. El ağızda + yemek cismi."),
        ("eat-desk", "kAgentEatDesk", "Masada yemek", "Salon", "PC masasında yan oturup yeme. El ağızda + yemek cismi."),
        ("lie", "kAgentLie", "Uzanma / uyku", "Yatak, Salon", "Yatakta uyku ve kanepede kestirme. 4 kare nefes."),
        ("wash", "kAgentWash", "Lavabo", "Banyo", "İki el lavaboda. Yıkanma, diş, cilt, tırnak, lavabo silme."),
        ("use", "kAgentUse", "Ayakta kullanma", "Tüm odalar", "Kapı, dolap, lamba, sehpa, toplama, teslimatta eğilme."),
        ("use-up", "kAgentUseUp", "Kollar yukarı (kullanılmıyor)", "—", "Dosyada 4 kare var; canlı OLED çizimi bu sheet’i hiç seçmiyor."),
    ]

    master = master_sheet([(a[0], sheets[a[1]]) for a in anim_meta], scale=5)

    room_previews = {name: scale_oled(im, 4) for name, im in rooms.items()}

    # Unique visual scenes keyed later from catalog
    scene_groups: dict[tuple, dict] = {}

    def add_group(key, meta, scene_im):
        g = scene_groups.setdefault(key, {"meta": meta, "atoms": [], "img": scene_im})
        return g

    # Ambient: idle + walk in each room
    ambient_html = []
    for room in ("Yatak", "Salon", "Banyo", "Hol"):
        idle = compose_scene(rooms, sheets, room, 64, "Idle", facing=1, bob=0)
        walk = compose_scene(rooms, sheets, room, 40, "Walk", facing=1, bob=0)
        walk_l = compose_scene(rooms, sheets, room, 88, "Walk", facing=-1, bob=2)
        dead = compose_scene(rooms, sheets, room, 64, "Idle", dead=True)
        ambient_html.append(
            f"""
            <article class="card">
              <h3>{room} — ortak gövde sahneleri</h3>
              <p class="mech">Mekanik: Presence. Karakter odada görünür kalır. Ölüm anı aynı odada DeadFloor olur.</p>
              <div class="scenes">
                <figure><img src="{png_b64(scale_oled(idle))}" alt=""/><figcaption>idle · ayakta bekleme</figcaption></figure>
                <figure><img src="{png_b64(scale_oled(walk))}" alt=""/><figcaption>walk · sağa yürüme</figcaption></figure>
                <figure><img src="{png_b64(scale_oled(walk_l))}" alt=""/><figcaption>walk · sola (ayna)</figcaption></figure>
                <figure><img src="{png_b64(scale_oled(dead))}" alt=""/><figcaption>ölüm · DeadFloor</figcaption></figure>
              </div>
            </article>
            """
        )

    away = compose_scene(rooms, sheets, "Hol", 64, "Idle", away=True, away_place="Park")
    shower_frames = [
        scale_oled(compose_scene(rooms, sheets, "Banyo", 102, "Shower", bob=b))
        for b in (0, 4, 8, 12)
    ]

    atoms_by_room: dict[str, list] = {r: [] for r in ("Yatak", "Salon", "Banyo", "Hol")}

    for atom in catalog["atoms"]:
        spot = atom["spot"]
        sp = SPOTS[spot]
        room = sp["room"]
        verb = atom["verb"]
        pose, drop, prop_mode = pose_for_atom(verb, spot)
        prop = atom.get("prop", "None") if prop_mode == "keep" else prop_mode
        if verb == "Eat":
            prop = "Food"
        holding = verb == "Take"
        package = verb == "Take"
        label = LABEL_TR.get(atom["label"], atom["label"])
        mech = mechanics(atom)
        key = (room, spot, pose, prop, holding, package, verb == "GoRoom")
        scene = compose_scene(
            rooms,
            sheets,
            room,
            sp["x"],
            pose,
            prop=prop,
            facing=sp["facing"],
            drop=drop,
            holding=holding,
            package=package,
            bob=0,
        )
        g = add_group(
            key,
            {
                "room": room,
                "spot": sp["name"],
                "pose": pose,
                "prop": prop,
                "verb": verb,
                "drop": drop,
            "x": sp["x"],
            },
            scale_oled(scene),
        )
        g["crop"] = crop_agent(scene, sp["x"], drop, pose)
        g["atoms"].append(
            {
                "id": atom["id"],
                "label": label,
                "mech": mech,
                "verb": verb,
            }
        )
        atoms_by_room[room].append(atom)

    # disari continues into away
    pose_sheet_name = {
        "Idle": "kAgentIdle",
        "Walk": "kAgentWalk",
        "SitFront": "kAgentSit",
        "SitCompact": "kAgentSitToilet",
        "SitSide": "kAgentSitType",
        "SitEatFront": "kAgentSitEat",
        "SitEatSide": "kAgentEatDesk",
        "Lie": "kAgentLie",
        "Use": "kAgentUse",
        "Wash": "kAgentWash",
        "Look": "kAgentIdle",
        "Shower": None,
    }

    pose_tr = {
        "Idle": "idle — ayakta",
        "Walk": "walk — yürüme",
        "SitFront": "sit-front — önden otur",
        "SitCompact": "sit-compact — kompakt otur",
        "SitSide": "sit-type — yan yazma",
        "SitEatFront": "sit-eat — önden yemek",
        "SitEatSide": "eat-desk — masada yemek",
        "Lie": "lie — uzan / uyu",
        "Use": "use — ayakta kullan",
        "Wash": "wash — lavabo",
        "Look": "look — idle sheet ile bakış",
        "Shower": "shower — karakter yok, su efekti",
    }
    prop_tr = {"None": "cisim yok", "Food": "yemek", "Book": "kitap", "Phone": "telefon"}
    verb_tr = {
        "Sleep": "uyku",
        "SitUse": "oturarak kullanma",
        "StandUse": "ayakta kullanma",
        "Eat": "yemek",
        "Take": "teslim alma",
        "GoRoom": "oda geçişi",
    }

    anim_cards = []
    for sid, arr, title, rooms_s, note in anim_meta:
        frames = sheets[arr]
        played = frames
        play_note = ""
        if arr in ("kAgentSit", "kAgentSitToilet", "kAgentSitType", "kAgentSitEat", "kAgentEatDesk"):
            played = frames[:2]
            play_note = " Canlı oyunda yalnızca kare 0 ve 1 oynar; 2 ve 3 dosyada durur."
        strip = sheet_image(frames, scale=8)
        anim_cards.append(
            f"""
            <article class="card" id="{sid}">
              <h3>{html_escape(title)} <code>{sid}</code></h3>
              <p class="mech">Odalar: {html_escape(rooms_s)}</p>
              <p>{html_escape(note + play_note)}</p>
              <p class="tiny">Sheet: {len(frames)} kare · her kare 20×24 piksel · 1-bit · satır {sid}</p>
              <img class="sheet" src="{png_b64(strip)}" alt="{sid} sprite sheet"/>
            </article>
            """
        )

    room_sections = []
    for room in ("Yatak", "Salon", "Banyo", "Hol"):
        groups = [g for k, g in scene_groups.items() if g["meta"]["room"] == room]
        blocks = []
        for g in groups:
            m = g["meta"]
            sheet_key = pose_sheet_name[m["pose"]]
            if sheet_key:
                strip = png_b64(sheet_image(sheets[sheet_key], scale=6))
                strip_html = f'<img class="sheet" src="{strip}" alt=""/>'
            elif m["pose"] == "Shower":
                strip_html = "".join(
                    f'<img class="oled-sm" src="{png_b64(fr)}" alt=""/>' for fr in shower_frames
                )
            else:
                strip_html = ""
            lis = "".join(
                f"<li><strong>{html_escape(a['label'])}</strong> <code>{html_escape(a['id'])}</code>"
                f"<br/><span class='mech'>{html_escape(a['mech'])}</span></li>"
                for a in g["atoms"]
            )
            extra = ""
            if any(a["id"] == "disari" for a in g["atoms"]):
                extra = (
                    f'<figure><img src="{png_b64(scale_oled(away))}" alt=""/>'
                    "<figcaption>sonrası: ev boş, Dışarıda yazısı</figcaption></figure>"
                )
            blocks.append(
                f"""
                <article class="card">
                  <h3>{html_escape(room)} · {html_escape(m['spot'])} · {html_escape(pose_tr[m['pose']])}</h3>
                  <p><strong>Animasyon:</strong> {html_escape(pose_tr[m['pose']])}
                     · <strong>Cisim:</strong> {html_escape(prop_tr.get(m['prop'], m['prop']))}
                     · fiil {html_escape(verb_tr.get(m['verb'], m['verb']))}</p>
                  <div class="scenes">
                    <figure><img src="{png_b64(g['img'])}" alt=""/><figcaption>{html_escape(room)} içinde, 128×64</figcaption></figure>
                    <figure><img class="crop" src="{png_b64(g['crop'])}" alt=""/><figcaption>karakter yakın plan</figcaption></figure>
                    {extra}
                  </div>
                  <div class="stripwrap">{strip_html}</div>
                  <p class="tiny">Bu görünümü paylaşan etkinlikler ve mekanikleri:</p>
                  <ul class="acts">{lis}</ul>
                </article>
                """
            )
        room_sections.append(
            f"""
            <section id="oda-{room.lower()}">
              <h2>Oda: {room}</h2>
              <figure class="roomfig">
                <img src="{png_b64(room_previews[room])}" alt="{room}"/>
                <figcaption>{room} arka planı — firmware 128×64 1-bit</figcaption>
              </figure>
              {''.join(blocks)}
            </section>
            """
        )

    prompt = """DESP OLED sprite üretimi — kısıtlar
- Ekran: 128×64, 1-bit (siyah zemin, beyaz piksel). Karakter ayrı katman.
- Karakter karesi: 20×24 piksel, silüet, yüz yok, kıyafet detayı yok.
- Her animasyon yatay sprite sheet: kareler soldan sağa, eşit 20×24 hücre.
- Sheet adları ve kare sayıları:
  idle 8, walk 8, sit-front 4, sit-compact 4, sit-type 4, sit-eat 4, eat-desk 4,
  lie 4, wash 4, use 4. (use-up 4 şu an çizilmiyor.)
- Oturma sheet’lerinde canlı oyun ilk 2 kareyi nefes olarak kullanır; 4 kare üret.
- Duş: karakter görünmez; banyo sağında su + köpük parçacığı.
- Pencere/cam/egzersiz: ayrı Look sheet yok; idle gövde kullanılır. Yeni sette Look için ayrı sheet istenebilir.
- El cisimleri gövde dışında küçük blok: yemek 4×3, kitap 8×5, telefon 4×6, teslimat kutusu 5×6.
- Odalar: Yatak, Salon, Banyo, Hol. Karakter ayak çizgisi y=63; oturma drop ile yukarı/aşağı kayar.
- Yeni çizimler aynı mekaniği okutmalı: uyku uzanır, PC yan oturur yazar, tuvalet kompakt oturur, lavabo iki el, yemek eli ağıza götürür.
- Referans görseller bu dosyadaki sheet ve oda sahneleridir. Stil: 1-bit OLED silüet.
"""

    html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>DESP animasyon kataloğu — sprite sheet + oda + mekanik</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ margin:0; background:#0c0c0e; color:#e8e4dc; font: 15px/1.45 ui-sans-serif, system-ui, sans-serif; }}
  header, nav, main {{ max-width: 1100px; margin: 0 auto; padding: 20px 22px; }}
  h1 {{ font-size: 1.45rem; margin: 0 0 8px; }}
  h2 {{ font-size: 1.15rem; margin: 36px 0 12px; border-bottom: 1px solid #2a2a30; padding-bottom: 6px; }}
  h3 {{ font-size: 1rem; margin: 0 0 8px; }}
  p {{ color:#b7b3aa; }}
  a {{ color:#d7c39a; }}
  nav {{ display:flex; flex-wrap:wrap; gap:10px 16px; padding-top:0; }}
  code {{ color:#d7c39a; font-size: .86em; }}
  .lead {{ max-width: 72ch; }}
  .card {{ background:#16161a; border:1px solid #2a2a30; padding:14px 14px 10px; margin: 12px 0; }}
  .mech {{ color:#d7c39a; }}
  .tiny {{ font-size: .82rem; color:#8b877e; }}
  img {{ image-rendering: pixelated; background:#000; }}
  img.sheet {{ display:block; max-width:100%; height:auto; margin: 8px 0; }}
  img.oled-sm {{ width: 256px; height:auto; margin: 4px; }}
  .scenes {{ display:flex; flex-wrap:wrap; gap:10px; }}
  figure {{ margin:0; }}
  figure img {{ width: 384px; max-width:100%; height:auto; display:block; }}
  figure img.crop {{ width: auto; max-height: 220px; }}
  figcaption {{ font-size:.78rem; color:#8b877e; margin-top:4px; }}
  .roomfig img {{ width: 512px; }}
  ul.acts {{ margin: 6px 0 8px 18px; padding:0; }}
  ul.acts li {{ margin: 0 0 8px; }}
  pre {{ white-space: pre-wrap; background:#111114; border:1px solid #2a2a30; padding:12px; color:#ddd; font-size:.82rem; }}
  .note {{ border-left: 3px solid #d7c39a; padding-left: 10px; }}
</style>
</head>
<body>
<header>
  <h1>DESP animasyon kataloğu</h1>
  <p class="lead">Cihazdaki bütün gövde animasyonları, odalarıyla ve hangi yaşam mekaniğini gösterdikleriyle. Kaynak: firmware sprite’ları ve oda bitmap’leri. Bu dosya başka bir modele yeni sprite ürettirmek için referanstır.</p>
  <p class="note">Karakter 20×24 silüet. Oda 128×64. Birçok etkinlik aynı pozu paylaşır; mekanik farkı çoğu zaman eldeki cisim (telefon, kitap, yemek) veya odadaki eşyadır.</p>
</header>
<nav>
  <a href="#uret">Üretim notu</a>
  <a href="#sheet">Ana sheet</a>
  <a href="#anim">Animasyonlar</a>
  <a href="#oda-yatak">Yatak</a>
  <a href="#oda-salon">Salon</a>
  <a href="#oda-banyo">Banyo</a>
  <a href="#oda-hol">Hol</a>
  <a href="#ortak">Ortak sahneler</a>
</nav>
<main>
  <section id="uret">
    <h2>Başka modele verilecek üretim notu</h2>
    <pre>{html_escape(prompt)}</pre>
  </section>

  <section id="sheet">
    <h2>Ana sprite sheet</h2>
    <p>Satırlar animasyon, sütunlar kare. Kaynak <code>include/agent_sprites.h</code>.</p>
    <img class="sheet" src="{png_b64(master)}" alt="DESP ana sprite sheet"/>
  </section>

  <section id="anim">
    <h2>Animasyon sheet’leri</h2>
    {''.join(anim_cards)}
    <article class="card" id="shower-fx">
      <h3>Duş efekti <code>shower</code></h3>
      <p class="mech">Oda: Banyo · Mekanik: hijyen (duş, hijyen +75)</p>
      <p>Karakter çizilmez. Duş başlığı civarında su damlası ve köpük döner.</p>
      <div>{''.join(f'<img class="oled-sm" src="{png_b64(fr)}" alt=""/>' for fr in shower_frames)}</div>
    </article>
    <article class="card">
      <h3>El cisimleri</h3>
      <p>Telefon: sosyal / eğlence oturumları. Kitap: okuma ve ders. Yemek: açlık. Teslimat kutusu: sipariş alma; karakter kutuyu tutar, holde kapıda paket durur.</p>
    </article>
  </section>

  {''.join(room_sections)}

  <section id="ortak">
    <h2>Ortak sahneler — her odada</h2>
    <p>Yürüme, bekleme ve ölüm odadan bağımsız gövde animasyonudur; arka plan değişir.</p>
    {''.join(ambient_html)}
    <article class="card">
      <h3>Dışarıda</h3>
      <p class="mech">Mekanik: geçiş / dışarı çıkma. Karakter kaybolur, oda boş kalır, kısa yer yazısı görünür.</p>
      <figure><img src="{png_b64(scale_oled(away))}" alt=""/><figcaption>Hol boş + Dışarıda</figcaption></figure>
    </article>
  </section>
</main>
</body>
</html>
"""
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    print("sheets:", ", ".join(f"{k}:{len(v)}" for k, v in sheets.items()))
    print("scene groups:", len(scene_groups), "atoms:", len(catalog["atoms"]))


if __name__ == "__main__":
    main()
