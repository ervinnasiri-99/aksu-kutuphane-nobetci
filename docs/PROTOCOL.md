# Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi Protokol Sözleşmesi (`PROTOCOL.md`)

Bu belge `server/`, `admin-ui/` ve `client-agent/` arasındaki kesin haberleşme sözleşmesini tanımlar.

---

## 1. Ağ Keşfi (UDP Auto-Discovery)

MEB/Fatih DHCP ortamında Nöbetçi PC'nin IP adresi değişebileceği için:
- **Sunucu** UDP `50999` portunu dinler.
- **Öğrenci İstemcisi**, `255.255.255.255:50999` adresine şu JSON paketini yayınlar:
  ```json
  { "type": "AKSU_DISCOVER", "pc_id": "PC-01", "version": "1.0.0" }
  ```
- **Sunucu** şu yanıtı döner:
  ```json
  { "type": "AKSU_SERVER_HERE", "http_port": 8080, "ws_path": "/ws/agent/{pc_id}", "server_name": "Aksu Uçak Bakım Teknolojileri MTAL" }
  ```

---

## 2. Agent WebSocket Protokolü (`/ws/agent/{pc_id}`)

Bağlantı URL'si: `ws://<SERVER_IP>:8080/ws/agent/PC-01` (`Authorization: Bearer <AGENT_SHARED_SECRET>` başlığı önerilir; geriye dönük uyumluluk için `?token=<AGENT_SHARED_SECRET>` desteklenir, boş token reddedilir).

### 2.1 İstemci → Sunucu Mesajları

| `type` | Payload | Açıklama |
| :--- | :--- | :--- |
| `register` | `{ "pc_id": "PC-01", "hostname": "PC-01", "mac": "AA:BB:CC:DD:EE:FF", "ip": "10.x.x.x", "os": "Windows 11", "agent_version": "1.0.0" }` | İlk bağlantıda PC kaydı |
| `heartbeat` | `{ "pc_id": "PC-01", "locked": true, "cpu_pct": 12.5, "ram_pct": 44.0, "usb_write_enabled": false, "active_window": "Microsoft Word", "processes": [{"pid": 1234, "name": "WINWORD.EXE", "title": "Odev.docx"}] }` | Her 5 saniyede bir canlı durum |
| `session_request` | `{ "pc_id": "PC-01", "student_no": "1234", "student_name": "Ali Yılmaz", "class_name": "10-A", "requested_minutes": 40 }` | Kilit ekranından öğrencinin oturum talebi |
| `extend_request` | `{ "pc_id": "PC-01", "requested_minutes": 40, "reason": "Ödevim bitmedi" }` | Mini widget'tan süre uzatma talebi |
| `usb_write_request` | `{ "pc_id": "PC-01", "drive": "E:", "reason": "Sunum dosyamı kaydedeceğim" }` | Öğrencinin USB yazma izni talebi |
| `tamper_alert` | `{ "pc_id": "PC-01", "severity": "critical", "event": "watchdog_restart", "detail": "Kiosk süreci zorla sonlandırıldı (taskkill)", "student_name": "Ali Yılmaz" }` | Anti-tamper müdahale tespiti |
| `screen_frame` | `{ "pc_id": "PC-01", "mime": "image/jpeg", "data_b64": "<base64>", "width": 1280, "height": 720 }` | Canlı ekran izleme karesi (1-2 FPS) |
| `cmd_result` | `{ "pc_id": "PC-01", "cmd_id": "uuid", "ok": true, "message": "Temizlik tamamlandı" }` | Komut yürütme sonucu |

### 2.2 Sunucu → İstemci Komutları

| `type` | Payload | Açıklama |
| :--- | :--- | :--- |
| `session_state` | `{ "status": "active" \| "paused" \| "locked", "session_id": 42, "student_name": "Ali Yılmaz", "student_no": "1234", "class_name": "10-A", "remaining_seconds": 2400, "unlimited": false, "ends_at": "2026-12-25T11:40:00", "usb_write_enabled": false, "usb_write_until": null, "banned_apps": ["steam.exe", "valorant.exe"] }` | Oturum durumu senkronizasyonu (aç/duraklat/uzat/kilitle; yönetici PIN'i gönderilmez) |
| `request_result` | `{ "request_id": "12", "request_type": "session_request", "decision": "rejected", "reason": "Talebiniz nöbetçi tarafından reddedildi." }` | Öğrenci talebinin red/sonuç bildirimi |
| `session_end` | `{ "close_apps": true, "reason": "Nöbetçi oturumu sonlandırdı" }` | Oturumu tamamen bitir ve kilitle (`close_apps: false` ise sadece kilitle, uygulamaları koru) |
| `show_message` | `{ "title": "Nöbetçi Duyurusu", "body": "Kütüphane 5 dk sonra kapanıyor.", "level": "info" \| "warning" \| "urgent", "sound": true }` | Öğrenci ekranında bildirim/duyuru göster |
| `screen_watch_start` | `{ "operator": "Nöbetçi Öğrenci", "notice_seconds": 3, "banner_text": "EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR" }` | Canlı izlemeyi başlat (önce büyük uyarı popup'ı göster!) |
| `screen_watch_stop` | `{}` | Canlı izlemeyi durdur ve uyarı banner'ını kaldır |
| `usb_write_grant` | `{ "enabled": true, "duration_minutes": 15 }` | USB yazma iznini aç/kapat |
| `kill_process` | `{ "pid": 1234, "name": "game.exe" }` | Çalışan uygulamayı sonlandır |
| `cleanup_trigger` | `{ "cmd_id": "uuid", "close_apps": true, "clear_folders": ["Desktop", "Downloads", "Documents"], "clear_browsers": true }` | Gün sonu temizliğini çalıştır |
| `dismiss_tamper` | `{ "operator": "Yönetici" }` | Öğrenci ekranındaki anti-tamper uyarı/troll ekranını kapat |
| `power_cmd` | `{ "action": "lock" \| "unlock" \| "shutdown" \| "restart" }` | Güç / kilit komutu |

---

## 3. Admin UI WebSocket (`/ws/admin`)

Admin UI, `/ws/admin?token=<JWT>` üzerinden anlık güncellemeleri alır:
- `floor_snapshot`: Tüm 8 PC'nin anlık durumu, aktif oturumlar, doluluk ve bekleyen bildirimler.
- `pc_updated`: Tek bir PC'nin durum değişimi.
- `notification_new`: Yeni öğrenci isteği (`session_request`, `extend_request`, `usb_write_request`) veya `tamper_alert`.
- `screen_frame`: Seçili PC'nin canlı ekran görüntüsü.

---

## 4. Admin REST API Özet Tablosu (`/api/...`)

- `POST /api/auth/login` — Operatör girişi (`admin` / `duty`) → Bearer token
- `GET /api/auth/me` — Aktif operatör bilgisi
- `GET /api/pcs` — Tüm 8 PC listesi (`PC-01`..`PC-08`) + canlı durum
- `POST /api/pcs/{pc_id}/session/start` — Oturum başlat (`student_id` veya manuel `student_name`/`student_no`/`class_name`, `duration_minutes` veya `unlimited: true`)
- `POST /api/pcs/{pc_id}/session/extend` — Süre ekle (`+10`, `+40`, `+80`, özel dk)
- `POST /api/pcs/{pc_id}/session/pause` — Duraklat / Devam et
- `POST /api/pcs/{pc_id}/session/move` — Kalan süreyi başka boş PC'ye taşı (`target_pc_id`)
- `POST /api/pcs/{pc_id}/session/end` — Oturumu sonlandır (`close_apps: true`)
- `POST /api/pcs/{pc_id}/command` — Uzaktan komut (`lock`, `unlock`, `shutdown`, `restart`, `wol`, `cleanup`, `message`, `kill_process`, `usb_write`, `screen_watch_start`, `screen_watch_stop`, `dismiss_tamper`)
- `POST /api/pcs/bulk` — Toplu işlem (`wol_all`, `shutdown_all`, `cleanup_all`, `broadcast_message`)
- `GET /api/notifications` & `POST /api/notifications/{id}/resolve` — İstekleri Onayla / Reddet / Alarmı Kapat
- `GET /api/students` & `POST /api/students` & `POST /api/students/import` — Öğrenci arama, manuel ekleme, `.xls`/`.xlsx`/`.csv` toplu içe aktarma
- `GET /api/analytics/summary`, `GET /api/logs`, `GET /api/reports/export?format=csv|pdf` — İstatistikler, loglar ve dışa aktarım
- `GET /api/settings`, `PUT /api/settings`, `GET /api/operators`, `POST /api/operators` — Kısıtlamalar (yasaklı uygulamalar, kütüphane kuralları, acil PIN) ve operatör yönetimi (Sadece `admin`)
