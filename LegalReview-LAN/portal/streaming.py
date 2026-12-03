"""Read local Ollama output as it arrives, without exposing model reasoning text."""
import json
import logging
import time
import uuid
import requests


def duration(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}m {seconds:02}s"


def stream_chat(session, url, payload, config, progress):
    request_id = uuid.uuid4().hex[:10]
    started = time.monotonic()
    idle_timeout = int(config.get("stream_idle_timeout", 600))
    maximum = int(config.get("inference_max_seconds", 7200))
    if idle_timeout <= 0 or maximum <= 0:
        raise ValueError("AI time limits must be positive.")
    logging.info("AI request %s started: model=%s output_budget=%s idle_timeout=%ss",
                 request_id, payload["model"], payload["options"]["num_predict"], idle_timeout)
    progress("Preparing the report; waiting for the first AI output")
    content, output_bytes, last_notice = [], 0, None
    try:
        with session.post(url, json=payload | {"stream": True}, stream=True,
                          timeout=(5, idle_timeout), allow_redirects=False) as response:
            if not 200 <= response.status_code < 300:
                try:
                    detail = str(response.json().get("error", "No engine error message"))[:800]
                except (ValueError, AttributeError):
                    detail = "No JSON engine error message"
                logging.error("AI request %s: HTTP %s; engine error: %s", request_id, response.status_code, detail)
                response.raise_for_status()
                raise ValueError("The local AI endpoint returned an unexpected redirect.")
            response.encoding = "utf-8"
            for line in response.iter_lines(chunk_size=128, decode_unicode=True):
                elapsed = time.monotonic() - started
                if elapsed >= maximum:
                    raise requests.Timeout("Local AI exceeded the configured per-call runtime limit.")
                if not line:
                    continue
                event = json.loads(line)
                if not isinstance(event, dict):
                    raise ValueError("Local AI returned an invalid stream event.")
                if event.get("error"):
                    logging.error("AI request %s: engine error in stream: %s", request_id, str(event["error"])[:800])
                    raise ValueError("Local AI reported an error during generation. See the host log.")
                message = event.get("message", {})
                if not isinstance(message, dict):
                    raise ValueError("Local AI returned an invalid stream message.")
                piece = message.get("content", "")
                thinking = message.get("thinking", "")
                if not isinstance(piece, str) or not isinstance(thinking, str):
                    raise ValueError("Local AI returned invalid output text.")
                if piece:
                    output_bytes += len(piece.encode("utf-8"))
                    if output_bytes > 2_000_000:
                        raise ValueError("Local AI response exceeded the output-size limit.")
                    content.append(piece)
                if piece or thinking:
                    # Only signal progress when real output arrived. Do not save or
                    # display internal reasoning, partial findings, or invented percentages.
                    if last_notice is None or elapsed - last_notice >= 15:
                        progress(f"AI output is arriving; {duration(elapsed)} elapsed in this pass")
                        last_notice = elapsed
                if event.get("done") is True:
                    progress(f"AI response received after {duration(elapsed)}; checking its evidence")
                    logging.info("AI request %s finished: elapsed=%.1fs done_reason=%s generated_tokens=%s generation_ns=%s",
                                 request_id, elapsed, event.get("done_reason"), event.get("eval_count"), event.get("eval_duration"))
                    return event | {"message": {"content": "".join(content)}}
            raise ValueError("Local AI stream ended before completion; partial output was not accepted.")
    except (requests.RequestException, ValueError) as exc:
        logging.error("AI request %s did not complete after %.1fs: %s: %s",
                      request_id, time.monotonic() - started, type(exc).__name__, str(exc)[:500])
        raise
