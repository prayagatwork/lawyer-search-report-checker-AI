import logging
import queue
import threading
import time
from .extract import extract_pdf
from .review import review_pages, rule_findings, deduplicate
from .reports import summary_pdf, detail_pdf
from .storage import atomic_json, now, replace_file


def prepare_job(store, job_id, config):
    """Read and check the PDF without loading or calling the AI model."""
    job = store.get(job_id)
    folder = store.folder(job_id)
    started = time.monotonic()
    store.update(job_id, status="extracting", message="Reading PDF pages and scans", attempts=job["attempts"]+1,
                 preliminary_ready=False, complete=False)
    pages, extraction_warnings = extract_pdf(folder / "original.pdf", config["tessdata_dir"], config["ocr_language"])
    atomic_json(folder / "extracted_text.json", pages)
    preliminary = {"findings": deduplicate(rule_findings(pages)), "complete": False, "preliminary": True,
                   "warnings": extraction_warnings + ["Preliminary document checks only. AI analysis is pending and may identify additional issues."],
                   "page_count": len(pages), "model": "Document checks only", "review_mode": "preliminary",
                   "reviewed_at": now(), "original_sha256": job.get("sha256"),
                   "elapsed_seconds": round(time.monotonic()-started, 2)}
    preliminary_job = job | {"details_filename": "preliminary_details.pdf"}
    for name, writer in (("preliminary_report.pdf", summary_pdf), ("preliminary_details.pdf", detail_pdf)):
        temp = folder / (name + ".tmp")
        writer(temp, preliminary_job, preliminary)
        replace_file(temp, folder / name)
    atomic_json(folder / "preliminary_findings.json", preliminary)
    store.update(job_id, status="queued", message="Preliminary checks ready; waiting for full AI review",
                 page_count=len(pages), preliminary_ready=True,
                 preliminary_finding_count=len(preliminary["findings"]),
                 preliminary_seconds=round(time.monotonic()-started, 2))
    return job, pages, extraction_warnings, started


def analyze_job(store, job_id, config, prepared, transport=None):
    job, pages, extraction_warnings, started = prepared
    folder = store.folder(job_id)
    ai_started = time.monotonic()
    store.update(job_id, status="reviewing", message="Starting full local AI review")
    result = review_pages(pages, config, lambda message: store.update(job_id, message=message), transport)
    result["warnings"] = extraction_warnings + result["warnings"]
    result["complete"] = result.pop("ai_complete") and not extraction_warnings
    result.update(page_count=len(pages), reviewed_at=now(), original_sha256=job.get("sha256"),
                  elapsed_seconds=round(time.monotonic()-started, 2), ai_seconds=round(time.monotonic()-ai_started, 2))
    store.update(job_id, status="writing", message="Saving reports to the shared folder")
    for name, writer in (("discrepancy_report.pdf", summary_pdf), ("detailed_report.pdf", detail_pdf)):
        temp = folder / (name + ".tmp")
        writer(temp, job, result)
        replace_file(temp, folder / name)
    atomic_json(folder / "findings.json", result)
    status = "issues_found" if result["findings"] else "no_issues_flagged"
    if not result["complete"]:
        status = "incomplete"
    store.update(job_id, status=status, message="Review ready" if result["complete"] else "Review incomplete: read coverage notes",
                 finding_count=len(result["findings"]), complete=result["complete"],
                 elapsed_seconds=round(time.monotonic()-started, 2), ai_seconds=result["ai_seconds"],
                 review_mode=result.get("review_mode"))


def record_failure(store, job_id, exc):
    logging.exception("Review failed: %s", job_id)
    message = str(exc) if isinstance(exc, ValueError) else "Processing failed. Check the host logs and folder access, then retry."
    store.update(job_id, status="failed", message=message, complete=False)


def process_job(store, job_id, config, transport=None):
    """Sequential entry point for diagnostics and pipeline tests."""
    try:
        prepared = prepare_job(store, job_id, config)
        analyze_job(store, job_id, config, prepared, transport)
    except Exception as exc:
        record_failure(store, job_id, exc)


class Worker:
    MAX_JOBS = 40

    def __init__(self, store, config):
        self.store, self.config = store, config
        self.queue = queue.Queue(maxsize=self.MAX_JOBS)
        self.prepared_queue = queue.Queue(maxsize=self.MAX_JOBS)
        self.guard = threading.Lock()
        self.pending = set()
        self.thread = threading.Thread(target=self.run, name="legal-review-preparation", daemon=True)
        self.ai_thread = threading.Thread(target=self.run_ai, name="legal-review-ai", daemon=True)

    def full(self):
        with self.guard:
            return len(self.pending) >= self.MAX_JOBS or self.queue.full()

    def submit(self, job_id):
        with self.guard:
            if job_id in self.pending or len(self.pending) >= self.MAX_JOBS:
                raise queue.Full
            self.queue.put_nowait(job_id)
            self.pending.add(job_id)

    def queued_count(self):
        return self.queue.qsize() + self.prepared_queue.qsize()

    def finished(self, job_id):
        with self.guard:
            self.pending.discard(job_id)

    def start(self):
        self.thread.start()
        self.ai_thread.start()

    def run(self):
        while True:
            job_id = self.queue.get()
            try:
                prepared = prepare_job(self.store, job_id, self.config)
                self.prepared_queue.put((job_id, prepared))
            except Exception as exc:
                try:
                    record_failure(self.store, job_id, exc)
                except Exception:
                    logging.exception("Could not persist review state: %s", job_id)
                self.finished(job_id)
            finally:
                self.queue.task_done()

    def run_ai(self):
        # Keep one model request active: the 8 GB host has no RAM/CPU headroom
        # for concurrent model contexts. PDF preparation runs independently.
        while True:
            job_id, prepared = self.prepared_queue.get()
            try:
                analyze_job(self.store, job_id, self.config, prepared)
            except Exception as exc:
                try:
                    record_failure(self.store, job_id, exc)
                except Exception:
                    logging.exception("Could not persist review state: %s", job_id)
            finally:
                self.finished(job_id)
                self.prepared_queue.task_done()
