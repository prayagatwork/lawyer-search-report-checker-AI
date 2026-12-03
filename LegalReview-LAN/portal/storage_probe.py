"""Exercise the actual report-file lifecycle without changing existing reviews."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from .storage import Store, replace_file, retry_file_access


def probe_report_folder(root, report=lambda message: None):
    root = Path(root)
    report("Checking creation, reopening, replacement and deletion in a new test folder...")
    with TemporaryDirectory(prefix=".legal-review-check-", dir=root) as temporary:
        store = Store(temporary)
        job = store.create("storage-check.pdf", "Storage check", "")
        job_id = job["id"]
        assert store.get(job_id)["id"] == job_id
        folder = store.folder(job_id)
        sample = b"Legal Review LAN storage test\n"
        staged = folder / "file-check.tmp"
        staged.write_bytes(sample)
        final = folder / "file-check.bin"
        replace_file(staged, final)
        if retry_file_access(final.read_bytes) != sample:
            raise OSError("The report folder returned different file contents.")

        def write_updates():
            for index in range(15):
                store.update(job_id, status="reviewing", probe_sequence=index)

        def read_updates():
            for _ in range(30):
                if store.get(job_id)["id"] != job_id:
                    raise OSError("A report status could not be read consistently.")

        with ThreadPoolExecutor(max_workers=2) as threads:
            futures = [threads.submit(write_updates), threads.submit(read_updates)]
            for future in futures:
                future.result()
        if store.get(job_id)["probe_sequence"] != 14:
            raise OSError("The final report status was not saved correctly.")
        retry_file_access(lambda: final.unlink())
    report("PASS: create, reopen, replace, concurrent status polling and cleanup.")
