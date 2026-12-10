#!/usr/bin/env python3
"""Build an isolated V3.2 bench bundle from a pinned prebuilt Git revision.
Does not install, start services, modify the running tree, or flash a device.
The output is a Git source/prebuilt archive for research, not an install image.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

BASE = "71c2e073101f2d6b172cb0f905bf42894df0ff51"
TARGET = "d5a020aa17d04e04ee3eedcb0215a82a5f0aef35"

def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    repo = a.repo.resolve(strict=True)
    out = a.output.resolve()
    if repo == Path("/data/openpilot").resolve() or Path("/data/openpilot").resolve() in repo.parents:
        p.error("use the isolated staging clone")
    if out.exists() or Path(str(out)+".sha256").exists():
        p.error("output already exists")
    git(repo, "merge-base", "--is-ancestor", BASE, TARGET)
    changes = git(repo, "diff", "--name-status", BASE, TARGET).decode().splitlines()
    if not changes or any(not line.startswith("A\ttools/v32_shadow/") for line in changes):
        raise SystemExit("STOP: unexpected change to original firmware tree")
    git(repo, "cat-file", "-e", TARGET+":prebuilt")
    files = git(repo, "ls-tree", "-r", "--name-only", TARGET, "tools/v32_shadow").decode().splitlines()
    scripts = [f for f in files if f.endswith(".py")]
    for f in scripts:
        compile(git(repo, "show", TARGET+":"+f), f, "exec")
    required = {"tools/v32_shadow/runtime_observer.py", "tools/v32_shadow/replay_report.py", "tools/v32_shadow/shadow.py", "tools/v32_shadow/google_routes_check.py"}
    if not required.issubset(scripts):
        raise SystemExit("STOP: required V3.2 research modules missing")
    print("SOURCE REVISION:", TARGET, flush=True)
    print("PYTHON SYNTAX PASS:", len(scripts), flush=True)
    fd, temp = tempfile.mkstemp(prefix=".v32-build-", dir=out.parent)
    os.close(fd)
    try:
        subprocess.run(["git", "-C", str(repo), "archive", "--format=tar.gz", "--output="+temp, TARGET], check=True)
        with tarfile.open(temp, "r:gz") as t:
            members = set(t.getnames())
            if "prebuilt" not in members or not set(scripts).issubset(members):
                raise RuntimeError("archive missing required members")
        with open(temp,"rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        os.link(temp, out)
        with Path(str(out)+".sha256").open("x") as f:
            f.write(digest+"  "+out.name+"\n")
        print("BENCH PACKAGE COMPLETE:", out)
        print("SHA256:", digest)
        print("NOT A FLASH IMAGE; isolated bench observer only; no automatic onroad integration")
    finally:
        os.unlink(temp)

if __name__ == "__main__":
    main()
