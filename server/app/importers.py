from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _norm(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def _infer_class_from_filename(filename: str) -> str:
    stem = Path(filename).stem.strip()
    m = re.match(r"^([0-9]{1,2}|H|HAZ)[-_ ]?([A-ZÇĞİÖŞÜ])$", stem, re.IGNORECASE)
    if m:
        return f"{m.group(1).upper()}-{m.group(2).upper()}"
    return stem.upper()


def _parse_rows(rows: List[List[str]], default_class: str) -> List[Dict[str, str]]:
    """Parse student rows from e-Okul Crystal Reports XLS, XLSX, or CSV."""
    header_idx: Optional[int] = None
    col_no: Optional[int] = None
    col_first: Optional[int] = None
    col_last: Optional[int] = None
    col_full: Optional[int] = None
    col_class: Optional[int] = None
    col_password: Optional[int] = None

    for idx, row in enumerate(rows[:30]):
        lowered = [c.lower().replace("ı", "i").replace("ğ", "g").replace("ş", "s").replace("ö", "o").replace("ü", "u").replace("ç", "c") for c in row]
        has_no = any("ogrenci no" in c or "okul no" in c or c in ("no", "numara", "student_no") for c in lowered)
        has_name = any("adi" in c or "ad soyad" in c or c in ("ad", "isim", "full_name", "name") for c in lowered)
        has_pw = any("sifre" in c or "parola" in c or "password" in c or c == "pin" for c in lowered)
        if has_no and (has_name or has_pw):
            header_idx = idx
            for c_idx, cell in enumerate(lowered):
                if col_no is None and ("ogrenci no" in cell or "okul no" in cell or cell in ("no", "numara", "student_no")):
                    col_no = c_idx
                elif col_password is None and ("sifre" in cell or "parola" in cell or "password" in cell or cell == "pin"):
                    col_password = c_idx
                elif col_full is None and ("ad soyad" in cell or "ad-soyad" in cell or cell in ("full_name", "name")):
                    col_full = c_idx
                elif col_first is None and (cell in ("adi", "ad", "isim", "first_name") or (cell.startswith("ad") and "soyad" not in cell)):
                    col_first = c_idx
                elif col_last is None and ("soyad" in cell or cell == "last_name"):
                    col_last = c_idx
                elif col_class is None and ("sinif" in cell or "sube" in cell or cell == "class_name"):
                    col_class = c_idx
            break

    students: List[Dict[str, str]] = []
    start_row = (header_idx + 1) if header_idx is not None else 0

    for row in rows[start_row:]:
        if not any(row):
            continue
        if col_no is None:
            # Fallback for headerless CSV: student_no, full_name, class_name
            non_empty = [c for c in row if c]
            if len(non_empty) >= 2 and non_empty[0].isdigit():
                students.append({
                    "student_no": non_empty[0],
                    "full_name": non_empty[1],
                    "class_name": non_empty[2] if len(non_empty) >= 3 else default_class,
                })
            continue

        s_no = row[col_no] if col_no < len(row) else ""
        s_no = re.sub(r"\.0$", "", s_no).strip()
        if not s_no or not re.match(r"^\d{1,10}$", s_no):
            continue

        if col_full is not None and col_full < len(row) and row[col_full]:
            full_name = row[col_full]
        else:
            first = row[col_first] if (col_first is not None and col_first < len(row)) else ""
            last = row[col_last] if (col_last is not None and col_last < len(row)) else ""
            full_name = f"{first} {last}".strip()

        pw = row[col_password].strip() if (col_password is not None and col_password < len(row) and row[col_password]) else ""
        if not full_name and not pw:
            continue

        cls = row[col_class] if (col_class is not None and col_class < len(row) and row[col_class]) else default_class
        item: Dict[str, str] = {
            "student_no": s_no,
            "full_name": " ".join(full_name.split()),
            "class_name": cls.strip() or default_class,
        }
        if pw:
            item["password"] = pw
        students.append(item)

    return students


def parse_student_file(filename: str, content: bytes) -> Tuple[List[Dict[str, str]], str]:
    ext = Path(filename).suffix.lower()
    default_class = _infer_class_from_filename(filename)

    if ext == ".xls":
        import xlrd

        wb = xlrd.open_workbook(file_contents=content)
        sh = wb.sheet_by_index(0)
        rows = [[_norm(sh.cell_value(r, c)) for c in range(sh.ncols)] for r in range(sh.nrows)]
        return _parse_rows(rows, default_class), default_class

    if ext == ".xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        sh = wb.active
        rows = [[_norm(cell) for cell in row] for row in sh.iter_rows(values_only=True)]
        return _parse_rows(rows, default_class), default_class

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        dialect = csv.Sniffer().sniff(text[:1024], delimiters=",;\t") if text.strip() else csv.excel
        reader = csv.reader(io.StringIO(text), dialect)
        rows = [[_norm(c) for c in row] for row in reader]
        return _parse_rows(rows, default_class), default_class

    raise ValueError(f"Desteklenmeyen dosya formatı: {ext} (Desteklenenler: .xls, .xlsx, .csv)")
