"""Stand-alone worker process: `python -m backend.worker`. Run several against the same (Postgres) database for horizontal scale.
Set FLOWPILOT_SINGLE_PROCESS=0 on the API process so it does not force-recover runs owned by these workers."""
import logging
import os
import signal
import threading

from backend.db.migrate import upgrade_head
from backend.execution.worker import Worker
from backend.observability import setup_logging, setup_tracing


def main():
    logging.basicConfig(level=logging.INFO)
    from backend import config
    config.check_lab_mode_safe()
    setup_logging()
    upgrade_head()
    from backend.db.session import engine
    setup_tracing("flowpilot-worker", engine=engine())
    port = int(os.environ.get("FLOWPILOT_METRICS_PORT", "9100"))
    if port:  # Prometheus scrape target for run counters / active-run gauge
        from prometheus_client import start_http_server
        from backend.observability import REGISTRY
        start_http_server(port, registry=REGISTRY)
    w = Worker(concurrency=int(os.environ.get("FLOWPILOT_WORKER_CONCURRENCY", "4")))
    w.start()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    stop.wait()
    w.shutdown()


if __name__ == "__main__":
    main()
