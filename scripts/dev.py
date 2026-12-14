#!/usr/bin/env python3

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
VENV_PYTHON = ROOT / "venv" / "bin" / "python"
PANDORA_DATA = ROOT / ".pandora-postgres"


def loopback_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def ensure_port_free(port: int, label: str) -> None:
    if loopback_port_open(port):
        raise SystemExit(f"{label} port {port} is already in use. Stop the existing process and rerun `npm run dev`.")


def start_local_pandora_database() -> None:
    version_file = PANDORA_DATA / "PG_VERSION"
    if loopback_port_open(55432) or not version_file.is_file():
        return
    pg_ctl = shutil.which("pg_ctl")
    major = version_file.read_text().strip()
    if pg_ctl is None:
        print(f"[pandora] Install PostgreSQL {major} and put pg_ctl on PATH for database rewrites.", flush=True)
        return
    try:
        version = subprocess.run([pg_ctl, "--version"], capture_output=True, text=True, check=True, timeout=3)
        version_number = version.stdout.partition(") ")[2].partition(" ")[0].strip()
        if version_number.split(".")[0] != major:
            print(f"[pandora] This cluster needs PostgreSQL {major}. Check the pg_ctl on PATH.", flush=True)
            return
        log_file = PANDORA_DATA / "postgres.log"
        subprocess.run(
            [pg_ctl, "-D", str(PANDORA_DATA), "-l", str(log_file),
             "-o", "-p 55432 -h 127.0.0.1", "-w", "-t", "8", "start"],
            check=True, capture_output=True, timeout=10,
        )
        print("[pandora] PostgreSQL started on 127.0.0.1:55432.", flush=True)
    except (OSError, subprocess.SubprocessError):
        print("[pandora] PostgreSQL could not start. See .pandora-postgres/postgres.log. Pandora can still translate circuits.", flush=True)


def pump_output(stream, prefix: str) -> None:
    try:
        for line in iter(stream.readline, ""):
            sys.stdout.write(f"[{prefix}] {line}")
    finally:
        stream.close()


def terminate_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


def main() -> int:
    if not VENV_PYTHON.exists():
        raise SystemExit("Create the Python environment with `python3.11 -m venv venv`.")
    if shutil.which("npm") is None:
        raise SystemExit("npm is not available on PATH.")

    ensure_port_free(8000, "Backend")
    ensure_port_free(4173, "Frontend")
    start_local_pandora_database()

    backend = subprocess.Popen(
        [
            str(VENV_PYTHON),
            "-m",
            "uvicorn",
            "backend.api.app:app",
            "--reload",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=ROOT,
        env={**os.environ, "QDK_PYTHON_TELEMETRY": "none"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    frontend = subprocess.Popen(
        [
            "npm",
            "run",
            "dev",
            "--",
            "--host",
            "127.0.0.1",
            "--port",
            "4173",
            "--strictPort",
        ],
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    threads = [
        threading.Thread(target=pump_output, args=(backend.stdout, "backend"), daemon=True),
        threading.Thread(target=pump_output, args=(frontend.stdout, "frontend"), daemon=True),
    ]
    for thread in threads:
        thread.start()

    processes = [backend, frontend]

    def shutdown(*_args) -> None:
        for process in processes:
            terminate_process(process)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    while True:
        for process, name in ((backend, "Backend"), (frontend, "Frontend")):
            code = process.poll()
            if code is not None:
                other = frontend if process is backend else backend
                terminate_process(other)
                return code if code != 0 else 1
        try:
            backend.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            continue


if __name__ == "__main__":
    raise SystemExit(main())
