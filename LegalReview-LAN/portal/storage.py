import json
import errno
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def retry_file_access(operation):
    """Allow brief Windows/SMB sharing blocks to clear; preserve permanent errors."""
    delays = (0.05, 0.1, 0.2, 0.4, 0.8)
    for attempt in range(len(delays) + 1):
        try:
            return operation()
        except OSError as exc:
            blocked = (isinstance(exc, PermissionError) or exc.errno == errno.EBUSY
                       or getattr(exc, "winerror", None) in (5, 32, 33))
            if not blocked or attempt == len(delays):
                raise
            time.sleep(delays[attempt])


def read_json(path):
    text = retry_file_access(lambda: Path(path).read_text(encoding="utf-8"))
    return json.loads(text)


def replace_file(source, destination):
    retry_file_access(lambda: os.replace(source, destination))


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temporary, path)
    finally:
        retry_file_access(lambda: temporary.unlink(missing_ok=True))


class HostLock:
    """OS-backed exclusive lock: released automatically after a crash, including on Windows."""
    def __init__(self, root):
        self.path = Path(root) / ".portal.lock"
        self.handle = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+b")
        self.handle.seek(0, 2)
        if self.handle.tell() == 0:
            self.handle.write(b"0")
            self.handle.flush()
        self.handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.handle = None
            raise RuntimeError("Another portal is already using this report folder. Use only one host.")

    def release(self):
        if self.handle:
            self.handle.close()
            self.handle = None


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.guard = threading.RLock()

    def folder(self, job_id):
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            raise KeyError("Review not found.")
        folder = self.root / job_id
        # Do not follow a folder substituted with a symlink outside the share.
        if folder.is_symlink() or folder.resolve().parent != self.root.resolve():
            raise KeyError("Invalid review folder.")
        return folder

    def create(self, filename, employee, reference):
        with self.guard:
            job_id = uuid.uuid4().hex
            folder = self.folder(job_id)
            folder.mkdir()
            record = {"id": job_id, "filename": filename, "employee": employee,
                      "reference": reference, "created_at": now(), "updated_at": now(),
                      "status": "receiving", "message": "Receiving PDF", "attempts": 0}
            atomic_json(folder / "review.json", record)
            return record

    def get(self, job_id):
        # Windows readers may deny replacement while their handle is open.
        # Use the writer's lock for reads as well, including browser polling.
        with self.guard:
            try:
                return read_json(self.folder(job_id) / "review.json")
            except FileNotFoundError:
                raise KeyError("Review not found.")

    def update(self, job_id, **changes):
        with self.guard:
            record = self.get(job_id)
            record.update(changes, updated_at=now())
            atomic_json(self.folder(job_id) / "review.json", record)
            return record

    def list(self):
        records = []
        for file in self.root.glob("*/review.json"):
            try:
                records.append(self.get(file.parent.name))
            except PermissionError:
                # An inaccessible review must not silently disappear from history.
                raise
            except (KeyError, OSError, ValueError):
                continue
        return sorted(records, key=lambda x: x["created_at"], reverse=True)

    def recover(self):
        for record in self.list():
            if record["status"] in ("receiving", "queued", "extracting", "reviewing", "writing"):
                self.update(record["id"], status="interrupted",
                            message="The host stopped before completion. Retry this review.")
