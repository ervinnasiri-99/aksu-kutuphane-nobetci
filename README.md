# Aksu Uçak Bakım Teknolojileri MTAL — Kütüphane Nöbetçi Sistemi

Aksu Uçak Bakım Teknolojileri MTAL kütüphanesindeki **8 öğrenci bilgisayarı + 1 nöbetçi bilgisayarı** için geliştirilmiş açık kaynak (MIT) yönetim paneli, Windows 11 kiosk istemcisi ve Ethernet (PXE) katılımsız dağıtım paketi.

> Mimari taban: [`Chimiscuilo123/ranch-geek-billing`](https://github.com/Chimiscuilo123/ranch-geek-billing) (MIT) üzerine kütüphane ihtiyaçlarına göre sıfırdan uyarlanmış **LUMOS** koyu arayüz tasarımı.

## Dizin Yapısı

- `server/` — Python FastAPI + SQLite + WebSocket sunucu, RBAC (`Yönetici` & `Nöbetçi Öğrenci`), `.xls`/`.csv` öğrenci içe aktarıcı, Wake-on-LAN, CSV/PDF raporlar
- `admin-ui/` — Piksel piksel LUMOS koyu temalı Türkçe nöbetçi arayüzü (`Tektur` font, Canlı Salon, sağ kontrol çekmecesi, bildirim zili, canlı ekran izleme)
- `client-agent/` — Windows 11 Öğrenci İstemcisi (Watchdog servisi, LUMOS kilit ekranı, sağ üst mini widget, USB Salt-Okunur + geçici yazma izni, Anti-Tamper, büyük uyarılı canlı ekran akışı, gün sonu temizliği)
- `pxe-deploy/` — Ubuntu üzerinden iVentoy (ProxyDHCP) ile MEB/Fatih ağına müdahale etmeden Windows 11 26H2 + Office 365 + temel/geliştirme programları + istemci katılımsız kurulum hattı
- `scripts/` — Nöbetçi PC yedekleme scripti (`backup-nobetci-pc.ps1`) ve 8 PC mock simülatörü (`simulate_clients.py`)
- `docs/PROTOCOL.md` & `AGENTS.md` — Ortak WebSocket/REST protokolü ve çoklu ajan (Antigravity + Codex) paralel geliştirme rehberi

## Hızlı Başlangıç (Geliştirme)

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

Tarayıcıda aç: `http://localhost:8080`
- **Yönetici (Öğretmen):** `ogretmen` / `aksu2026`
- **Nöbetçi Öğrenci:** `nobetci` / `nobetci2026`
