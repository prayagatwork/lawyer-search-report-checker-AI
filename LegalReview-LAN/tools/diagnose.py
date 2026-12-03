import argparse
import sys
import tempfile
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pymupdf
import flask
import waitress
import reportlab
from portal.config import ROOT, load_config
from portal.extract import extract_pdf
from portal.review import model_status, client
from portal.storage_probe import probe_report_folder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages-only", action="store_true")
    parser.add_argument("--inference", action="store_true", help="Load the configured model to verify local inference")
    args = parser.parse_args()
    print("Python:", sys.version.split()[0], "| PDF:", pymupdf.VersionBind)
    print("Portal and report packages: OK")
    # Real OCR check against a generated scan, not just a language-file existence check.
    with tempfile.TemporaryDirectory() as temp:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((45, 80), "LEGAL REVIEW OCR TEST 12345", fontsize=24)
        bitmap = page.get_pixmap(dpi=150)
        scan = pymupdf.open()
        scan.new_page().insert_image(page.rect, pixmap=bitmap)
        filename = Path(temp) / "scan.pdf"
        scan.save(filename)
        scan.close()
        doc.close()
        pages, warnings = extract_pdf(filename, ROOT / "vendor" / "tessdata")
        if "12345" not in pages[0]["text"]:
            raise RuntimeError("OCR self-check failed.")
        print("English scanned-PDF OCR: OK")
    if not args.packages_only:
        config = load_config()
        print("Report folder:", config["storage_dir"])
        probe_report_folder(config["storage_dir"], print)
        status = model_status(config)
        print("AI:", status["message"], "|", status["model"])
        if not status["ready"]:
            sys.exit(2)
        if args.inference:
            print("Loading the local model for a memory/inference check. Please wait...", flush=True)
            payload = {"model":config["model"],"stream":False,"keep_alive":"2m",
                       "messages":[{"role":"user","content":"Return JSON: {\"ready\":true}"}],
                       "format":{"type":"object","properties":{"ready":{"type":"boolean","enum":[True]}},"required":["ready"],"additionalProperties":False},
                       "options":{"num_ctx":config["context_tokens"],"num_predict":64,"temperature":0}}
            if "instruct-2507" not in config["model"]:
                payload["think"] = False
            with client() as session:
                response = session.post(config["ollama_url"]+"/api/chat",json=payload,timeout=(5,300))
                response.raise_for_status()
                output = response.json()
            if not output.get("done") or output.get("done_reason") == "length" or json.loads(output["message"]["content"]).get("ready") is not True:
                raise RuntimeError("Local inference self-check did not complete. Close other apps and retry.")
            print("Configured model loaded and local inference completed: OK")


if __name__ == "__main__":
    main()
