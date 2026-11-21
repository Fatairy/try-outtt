"""Start backend (FastAPI, port 8000) and frontend (Vite, port 5173) with one command.

    uv run python scripts/dev.py

Works on Windows, macOS and Linux without make. Ctrl+C stops both processes.
The backend is started with `python -m uvicorn` (same server as `uvicorn app.main:app`) because
some Windows setups block the generated uvicorn.exe launcher.
"""

import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
HEALTH_URL = f"http://127.0.0.1:{BACKEND_PORT}/api/health"
APP_URL = f"http://127.0.0.1:{FRONTEND_PORT}"


def resolve(executable: str) -> str:
    path = shutil.which(executable)
    if path is None:
        sys.exit(f"'{executable}' wurde nicht gefunden. Bitte installieren (siehe README.md).")
    return path


def start(command: list[str]) -> subprocess.Popen:
    options: dict = {"cwd": ROOT}
    if os.name == "nt":
        # Own process group: Ctrl+C is handled here, and the whole tree is stopped explicitly.
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    return subprocess.Popen(command, **options)


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)


def wait_for_backend(backend: subprocess.Popen, timeout: float = 60.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if backend.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    return False


def main() -> int:
    if not (ROOT / "frontend" / "node_modules").is_dir():
        print("Frontend-Abhängigkeiten fehlen. Bitte zuerst 'npm --prefix frontend install' ausführen.")
        return 1
    uv = resolve("uv")
    npm = resolve("npm")

    backend = start(
        [
            uv,
            "run",
            "python",
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            "backend",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ]
    )
    frontend = start([npm, "--prefix", "frontend", "run", "dev"])
    processes = {"Backend": backend, "Frontend": frontend}
    exit_code = 0
    try:
        if wait_for_backend(backend):
            print(f"\nBackend läuft:  {HEALTH_URL}")
            print(f"Oberfläche:     {APP_URL}  (Strg+C beendet beides)\n", flush=True)
        else:
            print("Das Backend ist nicht gestartet. Siehe Meldungen oben.")
            return 1
        while True:
            for name, process in processes.items():
                code = process.poll()
                if code is not None:
                    print(f"{name} wurde beendet (Code {code}).")
                    exit_code = code or 1
                    return exit_code
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nBeende Backend und Frontend ...")
        return 0
    finally:
        for process in processes.values():
            stop(process)


if __name__ == "__main__":
    sys.exit(main())
