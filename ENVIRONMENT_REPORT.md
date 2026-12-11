# تقرير تحليل وتجهيز البيئة — Dhamar PDF Records Extractor

## 1. Python والبيئة الافتراضية
- إصدار Python المعتمد: `Python 3.12.0 (64-bit)`
- موقع البيئة الافتراضية: `dhamar_pdf_extractor\.venv`
- سياسة الاعتماديات: معزولة بالكامل داخل `.venv` عبر `requirements.txt` دون أي تثبيت عام (`global pip install`).

## 2. المكتبات المثبتة فعلياً داخل `.venv`
- `PySide6`: `6.12.0`
- `PyMuPDF`: `2.2`
- `pdfplumber`: `0.11.11`
- `pypdf`: `7.3.1`
- `opencv-python`: `5.1.0.95`
- `pytesseract`: `0.3.13`
- `pandas`: `3.1.2`
- `numpy`: `2.5.5`
- `reportlab`: `5.1.3`
- `arabic-reshaper`: `3.1.0`
- `python-bidi`: `0.6.12`
- `RapidFuzz`: `3.14.7`
- `Pillow`: `13.0.0`
- `pytest`: `9.2.0`
- `pytest-qt`: `4.5.0`
- `pyinstaller`: `6.22.3`

## 3. محرك Tesseract OCR وبيانات اللغات
- مسار المحرك المكتشف على النظام: `C:\Program Files\Tesseract-OCR\tesseract.exe`
- إصدار المحرك: `tesseract v5.5.3.20260724` (Leptonica 1.87.0)
- اللغات المثبتة في مجلد النظام: `eng`, `osd`.
- **الحل المحلي المنفذ**: تم نسخ `eng.traineddata` وتنزيل `ara.traineddata` (`tessdata_fast`) إلى المجلد المحلي `assets/tessdata/` داخل المشروع، بحيث يكتشف التطبيق بيانات العربية والإنجليزية تلقائياً دون الحاجة لصلاحيات مسؤول على `C:\Program Files\Tesseract-OCR\tessdata`.
- تم التحقق عبر `--list-langs`: اللغات المتاحة في `assets/tessdata/` هي `ara` و `eng`.

## 4. الخطوط العربية والأيقونات
- تم نسخ الخطوط العربية القياسية `arial.ttf` و `arialbd.ttf` من `C:\Windows\Fonts\` إلى `assets/fonts/`.
- تم توليد الأيقونات `assets/icons/app_icon.svg` و `assets/icons/app_icon.png` و `assets/icons/app_icon.ico`.

## 5. هيكل المشروع
- تم إنشاء جميع المجلدات القياسية (`config/`, `app/gui/`, `app/core/`, `app/models/`, `app/services/`, `app/utils/`, `tests/fixtures/`, `assets/icons/`, `assets/fonts/`, `assets/tessdata/`, `output/`, `logs/`, `temp/`).
- تم إعداد `config/settings.json` بالقيم الافتراضية المطلوبة (الجهة الافتراضية `"ذمار"`, نمط المطابقة `"contains"`, لغة OCR `"ara+eng"`).
