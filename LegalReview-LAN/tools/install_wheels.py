"""Install our vendored, prebuilt wheels into the private embedded Python runtime."""
import sys
import zipfile
from pathlib import Path, PurePosixPath

root = Path(__file__).resolve().parent.parent
destination = root / "runtime" / "python" / "Lib" / "site-packages"
destination.mkdir(parents=True, exist_ok=True)
for wheel in sorted((root / "vendor" / "wheels").glob("*.whl")):
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            parts = PurePosixPath(info.filename).parts
            if not parts or ".." in parts or info.filename.startswith("/"):
                raise ValueError("Unsafe wheel path")
            if info.is_dir():
                continue
            if parts[0].endswith(".data"):
                if parts[1] in ("purelib", "platlib"):
                    parts = parts[2:]
                else:
                    continue  # No console scripts needed: we import packages directly.
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(info))
    print("Installed", wheel.name)
