from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from typing import Any, Dict, List

from .db import Database


def _scalar(row: Any) -> Any:
    return next(iter(row.values())) if isinstance(row, dict) else row[0]


def get_analytics_summary(db: Database, days: int = 30) -> Dict[str, Any]:
    since = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
    with db.connect() as conn:
        total_sessions = _scalar(conn.execute("SELECT COUNT(*) AS c FROM sessions WHERE started_at >= ?", (since,)).fetchone())
        total_students = _scalar(conn.execute("SELECT COUNT(*) AS c FROM students").fetchone())
        tamper_count = _scalar(conn.execute(
            "SELECT COUNT(*) AS c FROM audit_logs WHERE event_type = 'tamper_alert' AND created_at >= ?", (since,)
        ).fetchone())
        total_minutes = _scalar(conn.execute(
            "SELECT COALESCE(SUM(duration_seconds - remaining_seconds), 0) / 60.0 AS m FROM sessions WHERE started_at >= ?",
            (since,),
        ).fetchone())

        by_day = [
            {
                "day": r["day"],
                "sessions": int(r["sessions"]),
                "minutes": round(float(r["minutes"] or 0), 1),
            }
            for r in conn.execute(
                """
                SELECT substr(started_at, 1, 10) AS day, COUNT(*) AS sessions,
                       COALESCE(SUM(CASE WHEN unlimited = 1 THEN 40 ELSE (duration_seconds - remaining_seconds) / 60.0 END), 0) AS minutes
                FROM sessions
                WHERE started_at >= ?
                GROUP BY substr(started_at, 1, 10)
                ORDER BY day ASC
                """,
                (since,),
            ).fetchall()
        ]

        top_classes = [
            dict(r)
            for r in conn.execute(
                """
                SELECT CASE WHEN class_name = '' THEN 'Belirtilmemiş' ELSE class_name END AS class_name,
                       COUNT(*) AS sessions
                FROM sessions
                WHERE started_at >= ?
                GROUP BY class_name
                ORDER BY sessions DESC
                LIMIT 10
                """,
                (since,),
            ).fetchall()
        ]

        top_students = [
            dict(r)
            for r in conn.execute(
                """
                SELECT student_name, student_no, class_name, COUNT(*) AS sessions
                FROM sessions
                WHERE started_at >= ?
                GROUP BY student_name, student_no, class_name
                ORDER BY sessions DESC
                LIMIT 10
                """,
                (since,),
            ).fetchall()
        ]

        by_pc = [
            dict(r)
            for r in conn.execute(
                """
                SELECT pc_id, COUNT(*) AS sessions
                FROM sessions
                WHERE started_at >= ?
                GROUP BY pc_id
                ORDER BY pc_id ASC
                """,
                (since,),
            ).fetchall()
        ]

    return {
        "days": days,
        "total_sessions": total_sessions,
        "total_students": total_students,
        "total_minutes": round(float(total_minutes or 0), 1),
        "tamper_count": tamper_count,
        "by_day": by_day,
        "top_classes": top_classes,
        "top_students": top_students,
        "by_pc": by_pc,
    }


def export_sessions_csv(db: Database) -> bytes:
    sessions = db.list_sessions_history(limit=5000)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["ID", "PC", "Okul No", "Öğrenci Adı", "Sınıf", "Nöbetçi", "Durum", "Süresiz", "Başlangıç", "Bitiş"])
    for s in sessions:
        writer.writerow([
            s["id"],
            s["pc_id"],
            s["student_no"],
            s["student_name"],
            s["class_name"],
            s["operator_username"],
            s["status"],
            "Evet" if s["unlimited"] else "Hayır",
            s["started_at"],
            s["ended_at"] or "",
        ])
    # UTF-8 BOM for seamless Turkish character support in Microsoft Excel
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _ascii_safe(text: str) -> str:
    table = str.maketrans("çÇğĞıİöÖşŞüÜ", "cCgGiIoOsSuU")
    return str(text or "").translate(table)


def export_sessions_pdf(db: Database) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    story: List[Any] = [
        Paragraph("Aksu Ucak Bakim Teknolojileri MTAL - Kutuphane Oturum Raporu", styles["Title"]),
        Paragraph(f"Olusturulma: {datetime.now().strftime('%d.%m.%Y %H:%M')}", styles["Normal"]),
        Spacer(1, 12),
    ]

    sessions = db.list_sessions_history(limit=250)
    data = [["ID", "PC", "Okul No", "Ogrenci", "Sinif", "Nobetci", "Durum", "Baslangic", "Bitis"]]
    for s in sessions:
        data.append([
            str(s["id"]),
            s["pc_id"],
            _ascii_safe(s["student_no"]),
            _ascii_safe(s["student_name"])[:28],
            _ascii_safe(s["class_name"]),
            _ascii_safe(s["operator_username"]),
            s["status"],
            (s["started_at"] or "").replace("T", " "),
            (s["ended_at"] or "").replace("T", " "),
        ])

    tbl = Table(data, repeatRows=1)
    tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0e7490")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ])
    )
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()
