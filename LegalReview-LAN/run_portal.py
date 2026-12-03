import logging
import socket
import sys
from logging.handlers import RotatingFileHandler
from waitress import serve
from portal.config import ROOT, load_config
from portal.storage import HostLock
from portal.server import create_app


def main():
    config = load_config()
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(),
        RotatingFileHandler(logs / "portal.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")],
        format="%(asctime)s %(levelname)s %(message)s")
    lock = HostLock(config["storage_dir"])
    lock.acquire()
    try:
        # Fail early before resetting job state if another service owns the port.
        with socket.socket() as probe:
            probe.bind(("0.0.0.0", config["port"]))
        app = create_app(config)
        print(f"\nLegal Review LAN: http://localhost:{config['port']}\nReports: {config['storage_dir']}\nKeep this window open. Ctrl+C stops the portal.\n", flush=True)
        serve(app, host="0.0.0.0", port=config["port"], threads=6, max_request_body_size=30*1024*1024,
              channel_timeout=90, connection_limit=40, expose_tracebacks=False)
    finally:
        lock.release()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Portal stopped. Pending reviews can be retried after restart.")
    except Exception as exc:
        print(f"Cannot start portal: {exc}", file=sys.stderr)
        sys.exit(1)
