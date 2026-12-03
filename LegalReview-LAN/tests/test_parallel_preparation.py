"""Exercise real PDF preparation while a single AI request is blocked."""
import shutil
import threading
import time

import pymupdf
import pytest

from portal import worker as worker_module
from portal.reports import summary_pdf
from portal.server import create_app
from portal.storage import now
from test_portal import config, source, mock_response


def wait_for(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("Expected worker state was not reached")


def test_next_pdf_is_prepared_while_ai_runs_once(source, config, monkeypatch):
    app = create_app(config, start_worker=False)
    store = app.extensions["review_store"]
    worker = app.extensions["review_worker"]
    release, entered = threading.Event(), threading.Event()
    active, maximum, calls = 0, 0, []
    original_review = worker_module.review_pages

    def controlled_review(pages, settings, progress, transport=None):
        nonlocal active, maximum
        active += 1
        maximum = max(maximum, active)
        calls.append(settings["review_mode"])
        entered.set()
        try:
            assert release.wait(10)
            return original_review(pages, settings, progress, transport=mock_response)
        finally:
            active -= 1

    monkeypatch.setattr(worker_module, "review_pages", controlled_review)
    jobs = [store.create("sample.pdf", "Staff", f"parallel-{i}") for i in range(2)]
    for job in jobs:
        shutil.copy2(source, store.folder(job["id"]) / "original.pdf")
    worker.start()
    worker.submit(jobs[0]["id"])
    try:
        assert entered.wait(8)
        worker.submit(jobs[1]["id"])
        second = jobs[1]["id"]
        wait_for(lambda: store.get(second).get("preliminary_ready"))
        assert store.get(jobs[0]["id"])["status"] == "reviewing"
        assert store.get(second)["status"] == "queued"
        assert maximum == 1 and calls == ["reasoned"]
        assert not (store.folder(second) / "findings.json").exists()

        client = app.test_client()
        assert client.get(f"/api/reviews/{second}/files/preliminary_report.pdf").status_code == 401
        with client.session_transaction() as session:
            session["employee"] = "Staff"
        record = client.get(f"/api/reviews/{second}").json
        assert "result" not in record
        assert record["preliminary_result"]["preliminary"]
        assert not record["preliminary_result"]["complete"]
        assert client.get(f"/api/reviews/{second}/files/discrepancy_report.pdf").status_code == 409
        response = client.get(f"/api/reviews/{second}/files/preliminary_report.pdf")
        assert response.status_code == 200
        with pymupdf.open(stream=response.data, filetype="pdf") as doc:
            assert len(doc) == 1
            assert "PRELIMINARY FINDINGS - AI REVIEW PENDING" in doc[0].get_text()
            assert "preliminary_details.pdf" in doc[0].get_text()
        response.close()
    finally:
        release.set()
    wait_for(lambda: all(store.get(j["id"])["status"] == "issues_found" for j in jobs))
    wait_for(lambda: not worker.pending)
    assert maximum == 1 and calls == ["reasoned", "reasoned"]
    final = client.get(f"/api/reviews/{second}").json
    assert final["result"]["complete"] and "preliminary_result" not in final
    assert final["ai_seconds"] >= 0
    assert client.get(f"/api/reviews/{second}/files/discrepancy_report.pdf").status_code == 200


def test_preparation_failure_does_not_stop_following_job(source, config, monkeypatch):
    app = create_app(config, start_worker=False)
    store, worker = app.extensions["review_store"], app.extensions["review_worker"]
    original_review = worker_module.review_pages
    monkeypatch.setattr(worker_module, "review_pages", lambda pages, settings, progress, transport=None:
                        original_review(pages, settings, progress, transport=mock_response))
    bad = store.create("bad.pdf", "Staff", "bad")
    (store.folder(bad["id"]) / "original.pdf").write_bytes(b"invalid PDF")
    good = store.create("sample.pdf", "Staff", "good")
    shutil.copy2(source, store.folder(good["id"]) / "original.pdf")
    worker.submit(bad["id"])
    worker.submit(good["id"])
    worker.start()
    wait_for(lambda: store.get(good["id"])["status"] == "issues_found")
    wait_for(lambda: not worker.pending)
    assert store.get(bad["id"])["status"] == "failed"
    assert not store.get(bad["id"]).get("preliminary_ready")


def test_failed_ai_keeps_preliminary_evidence_available(source, config, monkeypatch):
    app = create_app(config, start_worker=False)
    store = app.extensions["review_store"]
    job = store.create("sample.pdf", "Staff", "failed AI")
    shutil.copy2(source, store.folder(job["id"]) / "original.pdf")
    def failed(*args, **kwargs):
        raise RuntimeError("Simulated engine failure")
    monkeypatch.setattr(worker_module, "review_pages", failed)
    worker_module.process_job(store, job["id"], config)
    assert store.get(job["id"])["status"] == "failed"
    client = app.test_client()
    with client.session_transaction() as session:
        session["employee"] = "Staff"
    record = client.get(f"/api/reviews/{job['id']}").json
    assert record["preliminary_result"]["findings"]
    assert not record["preliminary_result"]["complete"]
    assert client.get(f"/api/reviews/{job['id']}/files/detailed_report.pdf").status_code == 409
    monkeypatch.setattr("portal.server.model_status", lambda c: {"ready": True})
    response = client.post(f"/api/reviews/{job['id']}/retry", headers={"X-Legal-Review": "1"})
    assert response.status_code == 200
    assert not store.get(job["id"])["preliminary_ready"]
    assert client.get(f"/api/reviews/{job['id']}/files/preliminary_report.pdf").status_code == 409
    assert (store.folder(job["id"]) / "history" / "attempt-001" / "preliminary_report.pdf").exists()


def test_pending_limit_applies_to_both_worker_stages(config):
    import queue
    worker = worker_module.Worker(None, config)
    for i in range(40):
        worker.submit(str(i))
        worker.queue.get_nowait()  # Simulate movement to the preparation/AI stage.
        worker.queue.task_done()
    assert worker.full()
    with pytest.raises(queue.Full):
        worker.submit("40")
    worker.finished("0")
    worker.submit("40")
    assert len(worker.pending) == 40


def test_preliminary_without_findings_never_looks_like_clearance(tmp_path):
    job = {"reference": "Preliminary", "filename": "sample.pdf", "employee": "Staff", "created_at": now(), "id": "a"*32}
    result = {"complete": False, "preliminary": True, "findings": [], "warnings": [], "page_count": 1}
    summary_pdf(tmp_path / "preliminary.pdf", job, result)
    with pymupdf.open(tmp_path / "preliminary.pdf") as doc:
        text = doc[0].get_text()
        assert "AI REVIEW PENDING" in text and "AI analysis is still pending" in text
        assert "NO ISSUES FLAGGED" not in text
