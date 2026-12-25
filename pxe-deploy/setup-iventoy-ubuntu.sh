#!/usr/bin/env bash
set -euo pipefail

# Aksu Uçak Bakım Teknolojileri MTAL — Ubuntu PXE (iVentoy ProxyDHCP) & LAN HTTP Sunucu Hazırlayıcı
# MEB/Fatih ağında çakışma yapmamak için iVentoy YALNIZCA ExternalNet (ProxyDHCP) modunda kullanılmalıdır!

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENTOY_MOUNT="${VENTOY_MOUNT:-/media/ergenecore/Ventoy}"
WIN11_ISO="${VENTOY_MOUNT}/ISOs/tr-tr_windows_11_consumer_editions_version_26h2_updated_dec_2026_x64_dvd_9a9c5aa2.iso"
O365_IMG="${VENTOY_MOUNT}/ISOs/O365ProPlusRetail.img"
ETH_IFACE="${ETH_IFACE:-enp1s0}"
HTTP_PORT="${HTTP_PORT:-8090}"
IVENTOY_DIR="${SCRIPT_DIR}/iventoy"

echo "=== Aksu MTAL PXE & Yerel Kurulum Sunucusu ==="
echo "Ethernet arayüzü: ${ETH_IFACE}"

if [[ ! -f "${WIN11_ISO}" ]]; then
  echo "HATA: Windows 11 ISO bulunamadı: ${WIN11_ISO}"
  echo "Ventoy flash belleğin takılı olduğundan emin olun."
  exit 1
fi

if [[ ! -f "${O365_IMG}" ]]; then
  echo "UYARI: Office 365 imajı bulunamadı: ${O365_IMG}"
fi

# 1. Yerel HTTP paylaşım dizinini hazırla (Office 365 + post-install + client-agent)
SHARE_DIR="${SCRIPT_DIR}/lan-share"
mkdir -p "${SHARE_DIR}"
ln -sf "${O365_IMG}" "${SHARE_DIR}/O365ProPlusRetail.img"
ln -sf "${SCRIPT_DIR}/post-install/install-student.ps1" "${SHARE_DIR}/install-student.ps1"
ln -sfn "${SCRIPT_DIR}/../client-agent" "${SHARE_DIR}/client-agent"

# 2. Ethernet IP'sini tespit et ve autounattend.xml içine yaz
LAN_IP="$(ip -4 addr show "${ETH_IFACE}" | awk '/inet / {print $2}' | cut -d/ -f1 | head -n1 || true)"
if [[ -z "${LAN_IP}" ]]; then
  echo "UYARI: ${ETH_IFACE} arayüzünde henüz IPv4 adresi yok (MEB DHCP'den IP alması için kablonun aktif porta takılı olduğundan emin olun)."
  LAN_IP="10.0.0.10"
else
  echo "Tespit edilen Ethernet IP: ${LAN_IP}"
fi

sed "s|__DEPLOY_SERVER_URL__|http://${LAN_IP}:${HTTP_PORT}|g" \
  "${SCRIPT_DIR}/autounattend/autounattend.xml" > "${SHARE_DIR}/autounattend.rendered.xml"

echo "Hazırlanan autounattend: ${SHARE_DIR}/autounattend.rendered.xml"

# 3. iVentoy klasörü hazırsa ISO ve script bağlantısını kur
if [[ -d "${IVENTOY_DIR}" ]]; then
  mkdir -p "${IVENTOY_DIR}/iso" "${IVENTOY_DIR}/user/scripts"
  ln -sf "${WIN11_ISO}" "${IVENTOY_DIR}/iso/win11-26h2-tr.iso"
  cp "${SHARE_DIR}/autounattend.rendered.xml" "${IVENTOY_DIR}/user/scripts/aksu-unattend.xml"
  echo "iVentoy ISO ve autounattend bağlandı. Başlatmak için:"
  echo "  cd ${IVENTOY_DIR} && sudo ./iventoy.sh start"
  echo "  Web UI: http://127.0.0.1:26000 (DHCP Mode: ExternalNet seçmeyi unutmayın!)"
else
  echo "BİLGİ: iVentoy henüz indirilmedi. https://www.iventoy.com üzerinden Linux x64 paketini indirip '${IVENTOY_DIR}' içine çıkarın ve bu scripti tekrar çalıştırın."
fi

# 4. Yerel HTTP sunucusunu başlat (Office 365 & Post-Install dağıtımı)
echo "Yerel LAN dosya sunucusu başlatılıyor: http://${LAN_IP}:${HTTP_PORT}"
echo "Durdurmak için Ctrl+C"
cd "${SHARE_DIR}"
exec python3 -m http.server "${HTTP_PORT}" --bind 0.0.0.0
