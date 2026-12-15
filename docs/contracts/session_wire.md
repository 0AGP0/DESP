# Session wire (M7) — ürün kilidine göre

Session pack **web uygulamasına** aittir (K2).  
Cihaz pencerelerinde chat balonu / “kahve?” satırı **yok**.

## Host pack

`docs/contracts/session.schema.json` — `surf_lines` / `chat_turns`.  
**İçerik kuralı (K4):** yalnızca online yazışma / surf. Fiziki buluşma, mekan randevusu yasak.

## Cihaz

`#SES` USB yolu şu an **dev/test** kalıntısı olabilir; ürün yolunda session → hub → **web**.  
ESP32: `tel_chat` / `pc_surf` yalnız **pose/animasyon**.

## Akış (hedef)

1. Session Writer → pack  
2. Hub saklar  
3. Web `SessionView` gösterir  
4. Cihaz pencerelerinde değişiklik yok (agent telefona/pc’ye oturmuş görünür)
