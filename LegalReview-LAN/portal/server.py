import hashlib
import logging
import queue
import threading
import time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit
from flask import Flask, jsonify, request, session, send_file
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash
from .config import ROOT
from .storage import Store, read_json
from .worker import Worker
from .review import model_status

FINISHED = {"issues_found", "no_issues_flagged", "incomplete"}
PRELIMINARY_FILES = {"preliminary_report.pdf", "preliminary_details.pdf", "preliminary_findings.json"}
PUBLIC_FILES = {"original.pdf", "discrepancy_report.pdf", "detailed_report.pdf", "findings.json", "extracted_text.json"} | PRELIMINARY_FILES


def create_app(config, start_worker=True):
    app = Flask(__name__, static_folder=str(ROOT / "portal" / "static"), static_url_path="/static")
    app.config.update(SECRET_KEY=config["secret_key"], MAX_CONTENT_LENGTH=30*1024*1024,
                      MAX_FORM_MEMORY_SIZE=100_000, MAX_FORM_PARTS=12,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=10), SESSION_COOKIE_NAME="legal_review_session")
    store = Store(config["storage_dir"])
    worker = Worker(store, config)
    app.extensions.update(review_store=store, review_worker=worker)
    if start_worker:
        store.recover()
        worker.start()
    attempts, auth_guard = {}, threading.Lock()

    @app.before_request
    def protect():
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and urlsplit(origin).netloc != request.host:
                return jsonify(error="Cross-site request blocked."), 403
            if request.headers.get("X-Legal-Review") != "1":
                return jsonify(error="Open the portal to perform this action."), 403
        if request.path.startswith("/api/") and request.path not in ("/api/login", "/api/health"):
            if not session.get("employee"):
                return jsonify(error="Please sign in."), 401

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error="PDF is too large (maximum 30 MB)." if exc.code == 413 else exc.description), exc.code

    @app.errorhandler(KeyError)
    def not_found(exc):
        return jsonify(error="Review not found."), 404

    @app.errorhandler(Exception)
    def unavailable(exc):
        logging.exception("Portal request failed: %s %s", request.method, request.path)
        if isinstance(exc, PermissionError):
            return jsonify(error="The host cannot access a report file in the shared folder. "
                           "Run CHECK_REPORT_FOLDER.cmd on the host to check file access. "
                           "If access stays denied, check the NAS permissions for the account used by the host.",
                           code="report_file_access_denied"), 503
        return jsonify(error="The host could not complete this request. Check folder access and the host log."), 503

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(service="legal-review-lan", status="running")

    @app.post("/api/login")
    def login():
        body = request.get_json(silent=True) or {}
        employee = str(body.get("employee", "")).strip()
        password = str(body.get("password", ""))
        if not 2 <= len(employee) <= 80 or len(password) > 256:
            return jsonify(error="Enter your name and office password."), 400
        address = request.remote_addr
        with auth_guard:
            cutoff = time.monotonic()-60
            for key in list(attempts):
                attempts[key] = [t for t in attempts[key] if t > cutoff]
                if not attempts[key]:
                    del attempts[key]
            if len(attempts.get(address, [])) >= 10:
                return jsonify(error="Too many sign-in attempts. Wait a minute."), 429
            attempts.setdefault(address, []).append(time.monotonic())
        if not check_password_hash(config["password_hash"], password):
            return jsonify(error="Incorrect office password."), 401
        session.clear()
        session["employee"] = employee
        session.permanent = True
        return jsonify(employee=employee)

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/session")
    def current():
        return jsonify(employee=session["employee"])

    @app.get("/api/status")
    def status():
        return jsonify(ai=model_status(config), queued=worker.queued_count(), storage_dir=str(store.root))

    @app.get("/api/reviews")
    def reviews():
        return jsonify(reviews=store.list()[:150])

    @app.post("/api/reviews")
    def upload():
        file = request.files.get("pdf")
        reference = request.form.get("reference", "").strip()
        if not file or not file.filename or not file.filename.lower().endswith(".pdf"):
            return jsonify(error="Choose a PDF file."), 400
        if len(reference) > 140 or len(file.filename) > 240:
            return jsonify(error="Reference or filename is too long."), 400
        header = file.stream.read(1024)
        file.stream.seek(0)
        if b"%PDF-" not in header:
            return jsonify(error="This file does not appear to be a PDF."), 400
        if not model_status(config)["ready"]:
            return jsonify(error="Local AI is not ready. Start it on the host before uploading."), 503
        with store.guard:
            if worker.full():
                return jsonify(error="The queue is full. Please try again shortly."), 429
            filename = file.filename.replace("\\", "/").split("/")[-1]
            record = store.create(filename, session["employee"], reference)
            try:
                path = store.folder(record["id"]) / "original.pdf"
                file.save(path)
                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                record = store.update(record["id"], status="queued", message="Waiting in queue", sha256=digest)
                worker.submit(record["id"])
            except Exception:
                store.update(record["id"], status="failed", message="Upload was interrupted. Upload the PDF again.")
                raise
        return jsonify(record), 201

    @app.get("/api/reviews/<job_id>")
    def review(job_id):
        record = store.get(job_id)
        if record["status"] in FINISHED:
            record["result"] = read_json(store.folder(job_id) / "findings.json")
        elif record.get("preliminary_ready"):
            record["preliminary_result"] = read_json(store.folder(job_id) / "preliminary_findings.json")
        return jsonify(record)

    @app.post("/api/reviews/<job_id>/retry")
    def retry(job_id):
        if not model_status(config)["ready"]:
            return jsonify(error="Local AI is not ready."), 503
        with store.guard:
            record = store.get(job_id)
            if record["status"] not in ("failed", "interrupted", "incomplete"):
                return jsonify(error="Only failed, interrupted or incomplete reviews can be retried."), 409
            if worker.full():
                return jsonify(error="The queue is full."), 429
            # Preserve the previous generated review before a retry.
            folder = store.folder(job_id)
            files = [folder / n for n in PUBLIC_FILES if n != "original.pdf" and (folder / n).exists()]
            if files:
                import shutil
                archive = folder / "history" / f"attempt-{record['attempts']:03}"
                archive.mkdir(parents=True, exist_ok=True)
                for file in files:
                    shutil.copy2(file, archive / file.name)
            store.update(job_id, status="queued", message="Retry queued", complete=False, preliminary_ready=False)
            worker.submit(job_id)
        return jsonify(ok=True)

    @app.get("/api/reviews/<job_id>/files/<name>")
    def download(job_id, name):
        if name not in PUBLIC_FILES:
            raise KeyError(name)
        record = store.get(job_id)
        if name in PRELIMINARY_FILES:
            if not record.get("preliminary_ready"):
                return jsonify(error="Preliminary report not ready yet."), 409
        elif name != "original.pdf" and record["status"] not in FINISHED:
            return jsonify(error="Report not ready yet."), 409
        path = store.folder(job_id) / name
        if not path.is_file() or path.is_symlink():
            raise KeyError(name)
        return send_file(path, as_attachment=request.args.get("download") == "1",
                         download_name=name, conditional=True)
    return app
