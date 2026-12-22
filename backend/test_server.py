"""Self-check for request hardening (no engines needed). Run: python test_server.py"""
import sys, os, http.client, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server, uvicorn

def test_hardening(port=7862):
    server.OUTDIR=Path(tempfile.mkdtemp())/"out"; server.OUTDIR.mkdir()
    (server.OUTDIR/"ok.txt").write_text("x"); (server.OUTDIR.parent/"secret.txt").write_text("x")
    threading.Thread(target=lambda: uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="error"), daemon=True).start()
    def req(method, path, **headers):
        c=http.client.HTTPConnection("127.0.0.1", port, timeout=10); c.request(method, path, headers=headers); return c.getresponse().status
    for _ in range(50):
        try: req("GET", "/"); break
        except OSError: time.sleep(0.2)
    assert req("GET", "/outputs/ok.txt")==200
    assert req("GET", "/outputs/..%5Csecret.txt")==404          # traversal
    assert req("POST", "/film/resume", Origin="https://evil.example")==403
    assert req("POST", "/film/resume", Origin=f"http://127.0.0.1:{port}")==422  # own page gets through (missing form field)
    assert req("GET", "/", Host="evil.example")==400            # DNS rebinding
    print("server self-check OK")

if __name__ == "__main__":
    test_hardening()
