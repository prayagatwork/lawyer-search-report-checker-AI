import io
import json
import shutil
from pathlib import Path
import pytest
import pymupdf
import requests
from werkzeug.security import generate_password_hash
from portal.config import ROOT
from portal.extract import extract_pdf, evidence
from portal.review import chunks, review_pages, validate_finding, rule_findings, screen_findings
from portal.focused import source_blocks, resolve_finding
from portal.reports import summary_pdf, detail_pdf
from portal.storage import Store, HostLock, now
from portal.server import create_app
from portal.worker import process_job


@pytest.fixture
def config(tmp_path):
    return {"storage_dir": str(tmp_path / "reports"), "password_hash": generate_password_hash("test-password"),
            "secret_key": "test-secret", "model": "qwen3.5:4b", "port": 8765,
            "ocr_language": "eng", "tessdata_dir": str(ROOT / "vendor" / "tessdata"),
            "context_tokens": 16384, "request_timeout": 3, "review_mode":"reasoned", "ollama_url": "http://127.0.0.1:11435"}


def pdf_bytes(texts):
    with pymupdf.open() as doc:
        for text in texts:
            doc.new_page().insert_textbox(pymupdf.Rect(40,40,560,780), text, fontsize=12)
        return doc.tobytes()


@pytest.fixture
def source(tmp_path):
    file = tmp_path / "sample.pdf"
    file.write_bytes(pdf_bytes([
        "SAMPLE PROPERTY LEGAL REPORT\nApplication DEMO-001\nT.P. Scheme No. 27/A\nConversion permission obtained: NO\nRevenue mutation: NO\nPermitted use: residential.\nProperty: Block 708, Final Plot 226.",
        "TITLE FLOW\nT.P. Scheme No. 27\nConversion permission obtained: YES\nOrder No. 1274 dated 22/07/2022 permits residential use.\nRevenue mutation: YES\nEntry 8416 dated 02/04/2025 records the purchaser."
    ]))
    return file


def mock_response(payload):
    if "decisions" in payload.get("format", {}).get("properties", {}):
        candidates = json.loads(payload["messages"][-1]["content"])["candidates"]
        return {"done":True,"done_reason":"stop","message":{"content":json.dumps({"decisions":[
            {"index":f["index"],"supported":True,"reason":"The question answer conflicts with the narrative."} for f in candidates]})}}
    response = {"done": True, "done_reason": "stop", "message": {"content": json.dumps({
        "findings": [{"title": "Conversion permission conflict", "severity": "high", "category": "contradiction",
                      "explanation": "The checklist says NO while the title flow says YES.",
                      "action": "Reconcile with the conversion order.",
                      "evidence": [{"page": 1, "quote": "Conversion permission obtained: NO"},
                                   {"page": 2, "quote": "Conversion permission obtained: YES"}]}],
        "facts": []})}}
    if "evidence_ids" in payload.get("format", {}).get("properties", {}).get("findings", {}).get("items", {}).get("properties", {}):
        parsed = json.loads(response["message"]["content"])
        for finding in parsed["findings"]:
            finding.pop("evidence")
            finding["evidence_ids"] = ["P1-B1", "P2-B1"]
        response["message"]["content"] = json.dumps({"findings":parsed["findings"]})
    return response


def test_source_ids_prevent_invented_quotations_or_wrong_page():
    pages = [{"page":1,"text":"First source page.","ocr":False}, {"page":2,"text":"Second source page.","ocr":False},
             {"page":3,"text":"16. Current owner in revenue records?\n\nNO\n\n" + "Long source text "*150,"ocr":False}]
    blocks = source_blocks(pages)
    assert blocks["P3-B1"] == {"page":3,"quote":"16. Current owner in revenue records? NO"}
    assert all(len(block["quote"]) <= 850 for block in blocks.values())
    assert all(evidence(pages, b["page"], b["quote"]) for b in blocks.values())
    assert resolve_finding({"title":"check", "evidence_ids":["P9-B1"]}, blocks) is None
    assert resolve_finding({"title":"check", "evidence_ids":["P3-B1"]}, blocks)["evidence"][0]["page"] == 3


def test_interpretation_screen_removes_false_alarm(source, config):
    pages, _ = extract_pdf(source, config["tessdata_dir"])
    candidate = validate_finding(json.loads(mock_response({})["message"]["content"])["findings"][0], pages)
    def reject(payload):
        return {"done":True,"message":{"content":json.dumps({"decisions":[{"index":0,"supported":False,"reason":"Unsupported inference"}]})}}
    kept, removed, warnings = screen_findings(pages, [candidate], config, transport=reject)
    assert not kept and len(removed) == 1 and not warnings


def test_failed_interpretation_screen_withholds_unchecked_candidate(source, config):
    pages, _ = extract_pdf(source, config["tessdata_dir"])
    candidate = validate_finding(json.loads(mock_response({})["message"]["content"])["findings"][0], pages)
    kept, removed, warnings = screen_findings(pages, [candidate], config, transport=lambda p:{"done":True,"message":{"content":"{\"decisions\":[]}"}})
    assert not kept and not removed and warnings


def test_extract_and_correct_page_reference(source, config):
    pages, warnings = extract_pdf(source, config["tessdata_dir"])
    assert len(pages) == 2 and not warnings
    assert evidence(pages, 2, "Conversion permission obtained: YES")
    assert evidence(pages, 1, "Conversion permission obtained: YES") is None
    assert evidence(pages, True, "Conversion permission obtained: NO") is None


def test_hallucinated_and_duplicate_evidence_are_rejected(source, config):
    pages, _ = extract_pdf(source, config["tessdata_dir"])
    finding = json.loads(mock_response({})["message"]["content"])["findings"][0]
    assert validate_finding(finding, pages)
    finding["evidence"][1]["quote"] = "Permission definitely exists on 01/01/2030"
    assert validate_finding(finding, pages) is None
    finding["evidence"][1] = finding["evidence"][0].copy()
    assert validate_finding(finding, pages) is None


def test_ai_failure_never_becomes_clean_review(source, config):
    pages, _ = extract_pdf(source, config["tessdata_dir"])
    def failed(payload):
        raise requests.Timeout("model not responding")
    result = review_pages(pages, config, transport=failed)
    assert not result["ai_complete"]
    assert result["coverage"]["sections_reviewed"] == 0
    assert result["warnings"]


def test_truncated_response_is_incomplete(source, config):
    pages, _ = extract_pdf(source, config["tessdata_dir"])
    result = review_pages(pages, config, transport=lambda p: mock_response(p) | {"done_reason": "length"})
    assert not result["ai_complete"]


def test_context_batches_retain_all_text_and_page_numbers():
    pages = [{"page": 1, "text": "UNIQUEONE "*2000, "ocr": False}, {"page": 2, "text": "UNIQUETWO "*2200, "ocr": False}]
    batches = chunks(pages, limit=13000)
    joined = "".join(batches)
    # Dense page split may divide a word; removal of page headers restores all source characters.
    import re
    clean = re.sub(r"\n--- ORIGINAL PDF PAGE \d+ ---\n", "", joined).replace("\n", "")
    assert clean == "".join(p["text"] for p in pages)
    assert len(batches) > 2
    assert all(len(b.encode()) <= 13000 for b in batches)


def test_no_generic_no_false_positive():
    assert not rule_findings([{"page":1,"text":"Minor interest: NO. Litigation: NO. Encumbrances: NO. Old Survey 996. Block 708.","ocr":False}])


def test_full_pipeline_one_page_and_detailed_pdf(source, config):
    store = Store(config["storage_dir"])
    job = store.create("sample.pdf", "Staff Member", "DEMO-001")
    shutil.copy2(source, store.folder(job["id"]) / "original.pdf")
    process_job(store, job["id"], config, transport=mock_response)
    record = store.get(job["id"])
    assert record["status"] == "issues_found" and record["complete"]
    folder = store.folder(job["id"])
    result = json.loads((folder / "findings.json").read_text())
    assert result["page_count"] == 2 and len(result["findings"]) == 2
    with pymupdf.open(folder / "discrepancy_report.pdf") as summary:
        assert len(summary) == 1
        assert "Conversion permission conflict" in summary[0].get_text()
    with pymupdf.open(folder / "detailed_report.pdf") as detailed:
        assert "Conversion permission obtained: YES" in "".join(p.get_text() for p in detailed)


def test_many_findings_summary_keeps_one_page_and_details_keep_all(tmp_path):
    f = json.loads(mock_response({})["message"]["content"])["findings"][0]
    f["source"] = "local_ai"
    findings = [f | {"id": f"F{i:02}", "title": f"Finding number {i:02}"} for i in range(1,31)]
    job = {"reference":"DEMO","filename":"sample.pdf","employee":"Staff","created_at":now(),"id":"a"*32}
    result = {"complete":True,"findings":findings,"warnings":[],"page_count":2,"model":"test","reviewed_at":now()}
    summary_pdf(tmp_path / "summary.pdf", job, result)
    detail_pdf(tmp_path / "detail.pdf", job, result)
    with pymupdf.open(tmp_path / "summary.pdf") as doc:
        assert len(doc) == 1 and "of 30 findings" in doc[0].get_text()
    with pymupdf.open(tmp_path / "detail.pdf") as doc:
        assert "Finding number 30" in "".join(p.get_text() for p in doc)


def test_storage_unique_and_restart_recovery(config):
    store = Store(config["storage_dir"])
    a, b = [store.create("same.pdf", "Staff", "same") for _ in range(2)]
    assert a["id"] != b["id"]
    store.update(a["id"], status="reviewing")
    store.recover()
    assert store.get(a["id"])["status"] == "interrupted"
    with pytest.raises(KeyError):
        store.get("../../config.local")


def test_exclusive_host_lock(config):
    a, b = HostLock(config["storage_dir"]), HostLock(config["storage_dir"])
    a.acquire()
    with pytest.raises(RuntimeError):
        b.acquire()
    a.release()
    b.acquire()
    b.release()


def test_api_auth_upload_and_path_protection(source, config, monkeypatch):
    monkeypatch.setattr("portal.server.model_status", lambda c: {"ready":True,"model":c["model"],"message":"Ready"})
    app = create_app(config, start_worker=False)
    client = app.test_client()
    assert client.get("/api/reviews").status_code == 401
    assert client.post("/api/login", json={"employee":"Staff","password":"test-password"}).status_code == 403
    headers = {"X-Legal-Review":"1"}
    assert client.post("/api/login", json={"employee":"Staff","password":"wrong"}, headers=headers).status_code == 401
    assert client.post("/api/login", json={"employee":"Staff","password":"test-password"}, headers=headers | {"Origin":"http://evil.example"}).status_code == 403
    assert client.post("/api/login", json={"employee":"Staff","password":"test-password"}, headers=headers).status_code == 200
    response = client.post("/api/reviews", data={"pdf":(io.BytesIO(source.read_bytes()),"same.pdf"),"reference":"DEMO"}, headers=headers)
    assert response.status_code == 201
    job_id = response.json["id"]
    assert client.get(f"/api/reviews/{job_id}/files/original.pdf").status_code == 200
    assert client.get(f"/api/reviews/{job_id}/files/config.local.json").status_code == 404
    assert client.get(f"/api/reviews/{job_id}/files/discrepancy_report.pdf").status_code == 409
    assert client.get("/static/../../config.local.json").status_code == 404
    assert client.post("/api/reviews", data={"pdf":(io.BytesIO(b"not pdf"),"fake.pdf")}, headers=headers).status_code == 400
    assert client.post(f"/api/reviews/{job_id}/retry", headers=headers).status_code == 409


def test_encrypted_pdf_rejected(tmp_path, config):
    with pymupdf.open() as doc:
        doc.new_page()
        file = tmp_path / "locked.pdf"
        doc.save(file, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    with pytest.raises(ValueError, match="Password-protected"):
        extract_pdf(file, config["tessdata_dir"])


def test_scanned_pdf_ocr(tmp_path, config):
    with pymupdf.open(stream=pdf_bytes(["SCANNED LEGAL REPORT\nConversion permission obtained: NO\nReference ABC 123456"]), filetype="pdf") as doc:
        pix = doc[0].get_pixmap(dpi=180)
        with pymupdf.open() as scan:
            scan.new_page().insert_image(doc[0].rect, pixmap=pix)
            scan.save(tmp_path / "scan.pdf")
    pages, warnings = extract_pdf(tmp_path / "scan.pdf", config["tessdata_dir"])
    assert pages[0]["ocr"] and "123456" in pages[0]["text"]
    assert not warnings
