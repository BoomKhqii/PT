"""Start PT from Visual Studio or with python launch.py."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PYTHON = os.environ.get("PT_PYTHON") or sys.executable
ADDRESS = ("127.0.0.1", 8000)


def backend_ready():
    # FastAPI's reloader can bind the port before the app has finished loading.
    # Check PT's API without sending a message or using an extraction attempt.
    connection = HTTPConnection(*ADDRESS, timeout=1)
    try:
        connection.request("GET", "/openapi.json")
        response = connection.getresponse()
        if response.status != 200:
            return False
        schema = json.load(response)
        fields = schema["components"]["schemas"]["ChatRequest"]["properties"]
        return "post" in schema["paths"]["/chat"] and "extraction_attempt" in fields
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return False
    finally:
        connection.close()


def wait_for_backend(server, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"FastAPI exited before startup (code {server.returncode}). "
                               "Check the server output above.")
        if backend_ready():
            return
        time.sleep(0.5)
    raise RuntimeError(f"PT did not respond within {timeout} seconds. Check the server output above.")


def stop_server(server):
    if server.poll() is not None:
        return
    print("Stopping PT server...", flush=True)
    # Signal the entire dev group, including the reloader's worker.
    try:
        if os.name == "nt":
            server.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            os.killpg(server.pid, signal.SIGINT)
        server.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        if server.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"], check=True)
            else:
                os.killpg(server.pid, signal.SIGKILL)
            server.wait(timeout=5)


def main():
    # Never attach the desktop to a different service or stop a manually run server.
    with socket.socket() as probe:
        try:
            probe.bind(ADDRESS)
        except OSError as error:
            raise RuntimeError("Port 8000 is unavailable. Close any existing PT server "
                               "before running launch.py.") from error

    print(f"Starting PT server with {PYTHON}...", flush=True)
    server = subprocess.Popen(
        [PYTHON, "-X", "utf8", "-m", "fastapi", "dev", "server.py"],
        cwd=ROOT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        start_new_session=os.name != "nt",
    )
    try:
        wait_for_backend(server)
        print("PT server ready. Opening desktop...", flush=True)
        return subprocess.run([PYTHON, "apps/desktop/main.py"], cwd=ROOT).returncode
    finally:
        stop_server(server)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"PT launcher: {error}")
