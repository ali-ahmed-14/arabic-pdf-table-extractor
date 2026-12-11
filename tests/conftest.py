"""Synthetic PDF fixture generators using 100% fake administrative records."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Sequence, Tuple

import fitz
import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.utils.arabic_text import shape_arabic_for_pdf
from app.utils.resource_paths import get_resource_path

# Ensure headless Qt works cleanly in pytest-qt
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _register_test_font() -> str:
    font_path = get_resource_path("assets/fonts/arial.ttf")
    if not font_path.exists():
        font_path = Path(r"C:\Windows\Fonts\arial.ttf")
    if "TestArabic" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("TestArabic", str(font_path)))
    return "TestArabic"


def _shape_row_cells(row: Sequence[str]) -> List[str]:
    """Shape Arabic strings and reverse column order LTR->RTL for ReportLab Table."""
    return [shape_arabic_for_pdf(str(cell)) for cell in reversed(row)]


STANDARD_HEADERS_RTL = [
    "م",
    "الرقم الوظيفي",
    "الاسم",
    "الجهة",
    "تاريخ التعيين",
    "الإجمالي",
]

SYNTHETIC_ROWS_RTL: List[List[str]] = [
    ["101", "5001", "سالم عبدالله صالح", "مكتب الصحة العامة والسكان (ذمار)", "2015-03-10", "85000"],
    ["102", "5002", "خالد منصور يحيى", "مكتب الصحة (صنعاء)", "2014-06-01", "92000"],
    ["103", "5003", "أحمد ناصر علي", "مكتب المالية (ذمار)", "2018-01-15", "78000"],
    # Trap row: 'ذمار' appears in Name column, NOT Entity column -> MUST NOT match
    ["104", "5004", "ذمار علي حسن", "مكتب التربية (إب)", "2016-09-20", "74000"],
    ["105", "5005", "فاطمة محمد قائد", "مستشفى ذمار العام", "2019-11-05", "81000"],
    ["106", "5006", "عمر سعيد ثابت", "جامعة تعز", "2012-04-12", "110000"],
    ["107", "5007", "نبيل حمود غالب", "مكتب الأشغال - ذمار", "2020-07-01", "76000"],
    ["108", "5008", "سمير لطف مقبل", "مكتب المالية (الحديدة)", "2017-02-18", "83000"],
    ["109", "5009", "جمال عبده مرشد", "مكتب الصحة العامة والسكان (ذمار)", "2021-05-22", "79500"],
    ["110", "5010", "ماجد حسين ناجي", "مستشفى الثورة (صنعاء)", "2013-08-30", "95000"],
]


def build_text_table_pdf(
    output_path: Path,
    rows: Sequence[Sequence[str]],
    headers: Sequence[str] = STANDARD_HEADERS_RTL,
    repeat_header: bool = True,
    with_borders: bool = True,
) -> Path:
    """Create a genuine Arabic RTL bordered or horizontal-lined PDF using ReportLab."""
    font_name = _register_test_font()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=landscape(A4),
        leftMargin=28,
        rightMargin=28,
        topMargin=32,
        bottomMargin=32,
    )

    data = [_shape_row_cells(headers)] + [_shape_row_cells(r) for r in rows]
    # LTR column widths (reversed from RTL: الإجمالي, تاريخ, الجهة, الاسم, الرقم, م)
    col_widths = [75, 95, 195, 165, 85, 45]
    if len(headers) != 6:
        total_w = 660.0
        col_widths = [total_w / len(headers)] * len(headers)

    tbl = Table(data, colWidths=col_widths, repeatRows=1 if repeat_header else 0)
    style_cmds: List[Tuple] = [
        ("FONTNAME", (0, 0), (-1, -1), font_name),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F4C5C")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]
    if with_borders:
        style_cmds.append(("GRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#475569")))
    else:
        style_cmds.append(("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")))

    tbl.setStyle(TableStyle(style_cmds))
    doc.build([tbl])
    return output_path


def rasterize_pdf_to_scanned(src_pdf: Path, out_pdf: Path, dpi: int = 200) -> Path:
    """Convert every page of a PDF into a full-page raster image (no text layer)."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(str(src_pdf)) as sdoc, fitz.open() as odoc:
        for page in sdoc:
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            new_p = odoc.new_page(width=page.rect.width, height=page.rect.height)
            new_p.insert_image(new_p.rect, stream=pix.tobytes("png"))
            pix = None
        odoc.save(str(out_pdf))
    return out_pdf


def build_borderless_coordinate_pdf(output_path: Path) -> Path:
    """Create a borderless table PDF using raw positioned text (no grid lines)."""
    font_name = _register_test_font()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(output_path), pagesize=A4)
    c.setFont(font_name, 10)

    # RTL X positions from right (x=540) to left (x=50)
    col_x = [530, 420, 270, 90]  # م, الاسم, الجهة, الإجمالي
    headers = ["م", "الاسم", "الجهة", "الإجمالي"]
    y = 780
    for cx, h in zip(col_x, headers):
        c.drawRightString(cx, y, shape_arabic_for_pdf(h))

    rows = [
        ["1", "ياسر أحمد قاسم", "مكتب الصحة (ذمار)", "80000"],
        ["2", "ذمار محسن علي", "مكتب التعليم (صنعاء)", "75000"],
        ["3", "عادل صالح ناصر", "مكتب المالية (ذمار)", "88000"],
    ]
    y -= 28
    for row in rows:
        for cx, val in zip(col_x, row):
            c.drawRightString(cx, y, shape_arabic_for_pdf(val))
        y -= 24

    c.save()
    return output_path


@pytest.fixture(scope="session")
def fixtures_dir(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("pdf_fixtures")


@pytest.fixture(scope="session")
def text_pdf_path(fixtures_dir: Path) -> Path:
    return build_text_table_pdf(
        fixtures_dir / "synthetic_text.pdf",
        SYNTHETIC_ROWS_RTL,
        repeat_header=True,
        with_borders=True,
    )


@pytest.fixture(scope="session")
def multipage_text_pdf_path(fixtures_dir: Path) -> Path:
    # 45 rows across multiple pages to test pagination & repeated headers
    rows: List[List[str]] = []
    for i in range(45):
        base = SYNTHETIC_ROWS_RTL[i % len(SYNTHETIC_ROWS_RTL)]
        rows.append(
            [
                str(1000 + i + 1),
                str(9000 + i + 1),
                f"{base[2]} {i + 1}",
                base[3],
                base[4],
                base[5],
            ]
        )
    return build_text_table_pdf(
        fixtures_dir / "synthetic_multipage.pdf",
        rows,
        repeat_header=False,  # Test carrying headers onto pages without repeated header!
        with_borders=True,
    )


@pytest.fixture(scope="session")
def scanned_pdf_path(fixtures_dir: Path) -> Path:
    # English + numeric table for reliable OCR testing regardless of ara.traineddata
    eng_rows = [
        ["1", "EMP-01", "Ali Ahmed", "Health Office (Dhamar)", "2020-01-01", "500"],
        ["2", "EMP-02", "Dhamar Saleh", "Education Office (Sanaa)", "2021-02-02", "450"],
        ["3", "EMP-03", "Nasser Zaid", "Finance Office (Dhamar)", "2019-05-10", "600"],
    ]
    eng_headers = ["No", "EmpID", "Name", "Entity", "HireDate", "Total"]
    tmp_src = build_text_table_pdf(
        fixtures_dir / "scanned_src_tmp.pdf",
        eng_rows,
        headers=eng_headers,
        with_borders=True,
    )
    return rasterize_pdf_to_scanned(tmp_src, fixtures_dir / "synthetic_scanned.pdf", dpi=200)


@pytest.fixture(scope="session")
def mixed_pdf_path(fixtures_dir: Path, text_pdf_path: Path, scanned_pdf_path: Path) -> Path:
    out = fixtures_dir / "synthetic_mixed.pdf"
    with fitz.open(str(text_pdf_path)) as d1, fitz.open(str(scanned_pdf_path)) as d2, fitz.open() as merged:
        merged.insert_pdf(d1)
        merged.insert_pdf(d2)
        merged.save(str(out))
    return out


@pytest.fixture(scope="session")
def borderless_pdf_path(fixtures_dir: Path) -> Path:
    return build_borderless_coordinate_pdf(fixtures_dir / "synthetic_borderless.pdf")
