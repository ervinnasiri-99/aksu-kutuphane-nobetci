# Windows 11 Öğrenci İstemcisi (`client-agent/`)

Bu dizin **Codex (2. PC)** tarafından paralel olarak geliştirilecek Windows 11 öğrenci istemcisine ayrılmıştır.

- Tam haberleşme sözleşmesi: [`../docs/PROTOCOL.md`](../docs/PROTOCOL.md)
- Görev listesi ve çalışma kuralları: [`../AGENTS.md`](../AGENTS.md)

## Özet Kapsam
1. `service/watchdog_service.py` — Kiosk sürecini koruyan Windows Servisi (`SYSTEM`)
2. `agent/ws_client.py` — UDP Auto-Discovery (`50999`) + WebSocket `/ws/agent/{pc_id}` + 5 sn heartbeat
3. `agent/kiosk_ui.py` & `ui/` — LUMOS koyu tema kilit ekranı + sağ üst sürüklenebilir mini widget
4. `agent/hardening.py` & `agent/anti_tamper.py` — Kiosk kilidi + Acil Yönetici PIN'i + zararsız eğlenceli anti-tamper uyarı ekranı ve sunucuya alarm
5. `agent/screen_share.py` — Büyük `"EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR"` popup uyarılı canlı ekran akışı
6. `agent/usb_guard.py` — Varsayılan Salt-Okunur (`WriteProtect=1`) + `.exe` engeli + nöbetçi onayıyla geçici yazma izni
7. `agent/cleanup.py` & `agent/power.py` — Gün sonu temizliği, güç/kilit ve uygulama sonlandırma komutları
