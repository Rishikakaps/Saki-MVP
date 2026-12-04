"""Bounded, in-memory import. Extract candidates with worksheet/page anchors."""

import csv
import io
import pathlib
import subprocess
import tempfile
import zipfile


def read_document(name, data):
    ext = pathlib.Path(name).suffix.lower()
    if ext in {".xlsx", ".docx"}:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 30_000_000:
                raise ValueError("Expanded document exceeds the limit")
    if ext == ".xlsx":
        from openpyxl import load_workbook

        book = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        try:
            if len(book.worksheets) > 20:
                raise ValueError("Maximum 20 sheets")
            parts = []
            for sheet in book:
                if sheet.max_row > 2000 or sheet.max_column > 96:
                    raise ValueError("Sheet exceeds import dimensions")
                parts.append(
                    {
                        "source": name + " / " + sheet.title,
                        "rows": [
                            [str(v) if v is not None else "" for v in row]
                            for row in sheet.values
                        ],
                    }
                )
            return parts
        finally:
            book.close()
    if ext == ".csv":
        return [
            {
                "source": name,
                "rows": list(csv.reader(io.StringIO(data.decode("utf-8-sig")))),
            }
        ]
    if ext == ".docx":
        from docx import Document

        doc = Document(io.BytesIO(data))
        return [{"source": name, "text": "\n".join(p.text for p in doc.paragraphs)}] + [
            {
                "source": f"{name} / table {i}",
                "rows": [[c.text for c in row.cells] for row in tab.rows],
            }
            for i, tab in enumerate(doc.tables, 1)
        ]
    if ext in {".txt", ".md"}:
        return [{"source": name, "text": data.decode("utf-8-sig")}]
    with tempfile.TemporaryDirectory() as tmp:
        src = pathlib.Path(tmp) / ("source" + ext)
        src.write_bytes(data)

        def ocr(path):
            return subprocess.run(
                ["tesseract", str(path), "stdout"],
                check=True,
                capture_output=True,
                timeout=20,
            ).stdout.decode()[:40000]

        if ext in {".png", ".jpg", ".jpeg", ".webp"}:
            from PIL import Image

            with Image.open(src) as im:
                if im.width * im.height > 16_000_000:
                    raise ValueError("Image exceeds 16 megapixels")
            return [{"source": name + " / OCR", "text": ocr(src)}]
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(src)
            if len(reader.pages) > 30:
                raise ValueError("Import up to 30 pages at once")
            parts = []
            for i, page in enumerate(reader.pages, 1):
                text = (page.extract_text() or "").strip()
                if not text:
                    prefix = str(pathlib.Path(tmp) / "scan")
                    subprocess.run(
                        [
                            "pdftoppm",
                            "-singlefile",
                            "-f",
                            str(i),
                            "-l",
                            str(i),
                            "-scale-to",
                            "1600",
                            "-png",
                            str(src),
                            prefix,
                        ],
                        check=True,
                        capture_output=True,
                        timeout=15,
                    )
                    text = ocr(prefix + ".png")
                parts.append({"source": f"{name} / page {i}", "text": text[:40000]})
            return parts
    raise ValueError("Unsupported file format")
