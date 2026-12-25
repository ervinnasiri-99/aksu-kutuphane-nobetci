# AGENTS.md — Çoklu Ajan (Antigravity + Codex) Paralel Çalışma Rehberi

Bu depo **Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi Sistemi** için iki yapay zeka ajanının (Antigravity ve Codex) aynı anda **çakışmadan (zero merge conflict)** çalışabilmesi amacıyla düzenlenmiştir.

## 1. Dizin Sahipliği (Kesin Sınırlar)

| Dizin / Dosya | Sorumlu Ajan | Kapsam |
| :--- | :--- | :--- |
| `docs/PROTOCOL.md`, `AGENTS.md`, `README.md` | **Antigravity** (ortak sözleşme) | API/WebSocket protokolü, mimari kararlar |
| `server/` | **Antigravity** | FastAPI sunucu, SQLite veritabanı, WebSocket hub, RBAC, `.xls`/`.csv` içe aktarıcı, analitik & CSV/PDF raporlar, Wake-on-LAN |
| `admin-ui/` | **Antigravity** | Piksel piksel LUMOS koyu temalı Türkçe nöbetçi yönetim paneli (`Tektur` fontu, Canlı Salon, sağ kontrol çekmecesi, modallar, bildirim zili, canlı izleme) |
| `pxe-deploy/`, `scripts/` | **Antigravity** | iVentoy ProxyDHCP (Ubuntu), `autounattend.xml`, Office 365 + programlar + istemci kurulum scripti, Nöbetçi PC yedekleme scripti, mock istemci simülatörü |
| **`client-agent/`** | **Codex (2. PC)** | **Windows 11 Öğrenci İstemcisi**: Watchdog Windows Servisi (`SYSTEM`), LUMOS Kilit Ekranı, Sağ Üst Mini Widget, Canlı Ekran Akışı (büyük öğrenci uyarı popup'lı), Kiosk Hardening, Anti-Tamper (zararsız eğlenceli uyarı + alarm), USB Salt-Okunur (`WriteProtect`) + Geçici Yazma İzni, Gün Sonu Temizliği |

> **KRİTİK KURAL:**
> - **Codex** yalnızca `client-agent/` altında yeni dosya oluşturup düzenleme yapmalıdır (`server/`, `admin-ui/`, `pxe-deploy/` dosyalarına dokunmayın).
> - **Antigravity** `client-agent/` içine yalnızca ilk iskelet `README.md`'yi koyar, uygulama kodunu Codex'e bırakır.
> - Protokolde (`docs/PROTOCOL.md`) değişiklik gerekirse önce issue/PR veya `client-agent/PROTOCOL_NOTES.md` üzerinden bildirin.

## 2. Git Branch & Push Kuralı

- **Antigravity:** `main` (veya `feat/server-ui-pxe` -> `main`)
- **Codex:** `feat/client-agent` branch'inde çalışıp düzenli commit + push yapabilir veya `git pull --rebase origin main` sonrası yalnızca `client-agent/` değişikliklerini `main`'e gönderebilir.

## 3. Codex İçin Hemen Başlama Checklist'i (`client-agent/`)

1. `docs/PROTOCOL.md` dosyasını baştan sona oku — tüm WebSocket mesaj tipleri, JSON payload'ları ve HTTP endpoint'leri orada tanımlıdır.
2. `Chimiscuilo123/ranch-geek-billing` (MIT) reposundaki `Cliente/host/` mimarisinden ilham alarak Windows 11 uyumlu temiz Python 3.11+ istemcisini `client-agent/` içinde geliştir:
   - `client-agent/service/watchdog_service.py`: Kiosk UI'ı sürekli ayakta tutan Windows Servisi; zorla kapatılırsa 2 sn'de geri başlatır ve `tamper_alert` gönderir.
   - `client-agent/agent/ws_client.py`: UDP auto-discovery (`50999`) ile sunucu IP'sini otomatik bulma + WebSocket `/ws/agent/{pc_id}` bağlantısı + 5 sn heartbeat.
   - `client-agent/agent/kiosk_ui.py` & `client-agent/ui/`: LUMOS koyu tema (`#0b0e11`, `#00b8d9`, `Tektur`) ile tam ekran kilit ekranı (**Aksu Uçak Bakım Teknolojileri MTAL**, PC adı, kütüphane kuralları, *"Okul No ile Oturum İste"*) ve oturum açıkken sağ üstte sürüklenebilir/küçültülebilir mini widget (kalan süre, *"Süre İste"*, *"USB Yazma İzni İste"*).
   - `client-agent/agent/hardening.py` & `anti_tamper.py`: Kilitliyken `Alt+Tab`, `Alt+F4`, `Win`, Görev Yöneticisi engelleme; Acil Yönetici PIN'i (`Ctrl+Shift+Alt+F12`); müdahale tespitinde zararsız eğlenceli tam ekran uyarı (`"[Öğrenci Adı] — Yakalandın! Sen naneyi yedin, işin yaş! Nöbetçiye bildirim gitti."`) + `tamper_alert` gönderimi (Yönetici PIN veya sunucudan `dismiss_tamper` ile anında kapanır).
   - `client-agent/agent/screen_share.py`: Sunucudan `screen_watch_start` gelince öğrenci ekranında **büyük, net, şeffaf uyarı popup'ı** (`"EKRANINIZ NÖBETÇİ TARAFINDAN İZLENİYOR"`) gösterip ~3 saniye sonra JPEG karelerini (`screen_frame`) WebSocket üzerinden akıtmak; `screen_watch_stop` gelince popup'ı kapatmak.
   - `client-agent/agent/usb_guard.py`: Varsayılan `HKLM\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies\WriteProtect = 1` (Salt Okunur) + USB'den `.exe/.bat/.ps1` çalıştırma engeli. Sunucudan `usb_write_grant` gelince belirtilen süre/oturum boyunca `WriteProtect = 0`, bitince otomatik `1`.
   - `client-agent/agent/cleanup.py` & `power.py`: `cleanup_trigger` ile açık öğrenci uygulamalarını kapatma + Masaüstü/İndirilenler/Belgeler/tarayıcı temizliği; `power_cmd` (`shutdown`, `restart`, `lock`, `unlock`) ve `kill_process`.
   - `client-agent/tests/`: Mock WebSocket sunucusuna karşı birim testleri (`pytest`).

## 4. Sunucuyu Yerelde Test Etme (Codex İçin)

```bash
cd server
python3 -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

Sunucu açıldığında:
- Admin UI: `http://localhost:8080`
- Agent WebSocket: `ws://localhost:8080/ws/agent/PC-01`
- Varsayılan geliştirme girişleri: `ogretmen / aksu2026` (Yönetici), `nobetci / nobetci2026` (Nöbetçi Öğrenci).
