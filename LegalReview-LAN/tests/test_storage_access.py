import errno
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash
from portal import storage
from portal.server import create_app
from tools.check_storage import check_storage


@pytest.fixture
def store(tmp_path):
    return storage.Store(tmp_path / "reports")


def test_read_recovers_after_brief_nas_access_denial(store, monkeypatch):
    job = store.create("sample.pdf", "Staff", "")
    original = Path.read_text
    attempts, sleeps = [], []

    def temporarily_blocked(path, *args, **kwargs):
        attempts.append(path)
        if len(attempts) <= 2:
            raise PermissionError(errno.EACCES, "Temporary access block", str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", temporarily_blocked)
    monkeypatch.setattr(storage.time, "sleep", sleeps.append)
    assert store.get(job["id"]) == job
    assert len(attempts) == 3 and sleeps == [0.05, 0.1]


def test_atomic_replace_recovers_without_losing_status(store, monkeypatch):
    job = store.create("sample.pdf", "Staff", "")
    replace = storage.os.replace
    attempts = []

    def blocked_once(source, destination):
        attempts.append(destination)
        if len(attempts) == 1:
            exc = PermissionError(errno.EACCES, "Sharing violation", str(destination))
            exc.winerror = 32
            raise exc
        return replace(source, destination)

    monkeypatch.setattr(storage.os, "replace", blocked_once)
    monkeypatch.setattr(storage.time, "sleep", lambda _: None)
    store.update(job["id"], status="reviewing")
    assert store.get(job["id"])["status"] == "reviewing"
    assert len(attempts) == 2
    assert not list(store.folder(job["id"]).glob("*.tmp"))


def test_permanently_blocked_replace_preserves_previous_record(store, monkeypatch):
    job = store.create("sample.pdf", "Staff", "")
    attempts = []

    def denied(source, destination):
        attempts.append(destination)
        raise PermissionError(errno.EACCES, "NAS denies replacement", str(destination))

    monkeypatch.setattr(storage.os, "replace", denied)
    monkeypatch.setattr(storage.time, "sleep", lambda _: None)
    with pytest.raises(PermissionError):
        store.update(job["id"], status="reviewing")
    assert len(attempts) == 6
    assert store.get(job["id"]) == job
    assert not list(store.folder(job["id"]).glob("*.tmp"))


def test_reader_waits_for_in_progress_metadata_update(store):
    job = store.create("sample.pdf", "Staff", "")
    started = threading.Event()

    def read():
        started.set()
        return store.get(job["id"])

    with ThreadPoolExecutor(max_workers=1) as pool:
        with store.guard:
            future = pool.submit(read)
            assert started.wait(2)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.1)
            store.update(job["id"], status="reviewing")
        assert future.result(timeout=2)["status"] == "reviewing"


def test_disk_full_is_not_retried(monkeypatch):
    attempts = []

    def disk_full():
        attempts.append(1)
        raise OSError(errno.ENOSPC, "Disk full")

    monkeypatch.setattr(storage.time, "sleep", lambda _: pytest.fail("Disk full must not be retried"))
    with pytest.raises(OSError) as caught:
        storage.retry_file_access(disk_full)
    assert caught.value.errno == errno.ENOSPC and len(attempts) == 1


def test_persistent_denial_is_visible_in_review_and_history(store, monkeypatch):
    job = store.create("sample.pdf", "Staff", "")
    config = {"storage_dir": str(store.root), "secret_key":"test-secret",
              "password_hash":generate_password_hash("test-password")}
    app = create_app(config, start_worker=False)
    client = app.test_client()
    with client.session_transaction() as session:
        session["employee"] = "Staff"
    original = Path.read_text
    attempts = []

    def denied(path, *args, **kwargs):
        if path.name == "review.json":
            attempts.append(path)
            raise PermissionError(errno.EACCES, "Access denied", str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", denied)
    monkeypatch.setattr(storage.time, "sleep", lambda _: None)
    for url in ("/api/reviews/" + job["id"], "/api/reviews"):
        response = client.get(url)
        assert response.status_code == 503
        assert response.json["code"] == "report_file_access_denied"
        assert "CHECK_REPORT_FOLDER.cmd" in response.json["error"]
        assert "test-secret" not in response.text
    assert len(attempts) == 12


def test_folder_probe_and_diagnostics_preserve_existing_reviews(store):
    job = store.create("existing.pdf", "Staff", "")
    before = {p.relative_to(store.root):p.read_bytes() for p in store.root.rglob("*") if p.is_file()}
    messages = []
    check_storage({"storage_dir":str(store.root)}, messages.append, job["id"])
    after = {p.relative_to(store.root):p.read_bytes() for p in store.root.rglob("*") if p.is_file()}
    assert before == after
    assert not list(store.root.glob(".legal-review-check-*"))
    assert any("existing review status file(s) readable" in message for message in messages)


def test_diagnostics_detect_denial_on_existing_file_even_when_new_files_work(store, monkeypatch):
    job = store.create("existing.pdf", "Staff", "")
    path = store.folder(job["id"]) / "review.json"
    read = Path.read_text
    messages = []

    def denied_existing(candidate, *args, **kwargs):
        if candidate == path:
            raise PermissionError(errno.EACCES, "Existing record is not readable", str(candidate))
        return read(candidate, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", denied_existing)
    monkeypatch.setattr(storage.time, "sleep", lambda _: None)
    with pytest.raises(PermissionError):
        check_storage({"storage_dir":str(store.root)}, messages.append, job["id"])
    assert any("PASS: create" in message for message in messages)
    assert not list(store.root.glob(".legal-review-check-*"))
