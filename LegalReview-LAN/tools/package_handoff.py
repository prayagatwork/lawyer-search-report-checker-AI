"""Build the Windows transfer ZIP from an explicit list, excluding secrets and test data."""
import hashlib
import json
import zipfile
from pathlib import Path
from build_status_launcher import build as build_status_launcher

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT.parent / "LegalReview_LAN_Windows_8GB.zip"


def main():
    build_status_launcher()
    vendor_files = sorted([p for p in (ROOT / "vendor").rglob("*")
                           if p.is_file() and p.name != "manifest.json"])
    manifest = {"files": [{"path": str(p.relative_to(ROOT)).replace("\\", "/"),
                           "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes":p.stat().st_size}
                          for p in vendor_files]}
    (ROOT / "vendor" / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    paths = []
    for folder in ("portal", "windows", "tools", "tests", "vendor", "validation", "examples"):
        base = ROOT / folder
        if base.exists():
            paths.extend(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for pattern in ("*.cmd", "*.txt", "*.md"):
        paths.extend(ROOT.glob(pattern))
    paths += [ROOT / "run_portal.py", ROOT / "Setup_LegalReview.exe"]
    paths = sorted(set(paths))
    forbidden = {".build-venv", ".test-output", "config.local.json", ".env", "data", "logs", "runtime"}
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in paths:
            rel = path.relative_to(ROOT)
            if any(part in forbidden for part in rel.parts):
                raise RuntimeError("Private build file selected: " + str(rel))
            data = path.read_bytes()
            if path.suffix in (".cmd", ".ps1", ".txt"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            archive.writestr("LegalReview-LAN/" + rel.as_posix(), data)
    with zipfile.ZipFile(OUTPUT) as archive:
        assert archive.testzip() is None
        print(f"ZIP: {OUTPUT}\nFiles: {len(archive.infolist())}\nSize: {OUTPUT.stat().st_size/1024/1024:.1f} MB")
    digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
    checksum = OUTPUT.with_suffix(".zip.sha256.txt")
    checksum.write_text(f"{digest}  {OUTPUT.name}\n", encoding="ascii")
    print("SHA256:", digest)


if __name__ == "__main__":
    main()
