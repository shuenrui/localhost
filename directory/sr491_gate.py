#!/usr/bin/env python3
"""SR-491 publish gate, local: serve site/ on an ephemeral port and run the repo's own browser verifier.
Same shape as check.sh, but with the system python (no /tmp/pwenv on this box)."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os, subprocess, sys, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
handler = partial(SimpleHTTPRequestHandler, directory=ROOT / "site")
srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
thread = threading.Thread(target=srv.serve_forever, daemon=True)
thread.start()
port = srv.server_address[1]
print(f"serving site/ on 127.0.0.1:{port}", flush=True)
try:
    rc = subprocess.run([sys.executable, "verify_browser.py", f"http://127.0.0.1:{port}/"],
                        cwd=ROOT, timeout=int(os.environ.get("GATE_S", "420"))).returncode
finally:
    srv.shutdown(); srv.server_close()
print("GATE-RC", rc)
sys.exit(rc)
