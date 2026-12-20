"""Run one edge service for the demo and stop it cleanly when a stop file appears.

Usage (from edge/): .venv/Scripts/python ../scripts/edge_runner.py <stop file> --config config/cam01.yaml
Windows cannot send Ctrl+C to a hidden process, so demo_stop.ps1 creates the stop file instead;
the edge then packages and uploads every waiting violation before it exits (app.main shutdown).
"""
import signal
import sys
import threading
import time
from pathlib import Path


def watch(stop_file: Path) -> None:
    while not stop_file.exists():
        time.sleep(1)
    print("edge_runner: stop file found, shutting down", flush=True)
    signal.raise_signal(signal.SIGINT)


if __name__ == "__main__":  # the OCR child process imports this file again
    sys.path.insert(0, str(Path.cwd()))
    from app.main import main

    threading.Thread(target=watch, args=(Path(sys.argv[1]),), daemon=True).start()
    raise SystemExit(main(sys.argv[2:]))
