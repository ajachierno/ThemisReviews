"""Serve docs/ on a free local port for audit.py and functest.py.

Each run gets its own server, so a server left over from another run (or from the
ToolboxTop10 docs) can never answer in place of this site's pages.
"""
import contextlib
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


@contextlib.contextmanager
def serve():
    """Yield the base URL (ending in /) of a fresh http.server over docs/."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(DOCS)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "index.html", timeout=1).read(64)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError(f"local docs server on port {port} did not start")
        yield base
    finally:
        srv.terminate()
        try:
            srv.wait(5)
        except subprocess.TimeoutExpired:
            srv.kill()
