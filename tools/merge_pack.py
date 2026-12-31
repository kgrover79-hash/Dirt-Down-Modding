"""Lays another maker's changes to our pack onto a newer build of it:  python tools/merge_pack.py <the pack they changed> <theirs> <our new build>

`our new build` is changed in place. Every text file they changed is merged three ways by git merge-file; a clash stops the run. A script
over TIGHT bytes afterwards loses its comment lines, since the game takes 65536 a script.
"""
import os, subprocess, sys, filecmp
base, theirs, ours = sys.argv[1:]
TIGHT, SKIP = 63000, ("mod.toml", "workshop.toml")
clash = 0
for fn in sorted(set(os.listdir(theirs)) | set(os.listdir(base))):
    b, t, o = (os.path.join(d, fn) for d in (base, theirs, ours))
    if fn in SKIP: continue
    if not os.path.exists(b) or not os.path.exists(t):
        print("ONLY IN ONE:", fn, "base" if os.path.exists(b) else "theirs"); clash += 1; continue
    if filecmp.cmp(b, t, False): continue
    assert fn.endswith((".toml", ".luau")), "a changed file that is not text: " + fn
    n = subprocess.run(["git", "merge-file", "-L", "ours", "-L", "base", "-L", "theirs", o, b, t]).returncode
    print("%-34s %s" % (fn, "merged" if n == 0 else "%d CLASHES" % n)); clash += n
for fn in sorted(os.listdir(ours)):
    p = os.path.join(ours, fn)
    if fn.endswith(".luau") and os.path.getsize(p) > TIGHT:
        was, s = os.path.getsize(p), open(p, encoding="utf-8", newline="").read()
        s = "\n".join(l for l in s.split("\n") if not l.lstrip().startswith("--") or l.startswith("--!"))
        assert "[[" not in s and "`" not in s, fn + " may hold a long string"
        open(p, "w", encoding="utf-8", newline="").write(s)
        print("%-34s %d -> %d bytes without its comment lines" % (fn, was, len(s.encode())))
sys.exit(1 if clash else 0)
