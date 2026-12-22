"""Self-check for request hardening (no engines needed). Run: python test_server.py"""
import sys, os, re, http.client, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, server, uvicorn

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
    assert req("POST", "/generate", Origin="https://evil.example")==403
    assert req("POST", "/generate", Origin=f"http://127.0.0.1:{port}")==422  # own page gets through (missing form field)
    assert req("GET", "/", Host="evil.example")==400            # DNS rebinding
    print("server self-check OK")

def test_examples():  # the choosers show one picture or clip per word; slug() is the one of craft.js
    slug=lambda s: re.sub("[^a-z0-9]+", "-", s.lower()).strip("-"); folder=Path(__file__).parent.parent/"frontend"/"examples"
    for kind, words, end in (("shots",config.SHOTS,"webp"), ("angles",config.ANGLES,"webp"), ("lenses",config.LENSES,"webp"), ("lights",config.LIGHTS,"webp"),
                             ("looks",config.LOOKS,"webp"), ("cameras",config.MOTION_EN,"mp4"), ("transitions",config.TRANSITIONS,"mp4")):
        lost=[w for w in words if not (folder/kind/f"{slug(w)}.{end}").is_file()]
        assert not lost, f"no example for {kind}: {lost}"
    print("examples self-check OK")

if __name__ == "__main__":
    test_hardening()
    test_examples()
