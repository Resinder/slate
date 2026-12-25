"""Slate Studio — keeps the computer from falling asleep by itself while something is made or fetched. The screen may go dark,
and who closes the lid or chooses Sleep still gets it."""
import contextlib, ctypes, os, shutil, subprocess, sys

def keeper(why):
    """The program that holds macOS or Linux awake for as long as it runs. It ends with Slate, also after a crash. None: there is none."""
    if sys.platform=="darwin": return ["caffeinate","-i","-w",str(os.getpid())]
    wait=["tail",f"--pid={os.getpid()}","-f","/dev/null"]
    if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP","") and shutil.which("gnome-session-inhibit"): return ["gnome-session-inhibit","--inhibit","suspend","--reason",why,*wait]
    if shutil.which("systemd-inhibit"): return ["systemd-inhibit","--what=idle:sleep","--who=Slate Studio",f"--why={why}",*wait]

@contextlib.contextmanager
def awake(why):
    """Hold this around the work, in the thread that does it: Windows keeps the wish with the thread. Never fails: without it the work goes on all the same."""
    if os.name=="nt":
        wish=ctypes.windll.kernel32.SetThreadExecutionState; wish(ctypes.c_uint32(0x80000001))  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        try: yield
        finally: wish(ctypes.c_uint32(0x80000000))
        return
    p=None
    with contextlib.suppress(OSError):
        if command:=keeper(why): p=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try: yield
    finally:
        if p: p.terminate(); p.wait()
