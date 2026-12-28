"""Physical-access server recovery CLI: reset an operator password & revoke all stolen sessions.

Usage:
    python reset_admin.py --username ogretmen
    python reset_admin.py --make-recovery-hash
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.auth import hash_password
from app.db import Database


def main() -> int:
    parser = argparse.ArgumentParser(description="Aksu MTAL Kütüphane — Yerel Yönetici Kurtarma Aracı")
    parser.add_argument("--username", default="ogretmen", help="Şifresi sıfırlanacak operatör kullanıcı adı (varsayılan: ogretmen)")
    parser.add_argument("--password", default="", help="Yeni şifre (boş bırakılırsa gizli olarak sorulur)")
    parser.add_argument("--db", default="", help="Özel SQLite DB yolu (opsiyonel)")
    parser.add_argument("--make-recovery-hash", action="store_true", help="AKSU_RECOVERY_PASS_HASH ortam değişkeni için PBKDF2 hash üret")
    args = parser.parse_args()

    if args.make_recovery_hash:
        pw = args.password or getpass.getpass("Kurtarma Yöneticisi için şifre girin: ")
        if len(pw.strip()) < 6:
            print("Hata: Kurtarma şifresi en az 6 karakter olmalıdır.", file=sys.stderr)
            return 1
        print("\nSunucu .env veya Windows ortam değişkenlerine şunu ekleyin:")
        print("AKSU_RECOVERY_USER=kurtarma")
        print(f"AKSU_RECOVERY_PASS_HASH={hash_password(pw.strip())}")
        return 0

    pw = args.password or getpass.getpass(f"'{args.username}' için yeni şifre: ")
    if len(pw.strip()) < 4:
        print("Hata: Şifre en az 4 karakter olmalıdır.", file=sys.stderr)
        return 1

    db = Database(args.db or None)  # type: ignore[arg-type]
    updated = db.set_operator_password_by_username(args.username, pw.strip())
    if not updated:
        print(f"Hata: '{args.username}' kullanıcısı bulunamadı.", file=sys.stderr)
        return 1
    db.add_log(
        "cli_password_reset",
        f"Yerel kurtarma aracıyla '{updated['username']}' şifresi sıfırlandı ve eski oturumlar iptal edildi",
        operator_username="local-cli",
        severity="warning",
    )
    print(f"OK: '{updated['username']}' şifresi güncellendi (token_version={updated['token_version']}). Tüm eski oturumlar iptal edildi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
