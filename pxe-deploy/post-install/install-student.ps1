#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Aksu Uçak Bakım Teknolojileri MTAL — Öğrenci PC Otomatik Post-Install Scripti
  1. Office 365 (O365ProPlusRetail.img) sessiz kurulumu
  2. Temel + Geliştirme paketleri (Chrome, SumatraPDF, 7-Zip, VLC, VS Code, Python, Git)
  3. USB Varsayılan Salt-Okunur (WriteProtect=1) + Güç/Wake-on-LAN ayarları
  4. Ogrenci hesabına şifresiz otomatik giriş yapılandırması
#>
param(
    [Parameter(Mandatory = $false)]
    [string]$DeployUrl = "http://10.0.0.10:8090",

    [Parameter(Mandatory = $false)]
    [string]$PcName = ""
)

$ErrorActionPreference = "Continue"
$LogFile = "C:\ProgramData\AksuKutuphane\install.log"
New-Item -ItemType Directory -Path (Split-Path $LogFile) -Force | Out-Null
Start-Transcript -Path $LogFile -Append

Write-Host "=== Aksu Uçak Bakım Teknolojileri MTAL — Öğrenci PC Kurulumu ===" -ForegroundColor Cyan

# 1. Bilgisayar Adı (PC-01 .. PC-08)
if ($PcName -ne "") {
    Write-Host "[1/5] Bilgisayar adı ayarlanıyor: $PcName"
    Rename-Computer -NewName $PcName -Force
}

# 2. Office 365 Kurulumu (Yerel Ethernet HTTP sunucusundan — hızlı curl.exe ile)
$O365Local = "C:\Windows\Temp\O365ProPlusRetail.img"
Write-Host "[2/5] Office 365 imajı indiriliyor ($DeployUrl/O365ProPlusRetail.img)..."
try {
    $ProgressPreference = 'SilentlyContinue'
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        & curl.exe -fL --retry 3 "$DeployUrl/O365ProPlusRetail.img" -o $O365Local
    } else {
        Invoke-WebRequest -Uri "$DeployUrl/O365ProPlusRetail.img" -OutFile $O365Local -UseBasicParsing
    }
    $mount = Mount-DiskImage -ImagePath $O365Local -PassThru
    $driveLetter = ($mount | Get-Volume).DriveLetter
    $setupPath = "${driveLetter}:\Office\Setup64.exe"
    if (-not (Test-Path $setupPath)) { $setupPath = "${driveLetter}:\Setup.exe" }
    if (Test-Path $setupPath) {
        Write-Host "Office 365 sessiz kurulumu başlatılıyor: $setupPath"
        Start-Process -FilePath $setupPath -ArgumentList "/configure" -Wait
    }
    Dismount-DiskImage -ImagePath $O365Local
    Remove-Item $O365Local -Force -ErrorAction SilentlyContinue
} catch {
    Write-Warning "Office 365 kurulumu atlandı/hata: $_"
}

# 3. Temel Kütüphane + Yazılım Geliştirme Paketleri (winget)
Write-Host "[3/5] Temel ve geliştirme uygulamaları kuruluyor..."
$packages = @(
    "Google.Chrome",
    "SumatraPDF.SumatraPDF",
    "7zip.7zip",
    "VideoLAN.VLC",
    "Microsoft.VisualStudioCode",
    "Python.Python.3.11",
    "Git.Git"
)
foreach ($pkg in $packages) {
    Write-Host "  -> Kuruluyor: $pkg"
    winget install --id $pkg --silent --accept-package-agreements --accept-source-agreements --scope machine
}

# 4. Güvenlik & Güç Ayarları (USB Varsayılan Salt-Okunur + WoL için uyku kapalı)
Write-Host "[4/5] USB Salt-Okunur ve Wake-on-LAN ayarları uygulanıyor..."
$usbReg = "HKLM:\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies"
New-Item -Path $usbReg -Force | Out-Null
Set-ItemProperty -Path $usbReg -Name "WriteProtect" -Value 1 -Type DWord

# Uyku ve hızlı başlatmayı kapat (Wake-on-LAN kararlılığı için)
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power" -Name "HiberbootEnabled" -Value 0 -Type DWord

# 5. Sonraki açılışlarda şifresiz otomatik 'Ogrenci' girişi ve parola süresi sınırsız
Write-Host "[5/5] 'Ogrenci' hesabı otomatik giriş ve parola politikaları yapılandırılıyor..."
Set-LocalUser -Name "Ogrenci" -PasswordNeverExpires $true -ErrorAction SilentlyContinue
Set-LocalUser -Name "Yonetici" -PasswordNeverExpires $true -ErrorAction SilentlyContinue
$winlogon = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"
Set-ItemProperty -Path $winlogon -Name "AutoAdminLogon" -Value "1"
Set-ItemProperty -Path $winlogon -Name "DefaultUserName" -Value "Ogrenci"
Set-ItemProperty -Path $winlogon -Name "DefaultPassword" -Value ""

Write-Host "Kurulum tamamlandı! Not: Kurumun resmi MEB/KMS Windows & Office lisansını etkinleştirip client-agent kurulumunu tamamlayın." -ForegroundColor Green
Stop-Transcript
