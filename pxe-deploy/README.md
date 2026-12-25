# Ethernet (PXE) Katılımsız Windows 11 + Office 365 Dağıtım Rehberi

Bu dizin, Aksu Uçak Bakım Teknolojileri MTAL kütüphanesindeki **8 öğrenci bilgisayarını** tek tek USB takmadan **Ethernet (PXE)** üzerinden katılımsız olarak kurmak için hazırlanmıştır.

> **ÖNEMLİ (MEB / Fatih Ağı Güvenliği):**
> Okul ağı kendi DHCP sunucusunu kullandığı için **asla dahili DHCP açılmamalıdır**. iVentoy yalnızca **ExternalNet (ProxyDHCP)** modunda çalıştırılır.

## Sıralama

1. **Nöbetçi PC'yi Yedekle (Format Öncesi Zorunlu):**
   - 9. masa olan mevcut Nöbetçi PC'de PowerShell (Yönetici) açıp `scripts/backup-nobetci-pc.ps1` scriptini çalıştırın.
2. **Ubuntu 20.04 Kurulum Sunucusunu Başlat:**
   ```bash
   chmod +x pxe-deploy/setup-iventoy-ubuntu.sh
   sudo ./pxe-deploy/setup-iventoy-ubuntu.sh
   ```
   - Script `enp1s0` Ethernet arayüzüne bağlı yerel HTTP dosya sunucusunu (`:8090`, Office 365 + post-install scripti + istemci) başlatır ve iVentoy'u hazırlar.
   - Tarayıcıda `http://127.0.0.1:26000` adresini açın:
     - **Configuration → DHCP Server Mode:** `ExternalNet` (ProxyDHCP) seçin!
     - **Image Management:** `tr-tr_windows_11_consumer_editions_version_26h2_...iso` için **Auto Install Script** olarak `pxe-deploy/autounattend/autounattend.xml` dosyasını bağlayın.
     - **Start** butonuna basın.
3. **Önce 1 Pilot Öğrenci PC'de Test Et:**
   - Öğrenci PC'yi açarken `F12` (veya Boot Menüsü) → **UEFI PXE IPv4** seçin.
   - Windows 11 otomatik kurulur, ilk açılışta `Ogrenci` hesabı şifresiz açılır ve `install-student.ps1` otomatik olarak **Office 365 + Chrome + SumatraPDF + 7-Zip + VLC + VS Code + Python + Git + Kütüphane İstemcisi** kurulumunu tamamlar.
4. **Pilot Başarılıysa Kalan 6 PC ve En Son 8. Masa (Bu PC):**
   - Kalan bilgisayarları aynı anda PXE'den başlatıp paralel kurulum yapabilirsiniz (iVentoy Free 20 istemciye kadar destekler).

## B Planı (MEB Switch PXE Broadcast'i Engellerse)

Eğer okul switch'i PXE/TFTP paketlerini engelliyorsa:
1. Ventoy USB'yi öğrenci PC'ye sadece **boot aşaması için** (20 saniye) takın, `tr-tr_windows_11_...iso` seçin ve Ventoy'un **Auto Installation** menüsünden `autounattend.xml` seçip başlatın.
2. Windows kopyalama başladıktan sonra USB'yi çıkarıp yan PC'ye geçebilirsiniz; Office 365 ve tüm programlar Ethernet üzerinden yerel HTTP sunucusundan (`:8090`) otomatik çekilecektir.
