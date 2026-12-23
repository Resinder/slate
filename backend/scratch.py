"""For the self-checks: a folder that is gone when the check ends, passed or failed."""
import atexit, shutil, tempfile
from pathlib import Path

def folder():
    d=Path(tempfile.mkdtemp(prefix="slate_test_")); atexit.register(shutil.rmtree,d,ignore_errors=True); return d
