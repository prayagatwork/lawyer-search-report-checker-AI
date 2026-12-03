"""Package parallel PDF preparation without model, config or client documents."""
import hashlib
import zipfile
from pathlib import Path
from build_status_launcher import build

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = """LEGAL REVIEW LAN 0.1.3 - PARALLEL DOCUMENT CHECKS

This update keeps the current full local AI review. It publishes preliminary
document checks before AI completion and prepares the next PDFs while the
current AI review runs. It does not make the model itself generate faster.
No API key, internet download, payment or new model is needed.

INSTALL AFTER THE CURRENT REVIEW HAS FINISHED
1. Stop the portal with Ctrl+C and close its window.
2. Extract this ZIP. Open its LegalReview-LAN folder.
3. Copy ALL contents into the installed folder:
   C:\\Users\\ADMIN\\Desktop\\LegalReview-LAN
   Merge folders and replace existing files. Do not nest another
   LegalReview-LAN folder inside the installed folder.
4. Start START_PORTAL.cmd and refresh the browser (Ctrl+F5 on Windows).
5. Upload a report. Open the review while it is queued or running.
   After PDF reading/OCR, preliminary findings and PDF downloads appear.
   Staff may begin checking these issues while full AI review continues.
   The full final downloads replace the preliminary view when AI finishes.

This update cannot change an already completed report. It applies to new
uploads and retries of incomplete/failed/interrupted reviews. Completed
reports and office settings remain preserved.

PRELIMINARY IS NOT FINAL
The preliminary PDFs are labelled AI REVIEW PENDING. They include the
existing explicit document checks, with source pages and quotations. The
Vinayak development sample has eight findings covering nine known checks;
other reports may contain issues these checks do not detect. Full reasoning
and evidence screening continue normally; no AI pass is skipped. No report
is automatically approved for legal sign-off.

CAPACITY
There is one PDF preparation worker and one AI worker, with at most 40 jobs
admitted across both stages. Scanned PDFs may take longer to prepare. The
i5-4570S still takes about an hour for the observed long AI pass. This update
improves access to early findings; it does not promise 11-30 completed AI
reviews in an eight-hour day or prove zero missed/false issues on new PDFs.

The earlier NAS access and live-progress fixes are included. No office
configuration, password, runtime, model or client report is inside this ZIP.
Validation details and remaining Windows checks are in VALIDATION.md.
"""


def main():
    build()
    files = [p for p in (ROOT / "portal").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    files += [ROOT / name for name in (
        "tools/configure.py", "tools/diagnose.py", "tools/check_storage.py",
        "CHECK_REPORT_FOLDER.cmd", "CHECK_RUNNING_REVIEW.cmd", "README_FIRST.txt", "VALIDATION.md")]
    output = ROOT.parent / "LegalReview_Parallel_Update.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("READ_ME_FIRST.txt", INSTRUCTIONS.replace("\n", "\r\n"))
        for path in sorted(files):
            data = path.read_bytes()
            if path.suffix in (".cmd", ".txt"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            archive.writestr("LegalReview-LAN/" + path.relative_to(ROOT).as_posix(), data)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256.txt").write_text(f"{digest}  {output.name}\n", encoding="ascii")
    print(f"Update: {output}\nSize: {output.stat().st_size:,} bytes\nSHA256: {digest}")


if __name__ == "__main__":
    main()
