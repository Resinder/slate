"""Slate Studio — its own updates: which version this is, what has come to GitHub since, and getting it. A copy made with git is updated with git, an
unpacked ZIP file by putting the new files in the place of the old ones. data/ and backend/outputs/ are not in either, so they stay as they are."""
import filecmp, os, re, shutil, subprocess, sys, urllib.error
import models as M, setup
from config import *

# shortcut: everybody gets main, which only takes what passed the tests; use releases when there are versions to choose from
SOURCE="https://github.com/Resinder/slate-studio"; NEWS="https://api.github.com/repos/Resinder/slate-studio/compare/"; HOME=HERE.parent

def git(*args):
    try: r=subprocess.run(["git",*args],cwd=HOME,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=600,env={**os.environ,"GIT_TERMINAL_PROMPT":"0"})
    except (OSError,subprocess.TimeoutExpired) as e: raise M.Problem(f"Git could not be used: {e}")
    if r.returncode: raise M.Problem("Git says: "+r.stderr.strip()[-300:])
    return r.stdout.strip()
def version():
    """(commit, "git" or "zip"), or two empty strings when this copy does not know. GitHub writes the commit into version.txt of its ZIP files (.gitattributes)."""
    try:
        if (HOME/".git").exists(): return git("rev-parse","HEAD"),"git"
        return re.match(r"[0-9a-f]{40}",(HOME/"backend/version.txt").read_text())[0],"zip"
    except (M.Problem,OSError,TypeError): return "",""

OWN="This copy has changes of its own, so Slate Studio does not update it. Do it yourself with git."
IMAGE="This Slate Studio came as a container image, which does not change itself. Build or get the new image, then start the container again: docs/docker.md says how."
def news():
    """What this version is, and the titles of what came after it, the newest first. note: why it cannot be updated from here."""
    v,how=version(); out={"date":"","new":[],"note":"","source":SOURCE}
    if not v: return {**out,"note":IMAGE if os.environ.get("SLATE_IMAGE") else "This copy does not know which version it is. Get the newest one from GitHub and move your folders data and backend/outputs into it."}
    try: c,_=M.fetch_json(NEWS+v+"...main")
    except urllib.error.HTTPError as e:
        if e.code==404: return {**out,"note":OWN}
        raise M.Problem(f"GitHub did not say whether there is a new version ({e.code}). Try again in an hour.")
    said=[x["commit"]["message"].strip().splitlines() for x in reversed(c["commits"])]
    out["date"]=c["base_commit"]["commit"]["committer"]["date"]; out["new"]=[m[-1] for m in said if m[0].startswith("Merge pull request")] or [m[0] for m in said]
    if c["status"] not in ("ahead","identical") or c["status"]=="ahead" and how=="git" and (git("rev-parse","--abbrev-ref","HEAD")!="main" or git("status","--porcelain","--untracked-files=no")): out["note"]=OWN
    if os.environ.get("SLATE_IMAGE") and out["new"]: out["note"]=IMAGE
    return out

def packages(wanted):
    """Install what the new version needs before anything changes: without it Slate would not start again."""
    if wanted.split()==(HOME/"requirements.txt").read_text(encoding="utf-8").split(): return
    r=subprocess.run([sys.executable,"-I","-m","pip","install","--no-warn-script-location",*(x for x in map(str.strip,wanted.splitlines()) if x and x[0] not in "#-")],capture_output=True,text=True,errors="replace")
    if r.returncode: print("update:",r.stderr[-900:]); raise M.Problem("The packages that the new version needs could not be installed. Slate Studio has not changed. Check your internet connection and try again.")

def get(step=lambda s:None):
    """Bring this copy to the newest version. When something goes wrong, it stays what it was. Slate has to start again afterwards."""
    if os.environ.get("SLATE_IMAGE"): raise M.Problem(IMAGE)
    how=version()[1]; step("Getting the new version")
    if how=="git": git("fetch",SOURCE+".git","main"); packages(git("show","FETCH_HEAD:requirements.txt")); git("merge","--ff-only","FETCH_HEAD"); return
    if how!="zip": raise M.Problem("This copy does not know which version it is.")
    DATA.mkdir(exist_ok=True); part=DATA/"update.zip"; new=DATA/"update.new"; old=DATA/"update.before"
    try:
        with M.ask(SOURCE+"/archive/refs/heads/main.zip") as r, open(part,"wb") as f: shutil.copyfileobj(r,f)
    except OSError as e: raise M.Problem(f"The new version could not be downloaded, and nothing has changed: {e}")
    setup.unpack(part,new); root=next((d for d in new.iterdir() if (d/"backend/server.py").is_file()),None)
    if not root: setup.damaged(part,new)
    packages((root/"requirements.txt").read_text(encoding="utf-8")); step("Putting the new files in place")
    files=[f.relative_to(root) for f in root.rglob("*") if f.is_file()]; files=[f for f in files if not ((HOME/f).is_file() and filecmp.cmp(root/f,HOME/f,False))]
    files.sort(key=lambda f: f.name=="version.txt"); shutil.rmtree(old,ignore_errors=True); done=[]  # the version last: until then it is the old one
    try:
        for f in files:
            if (HOME/f).is_file(): (old/f).parent.mkdir(parents=True,exist_ok=True); shutil.copy2(HOME/f,old/f)
            (HOME/f).parent.mkdir(parents=True,exist_ok=True); os.replace(root/f,HOME/f); done.append(f)
    except OSError as e:
        for f in done:
            if (old/f).is_file(): shutil.copy2(old/f,HOME/f)
            else: (HOME/f).unlink()
        raise M.Problem(f"A file could not be replaced, so everything is as it was: {e}")
    part.unlink(); shutil.rmtree(new,ignore_errors=True)  # update.before keeps the files that were replaced, until the next update
