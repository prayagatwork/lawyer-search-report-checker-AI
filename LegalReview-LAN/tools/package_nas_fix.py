"""Small source-only update for an already installed 0.1.0 Windows portal."""
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    "portal/storage.py", "portal/storage_probe.py", "portal/server.py", "portal/worker.py",
    "tools/check_storage.py", "tools/diagnose.py", "tools/configure.py", "CHECK_REPORT_FOLDER.cmd",
    "README_FIRST.txt", "VALIDATION.md",
)
INSTRUCTIONS = """LEGAL REVIEW LAN 0.1.1 - NAS ACCESS UPDATE

1. On the Windows host, press Ctrl+C in the portal window. Close that window.
   Do not apply the update during an active AI review; interrupted reviews can
   be retried after restart.
2. Extract this ZIP. Open its LegalReview-LAN folder.
3. Copy ALL contents of that folder into the EXISTING installed folder:
   C:\\Users\\ADMIN\\Desktop\\LegalReview-LAN
   Choose Replace for existing files. Merge the portal and tools folders;
   do not put a second LegalReview-LAN folder inside the installed folder.
4. Double-click CHECK_REPORT_FOLDER.cmd in the installed folder, using the
   same Windows account that normally starts the portal. No elevation is needed.
5. If all checks PASS, run START_PORTAL.cmd and refresh your browser.
   Open the existing review first. Use Retry only if it says Failed,
   Interrupted or Incomplete. Do not upload a duplicate just to open a report.

If the folder check fails, read logs\\storage-check.txt. It records the exact
operation/file and error. Correct persistent NAS access rights for the account
used by the host, including inherited rights on report files and subfolders.
The NAS login may differ from the signed-in Windows user.

There is no dependency or model download for this update. The update contains
only application code and documentation; it does not contain or replace your
config.local.json, password, runtime, model, uploaded PDFs or existing reports.

WHY THIS UPDATE EXISTS

The reported error was a denied read of review.json while the browser was
fetching review status. Status reads previously ran independently of atomic
status replacements. The update makes them use the same application lock and
adds bounded retries for brief Windows/SMB access or sharing blocks. Permanent
denials remain errors and are visible in both history and the review detail.
The log alone cannot establish whether the original denial was transient or
a persistent NAS permission problem. The included check exercises the full
file lifecycle and reads existing status records without changing them.

All 34 automated tests passed on the Mac, including eight new storage tests.
These changes have not yet been executed on your Windows/NAS combination.
"""


def main():
    output = ROOT.parent / "LegalReview_NAS_Access_Fix.zip"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("READ_ME_FIRST.txt", INSTRUCTIONS.replace("\n", "\r\n"))
        for name in FILES:
            data = (ROOT / name).read_bytes()
            if Path(name).suffix in (".cmd", ".txt"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            archive.writestr("LegalReview-LAN/" + name, data)
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256.txt").write_text(f"{digest}  {output.name}\n", encoding="ascii")
    print(f"Patch: {output}\nSize: {output.stat().st_size:,} bytes\nSHA256: {digest}")


if __name__ == "__main__":
    main()
