"""Cumulative application-only update; excludes office configuration and client data."""
import hashlib
import zipfile
from pathlib import Path
from build_status_launcher import build

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = """LEGAL REVIEW LAN 0.1.2 - LIVE AI PROGRESS UPDATE

This update cannot change an AI request already running. Keep the current
review running until it completes or reports an error before installing.

1. Stop the portal with Ctrl+C and close its window.
2. Extract this ZIP and open the LegalReview-LAN folder inside it.
3. Copy ALL its contents into C:\\Users\\ADMIN\\Desktop\\LegalReview-LAN.
   Merge the folders and choose Replace for existing files. Do not create
   another LegalReview-LAN folder inside the installed folder.
4. Run START_PORTAL.cmd. Refresh the browser. A failed/incomplete/interrupted
   review can be retried using Retry; there is no need for a duplicate upload.

The update receives AI output continuously. The displayed status changes
about every 15 seconds while real output arrives. Input preparation can
still take minutes before the first output. It does not display internal
reasoning or partial findings. The default idle timeout is 10 minutes; the
runtime limit for each AI pass is two hours, checked when output arrives.

The user's i5-4570S CPU measured about 2.6 generated tokens/second. A pass
near 9,000 output tokens can take roughly an hour, plus any evidence checks.
This update improves progress visibility and slow-stream timeout handling.
It does not increase processor speed or change review/model settings.

Earlier NAS access fixes and the single-file diagnostic checker are included.
No model/dependency download is needed. Office configuration, password,
runtime, model, original PDFs and generated reports are not included in this
ZIP and are not replaced. The default streaming timeouts apply automatically
to existing installations without editing config.local.json.

49 automated tests passed, including simulated slow streams and the actual
Requests stream decoder. The new transport has not yet run on this Windows
host. The previous Vinayak development-sample accuracy result is unchanged;
these tests do not establish accuracy on new legal reports.
"""


def main():
    build()
    files = [p for p in (ROOT / "portal").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    files += [ROOT / name for name in (
        "tools/configure.py", "tools/diagnose.py", "tools/check_storage.py",
        "CHECK_REPORT_FOLDER.cmd", "CHECK_RUNNING_REVIEW.cmd", "README_FIRST.txt", "VALIDATION.md")]
    output = ROOT.parent / "LegalReview_Progress_Update.zip"
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("READ_ME_FIRST.txt",INSTRUCTIONS.replace("\n","\r\n"))
        for path in sorted(files):
            data = path.read_bytes()
            if path.suffix in (".cmd",".txt"):
                data=data.replace(b"\r\n",b"\n").replace(b"\n",b"\r\n")
            archive.writestr("LegalReview-LAN/" + path.relative_to(ROOT).as_posix(),data)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
    digest=hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256.txt").write_text(f"{digest}  {output.name}\n",encoding="ascii")
    print(f"Update: {output}\nSize: {output.stat().st_size:,} bytes\nSHA256: {digest}")


if __name__ == "__main__":
    main()
