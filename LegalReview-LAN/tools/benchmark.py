"""Optional developer validation. Cloud API is used ONLY with explicit --provider openai."""
import argparse
import json
import os
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests
from portal.config import ROOT
from portal.extract import extract_pdf
from portal.review import SYSTEM, SCHEMA, review_pages, validate_finding, deduplicate, client
from portal.storage import atomic_json, now
from portal.reports import summary_pdf, detail_pdf


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["local", "openai"], required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--reasoned", action="store_true", help="Test a slower, local reasoning review")
    parser.add_argument("--reuse-detection",type=Path,help="Validation only: reuse a captured source-analysis response; recheck interpretations live")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    pages, warnings = extract_pdf(args.source, ROOT / "vendor" / "tessdata")
    atomic_json(args.out / "pages.json", pages)
    started = time.monotonic()
    if args.provider == "local":
        config = {"model": args.model or "qwen3.5:4b", "context_tokens": 12288, "request_timeout": 1800,
                  "ollama_url": "http://127.0.0.1:11435"}
        if args.reasoned:
            config.update(review_mode="reasoned",context_tokens=16384)
        call_number = 0
        cached_seconds = 0
        if args.reuse_detection:
            if not args.reasoned or json.loads((args.reuse_detection.parent/"pages.json").read_text()) != pages:
                raise SystemExit("Cached detection requires reasoned mode and exactly the same extracted pages.")
        def traced_transport(payload):
            nonlocal call_number,cached_seconds
            call_number += 1
            if call_number == 1 and args.reuse_detection:
                data = json.loads(args.reuse_detection.read_text())
                if data.get("model") != config["model"] or data.get("done_reason") != "stop":
                    raise ValueError("Cached response model/status does not match this validation.")
                cached_seconds = data.get("total_duration",0)/1e9
                print("Reusing recorded source analysis; executing the current explicit checks and evidence filters.",flush=True)
            else:
                with client() as session:
                    response = session.post(config["ollama_url"] + "/api/chat", json=payload, timeout=(5, 1800))
                    response.raise_for_status()
                    data = response.json()
            atomic_json(args.out / f"local_response_{call_number}.json", data)
            return data
        result = review_pages(pages, config, lambda message: print(message, flush=True), transport=traced_transport)
        result["complete"] = result.pop("ai_complete") and not warnings
        result["review_mode"] = config.get("review_mode","focused")
        if args.reuse_detection:
            result["validation_note"] = f"A recorded local source-analysis response was reused after verifying identical extracted pages. Current explicit checks and evidence filters were executed; {call_number-1} additional model screening calls were needed."
            result["cached_detection_seconds"] = round(cached_seconds,2)
    else:
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise SystemExit("OPENAI_API_KEY is not set; no cloud request was made.")
        model = args.model or "gpt-6-astra"
        text = "\n".join(f"--- ORIGINAL PDF PAGE {p['page']} ---\n{p['text']}" for p in pages)
        payload = {"model": model, "store": False, "reasoning": {"effort": "high"},
                   "instructions": SYSTEM + "\nReview the complete document independently. Return all material issues, including less obvious evidence gaps. Return facts as an empty array. Keep quotations under 800 characters each.",
                   "input": [{"role":"user","content":[{"type":"input_text","text":text}]}],
                   "text": {"format": {"type":"json_schema","name":"legal_review","strict":True,"schema":SCHEMA}},
                   "max_output_tokens": 16000}
        print(f"Running independent OpenAI baseline: {model}", flush=True)
        with requests.Session() as session:
            session.trust_env = False
            response = session.post("https://api.openai.com/v1/responses", headers={"Authorization":"Bearer " + key},
                                    json=payload, timeout=(30, 900))
        if not response.ok:
            # Never echo API messages, which can include fragments of a rejected secret.
            try:
                code = response.json().get("error", {}).get("code")
            except ValueError:
                code = "unknown"
            raise SystemExit(f"OpenAI request failed: HTTP {response.status_code}, code={code}")
        response_json = response.json()
        atomic_json(args.out / "openai_response.json", response_json)
        if response_json.get("status") != "completed":
            raise SystemExit("OpenAI baseline did not complete; see its saved status.")
        output_text = "".join(part.get("text", "") for item in response_json.get("output", [])
                              if item.get("type") == "message" for part in item.get("content", [])
                              if part.get("type") == "output_text")
        parsed = json.loads(output_text)
        checked = [validate_finding(item, pages) for item in parsed["findings"]]
        rejected = sum(item is None for item in checked)
        for item in checked:
            if item:
                item["source"] = "openai_baseline"
        result = {"findings": deduplicate([item for item in checked if item]),
                  "warnings": [f"{rejected} baseline findings failed exact evidence matching."] if rejected else [],
                  "complete": not warnings and not rejected, "model": response_json.get("model", model),
                  "usage": response_json.get("usage"), "raw_finding_count": len(parsed["findings"])}
    result["warnings"] = warnings + result["warnings"]
    result.update(page_count=len(pages), reviewed_at=now(), elapsed_seconds=round(time.monotonic()-started, 2))
    if args.provider == "local" and args.reuse_detection:
        result["elapsed_seconds"] = round(result["elapsed_seconds"]+cached_seconds,2)
    atomic_json(args.out / "findings.json", result)
    job = {"reference": "Sample validation - " + args.provider, "filename": args.source.name,
           "employee": "Validation run", "id": "benchmark", "created_at": now()}
    summary_pdf(args.out / "summary.pdf", job, result)
    detail_pdf(args.out / "details.pdf", job, result)
    print(json.dumps({"model":result["model"],"findings":len(result["findings"]),"complete":result["complete"],
                      "warnings":result["warnings"],"seconds":result["elapsed_seconds"]}), flush=True)


if __name__ == "__main__":
    main()
