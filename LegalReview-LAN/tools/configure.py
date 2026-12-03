import getpass
import json
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from werkzeug.security import generate_password_hash
from portal.config import ROOT, CONFIG_PATH
from portal.storage import atomic_json
from portal.storage_probe import probe_report_folder


def main():
    if CONFIG_PATH.exists():
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        print("Existing setup found. Reports: " + config["storage_dir"])
        if input("Keep existing settings? [Y/n]: ").strip().lower() != "n":
            return
    default = str(Path.home() / "Documents" / "LegalReviewReports")
    print("\nChoose the report folder. Use a local folder on this host, or an existing LAN share.")
    print("Examples: C:\\LegalReviewReports or \\\\OFFICE-SERVER\\LegalReports")
    folder = input(f"Report folder [{default}]: ").strip().strip('"') or default
    storage = Path(folder).expanduser().resolve()
    if storage == ROOT or storage in ROOT.parents:
        raise ValueError("Use a dedicated reports folder, separate from the application folder.")
    storage.mkdir(parents=True, exist_ok=True)
    probe_report_folder(storage, print)
    print("\nChoose an office password (8 or more characters). Staff use this with their name.")
    while True:
        password = getpass.getpass("Office password: ")
        confirm = getpass.getpass("Confirm password: ")
        if len(password) >= 8 and password == confirm:
            break
        print("Passwords must match and contain at least 8 characters.")
    config = {"storage_dir": str(storage), "model": "qwen3.5:4b", "port": 8765,
              "ocr_language": "eng", "context_tokens": 16384, "request_timeout": 3600,"review_mode":"reasoned",
              "stream_idle_timeout": 600, "inference_max_seconds": 7200,
              "password_hash": generate_password_hash(password), "secret_key": secrets.token_hex(32)}
    atomic_json(CONFIG_PATH, config)
    print("Settings saved. Qwen3.5 4B is selected for this 8 GB PC.")
    print("Staff names are self-declared; the office password is shared. There is no account database.")


if __name__ == "__main__":
    main()
