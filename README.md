<div align="center">
  <img src="assets/icons/app_icon.svg" alt="Arabic PDF Table Extractor Logo" width="96" height="96" />
  <h1>Arabic PDF Table Extractor</h1>
  <h3>مستخرج ومُصفّي الجداول العربية من ملفات PDF</h3>
  <p>
    <strong>Offline Arabic RTL Windows Desktop Application</strong> for extracting &amp; filtering administrative PDF tables by Entity column while preserving the <em>exact original vector/image table layout</em> and adding an auto-renumbered RTL serial column.
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/UI-PySide6%20(Arabic%20RTL)-41CD52?logo=qt&logoColor=white" alt="PySide6 RTL" />
    <img src="https://img.shields.io/badge/PDF-PyMuPDF%20%2B%20pdfplumber-0F4C5C" alt="PyMuPDF + pdfplumber" />
    <img src="https://img.shields.io/badge/OCR-Tesseract%20(ara%2Beng)-1A759F" alt="Tesseract OCR" />
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white" alt="Windows" />
    <img src="https://img.shields.io/badge/Privacy-100%25%20Offline-16A34A" alt="100% Offline" />
    <img src="https://img.shields.io/badge/License-MIT-F4A261" alt="MIT License" />
  </p>

  <p>
    <a href="README_AR.md"><strong>الدليل الكامل باللغة العربية (Arabic Guide)</strong></a> •
    <a href="#-key-features">Key Features</a> •
    <a href="#-architecture">Architecture</a> •
    <a href="#-quick-start">Quick Start</a> •
    <a href="#-building-portable-exe">Build EXE</a>
  </p>
</div>

---

## Overview

Government, HR, payroll, and administrative PDFs often contain thousands of tabular records across multiple organizations or governorates (for example, extracting records belonging only to **ذمار / Dhamar** such as *مكتب الصحة العامة والسكان (ذمار)*, *مكتب المالية (ذمار)*, or *مستشفى ذمار العام*).

Rebuilding extracted rows in a generic spreadsheet or HTML template destroys official fonts, borders, column widths, colors, and signatures. **Arabic PDF Table Extractor** solves this by:

1. **Detecting tables using true PDF coordinates** across **text-based**, **scanned (OCR)**, and **mixed** PDFs.
2. **Filtering strictly inside the Entity column (`الجهة`)** using Arabic text normalization — preventing false positives when a keyword appears inside an employee's name rather than their organization.
3. **Exporting a brand-new PDF via vector-clipped original rows (`PyMuPDF.show_pdf_page`)**, keeping every original font, color, border, number, and date untouched while inserting a new far-right RTL **`التسلسل الجديد`** (`1, 2, 3, ...`) column and repeating the table header on every output page.

---

## ✨ Key Features

- **100% Local & Privacy-First** — Zero cloud APIs, zero external servers, zero telemetry. Original PDFs are opened strictly read-only and never modified.
- **Supports All 3 PDF Types**:
  - **Text PDFs**: Fast PyMuPDF vector-grid & word-coordinate extraction (skips unnecessary OCR) with `pdfplumber` hybrid/borderless fallbacks.
  - **Scanned PDFs**: OpenCV preprocessing (median denoising, skew deskewing, CLAHE contrast enhancement, adaptive binarization, morphological grid detection) + local Tesseract OCR (`ara+eng`) with polarity inversion for dark-background table headers.
  - **Mixed PDFs**: Per-page classification (`PageClassifier`) combining text extraction and OCR without duplicating records.
- **Arabic NLP & Encoding Resilience**:
  - Handles both logical Unicode (`U+0600–U+06FF`), Excel-exported PDFs, and visual-order Arabic Presentation Forms (`U+FB50–U+FEFF`).
  - Normalizes Alef variants (`أ إ آ ٱ` → `ا`), Yeh/Alef Maksura (`ى` → `ي`), Tashkeel, Tatweel, Arabic-Indic digits (`٠-٩`), and spacing for matching without altering original display values.
- **3 Matching Modes**:
  - `Contains` (default), `Exact`, and `Fuzzy` (via `RapidFuzz`, automatically flagged as `needs_review` so uncertain matches are never blindly trusted).
- **Interactive Preview Before Export**:
  - Search, filter (`All` / `Included` / `Excluded` / `Needs Review`), exclude/re-include rows with instant sequential re-numbering, inspect OCR confidence, and view on-demand cropped row images directly from the source PDF.
- **Layout-Preserving PDF + Optional UTF-8 BOM CSV**:
  - Repeats table headers on every page, prevents split or overlapping rows, preserves exact original record order, and optionally exports Excel-ready `UTF-8 BOM` CSV.
- **10-Point Validation Engine**:
  - Automatically verifies entity membership, duplicate-free output, order preservation, contiguous numbering, column preservation, zero clipping, zero row overlap, repeated headers, and file readability (`PyMuPDF` + `pypdf`).
- **Responsive Multi-Threaded UI**:
  - `QThread` background workers with real progress reporting, safe mid-run cancellation, and automatic temporary file cleanup.

---

## ⚡ Performance Snapshot

Tested on a real 150-page Arabic administrative PDF (`5,802` rows across `18` columns):
- **Scanned & extracted in ~6.3 seconds** (`628` matching records, `0` errors)
- **Exported to a 16-page layout-preserved PDF** passing all **10/10 Validation Engine checks**

---

## 🏗 Architecture

```mermaid
flowchart LR
    A["Source PDF"] --> B["PageClassifier<br/>(Text / Scanned / Mixed)"]
    B -->|Text Pages| C["TableDetector<br/>(PyMuPDF Vector Grid / pdfplumber / Borderless)"]
    B -->|Scanned / Fallback| D["ImagePreprocessor + OCREngine<br/>(OpenCV + Local Tesseract)"]
    C --> E["ArabicTextNormalizer & EntityFilter<br/>(Strict Entity Column Match)"]
    D --> E
    E --> F["PreviewWidget<br/>(Review, Exclude, Auto-Renumber)"]
    F --> G["PDFExporter<br/>(show_pdf_page + RTL New Serial Column)"]
    G --> H["ValidationEngine<br/>(10-Point Integrity Report)"]
    F -.-> I["Optional UTF-8 BOM CSV"]
```

### Project Structure

```text
dhamar_pdf_extractor/
├── main.py                     # PySide6 RTL desktop entry point (--smoke-test supported)
├── requirements.txt            # Python dependencies
├── README.md                   # Project overview & developer docs (English)
├── README_AR.md                # Beginner-friendly user guide (Arabic)
├── install_windows.bat         # Automated venv setup & package install
├── run_windows.bat             # Launch app on Windows
├── build_exe.bat               # Build portable Windows EXE via PyInstaller
├── config/
│   └── settings.json           # Default entity, OCR, numbering, and export settings
├── app/
│   ├── core/                   # PDF loader, classifier, table/row/col detectors, OCR, filter, exporter, validator
│   ├── gui/                    # PySide6 RTL windows, dialogs, workers, stylesheet
│   ├── models/                 # Dataclasses for tables, records, settings, validation, results
│   ├── services/               # Extraction, export, and report services
│   └── utils/                  # Arabic shaping/BiDi, resource paths, temp manager, logger, validators
├── assets/
│   ├── icons/                  # Vector & Windows ICO/PNG icons
│   ├── fonts/                  # Runtime Arabic TTF placement (auto-falls back to C:\Windows\Fonts)
│   └── tessdata/               # Bundled ara.traineddata & eng.traineddata (tessdata_fast)
└── tests/                      # 25 automated pytest & pytest-qt tests with synthetic PDF fixtures
```

---

## 🚀 Quick Start

### Prerequisites
- **Windows 10 / 11 (64-bit)**
- **Python 3.11+** (`3.12` tested)
- **Tesseract OCR** *(only required for scanned/image PDFs; text PDFs work without it)*:
  - Install from UB-Mannheim Tesseract for Windows into `C:\Program Files\Tesseract-OCR\`.
  - This repository already includes `ara.traineddata` and `eng.traineddata` inside `assets/tessdata/` for immediate offline Arabic/English OCR.

### 1. Clone & Install

```bat
git clone git@github.com:ali-ahmed-14/arabic-pdf-table-extractor.git
cd arabic-pdf-table-extractor
install_windows.bat
```

Or manually with a virtual environment:

```bat
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Run the Desktop Application

```bat
run_windows.bat
```

*(Or `.venv\Scripts\python.exe main.py`)*

### 3. Run Automated Tests

All tests use 100% synthetic generated PDFs and cover Arabic normalization, strict entity-column filtering, text/scanned/mixed/borderless/banner-row tables, OCR, re-numbering, PDF export, 10-point validation, performance/cancellation, and `pytest-qt` GUI interactions:

```bat
.venv\Scripts\pytest.exe -v
```

---

## 📦 Building Portable Windows EXE

To package the app into a standalone Windows folder (`dist\DhamarPDFExtractor\DhamarPDFExtractor.exe`):

```bat
build_exe.bat
```

You can verify the built executable without blocking:

```bat
dist\DhamarPDFExtractor\DhamarPDFExtractor.exe --smoke-test
```

> **Note:** `assets/tessdata/` (`ara` and `eng`) and `config/settings.json` are bundled automatically. On target PCs, the app auto-detects Tesseract from `C:\Program Files\Tesseract-OCR\tesseract.exe`, `PATH`, a local `tesseract\` subfolder next to the EXE, or any custom path selected in **Settings**.

---

## 📄 License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for details.
