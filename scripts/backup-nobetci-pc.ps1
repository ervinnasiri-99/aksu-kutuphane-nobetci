#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Aksu Uçak Bakım Teknolojileri MTAL — Nöbetçi Bilgisayarı Format Öncesi Zorunlu Yedekleme Scripti
  Mevcut kütüphane programı, veritabanları, Masaüstü, Belgeler, İndirilenler ve ProgramData dizinlerini
  tarih damgalı olarak harici diske yedekler ve SHA256 doğrulama listesi oluşturur.
#>
param(
    [Parameter(Mandatory = $false)]
    [string]$BackupDrive = "E:\"
)

$ErrorActionPreference = "Continue"
$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$DestRoot = Join-Path $BackupDrive "Aksu-Nobetci-Yedek-$Timestamp"
New-Item -ItemType Directory -Path $DestRoot -Force | Out-Null

Write-Host "=== NÖBETÇİ PC YEDEKLEME BAŞLIYOR ===" -ForegroundColor Cyan
Write-Host "Hedef klasör: $DestRoot"

$Targets = @(
    @{ Name = "Users-Desktop";   Path = "$env:USERPROFILE\Desktop" },
    @{ Name = "Users-Documents"; Path = "$env:USERPROFILE\Documents" },
    @{ Name = "Users-Downloads"; Path = "$env:USERPROFILE\Downloads" },
    @{ Name = "Public-Desktop";  Path = "C:\Users\Public\Desktop" },
    @{ Name = "Public-Docs";     Path = "C:\Users\Public\Documents" },
    @{ Name = "ProgramData";     Path = "C:\ProgramData" }
)

# C:\ altında kütüphane programı olabilecek özel klasörleri de tara
Get-ChildItem -Path "C:\" -Directory -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -match "kutuphane|library|okul|nobetci|meb|kitap|defter|sql|firebird"
} | ForEach-Object {
    $Targets += @{ Name = "Root-$($_.Name)"; Path = $_.FullName }
}

foreach ($t in $Targets) {
    if (Test-Path $t.Path) {
        $out = Join-Path $DestRoot $t.Name
        Write-Host "  -> Yedekleniyor: $($t.Path)  ==>  $out" -ForegroundColor Yellow
        robocopy $t.Path $out /E /COPY:DAT /R:2 /W:2 /NP /NDL /NFL | Out-Null
    }
}

# Kurulu program listesini kaydet
Get-ItemProperty HKLM:\Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*,
                 HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\* -ErrorAction SilentlyContinue |
    Select-Object DisplayName, DisplayVersion, Publisher, InstallLocation |
    Where-Object { $_.DisplayName } |
    Export-Csv -Path (Join-Path $DestRoot "kurulu-programlar.csv") -NoTypeInformation -Encoding UTF8

# Veritabanı dosyalarının SHA256 özetini al
Get-ChildItem -Path $DestRoot -Recurse -Include *.db,*.sqlite,*.mdb,*.accdb,*.fdb,*.xls,*.xlsx,*.csv -ErrorAction SilentlyContinue |
    Get-FileHash -Algorithm SHA256 |
    Export-Csv -Path (Join-Path $DestRoot "SHA256-kritik-dosyalar.csv") -NoTypeInformation -Encoding UTF8

Write-Host "=== YEDEKLEME TAMAMLANDI ===" -ForegroundColor Green
Write-Host "Lütfen format atmadan önce '$DestRoot' klasöründeki dosyaları kontrol edin!"
