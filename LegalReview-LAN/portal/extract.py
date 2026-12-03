import re
from pathlib import Path
import pymupdf


def extract_pdf(path, tessdata, language="eng"):
    pages, warnings = [], []
    with pymupdf.open(path) as document:
        if document.needs_pass:
            raise ValueError("Password-protected PDF: upload an unlocked copy.")
        if not 1 <= len(document) <= 80:
            raise ValueError("Upload a PDF with 1 to 80 pages.")
        for i, page in enumerate(document):
            # Preserve native text-block order: in many Word-generated reports this
            # keeps a complete table question next to its answer. Sorting every word
            # geometrically can insert NO in the middle of the question sentence.
            blocks = page.get_text("blocks")
            text = "\n\n".join(re.sub(r"\s+", " ", b[4]).strip() for b in blocks
                               if b[6] == 0 and b[4].strip())
            ocr = False
            # Sparse text OR a large scanned region merits OCR, including scanned pages with headers.
            large_image = any(
                pymupdf.Rect(info["bbox"]).get_area() > page.rect.get_area() * 0.35
                for info in page.get_image_info()
            )
            needs_ocr = len(re.sub(r"\s", "", text)) < 80 or large_image
            if needs_ocr:
                try:
                    tp = page.get_textpage_ocr(language=language, dpi=200, full=True, tessdata=str(tessdata))
                    text = page.get_text(textpage=tp, sort=True)
                    ocr = True
                except Exception:
                    warnings.append(f"Page {i+1}: OCR failed; scanned content may be missing.")
            if len(re.sub(r"\s", "", text)) < 30:
                warnings.append(f"Page {i+1}: very little readable text; inspect this page manually.")
            if "\ufffd" in text:
                warnings.append(f"Page {i+1}: unreadable characters were found in extracted text.")
            pages.append({"page": i+1, "text": text, "ocr": ocr})
    if sum(len(p["text"]) for p in pages) > 250_000:
        raise ValueError("This PDF exceeds the 250,000-character review limit. Split it into smaller reports.")
    if not any(p["text"].strip() for p in pages):
        raise ValueError("No readable text was found. Use a clearer scan.")
    return pages, warnings


def normalized(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def evidence(pages, page_number, quote):
    if type(page_number) is not int or not 1 <= page_number <= len(pages):
        return None
    if not isinstance(quote, str) or not 10 <= len(quote) <= 900:
        return None
    page = pages[page_number-1]
    key = normalized(quote)
    if key not in normalized(page["text"]):
        return None
    # Lines refer to the stored extracted text, never to invented PDF line numbering.
    return {"page": page_number, "quote": re.sub(r"\s+", " ", quote).strip(),
            "ocr": page["ocr"]}
