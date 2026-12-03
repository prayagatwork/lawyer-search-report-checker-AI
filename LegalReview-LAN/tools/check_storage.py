"""Check the NAS using the portal's account and record actionable, local diagnostics."""
import argparse
import getpass
import os
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from portal.config import ROOT, load_config
from portal.storage import Store
from portal.storage_probe import probe_report_folder


def check_storage(config, report, review_id=None):
    root = Path(config["storage_dir"])
    report("Reports: " + str(root))
    probe_report_folder(root, report)
    store = Store(root)
    if review_id:
        ids = [review_id]
    else:
        folders = [p for p in root.iterdir() if re.fullmatch(r"[0-9a-f]{32}", p.name) and p.is_dir()]
        folders.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        ids = [p.name for p in folders[:50]]
    for job_id in ids:
        report("Reading existing status: " + job_id + "\\review.json")
        store.get(job_id)
    report(f"PASS: {len(ids)} existing review status file(s) readable.")
    report("File access passed at this time. Start the portal and reopen the existing review.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review-id", help="Also check a particular existing review, without changing it")
    args = parser.parse_args()
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    output = logs / "storage-check.txt"
    result = 0
    with output.open("w", encoding="utf-8") as log:
        def report(message):
            print(message, flush=True)
            log.write(message + "\n")
            log.flush()
        report("Legal Review LAN - report folder check " + datetime.now().isoformat(timespec="seconds"))
        report("Host account: " + os.environ.get("USERDOMAIN", "") + "\\" + getpass.getuser())
        report("This check uses the current NAS connection; its NAS account may differ from the Windows account.")
        try:
            check_storage(load_config(), report, args.review_id)
        except Exception as exc:
            result = 1
            report("FAILED: " + type(exc).__name__ + ": " + str(exc))
            if isinstance(exc, OSError):
                report(f"errno={exc.errno}; winerror={getattr(exc, 'winerror', None)}")
            report("For persistent access denial, the NAS account used by this host needs read, create, "
                   "modify, rename and delete access inherited by files and subfolders in the reports folder.")
            report("Check access on this host under its usual signed-in account; administrator elevation does not grant NAS rights.")
            report("Existing PDFs and review records have not been modified by this check.")
    print("Result saved to: " + str(output), flush=True)
    return result


if __name__ == "__main__":
    sys.exit(main())
