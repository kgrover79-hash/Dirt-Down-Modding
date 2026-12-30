"""All nine fuel mods from one master: python tools/fuel_build.py <new out folder> [mod id ...]

    fuel/master_step.luau, master_render.luau, master_cab.luau, master_tune.toml, master_controls.toml   the fuel system, once
    fuel/machines.toml                                                                                   what differs by machine
Each mod is its normal mod with the master added; every one is then checked (dt_check, Luau's 200 locals, names left over).

One mod with all of them in it: python tools/fuel_build.py --pack <new out folder>     (fuel/pack.toml)
    The items keep their ids, so a player's key bindings stay; so the pack and the separate mods cannot be on together.

Oreo's next change: python tools/fuel_build.py --import <his bigdig_planer folder>
    finds what changed in his planer's fuel code since the copy in fuel/oreo and makes the same changes in the master.
    A change whose place it cannot find once and only once stops it with nothing written.
"""
import difflib, glob, os, re, shutil, subprocess, sys, tomllib
from concurrent.futures import ThreadPoolExecutor

import game_limits

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUEL = os.path.join(ROOT, "fuel")
RULE = "-- " + "=" * 70
WORK = "    local function work(): number return machine.load() end\n"
BRAKE = '        lock:set(math.max(if locked then 1 else drag, machine.lever("brake")))\n'
NO_BRAKE = "        lock:set(if locked then 1 else drag)\n"
DASH = "        fuel = math.clamp(tank:get() / tune.tank_l, 0.08, 1)      -- the dash's own fuel needle reads it\n"


def rd(*p):
    with open(os.path.join(*p), encoding="utf-8") as h:
        return h.read().replace("\r\n", "\n")


def wr(t, *p):
    with open(os.path.join(*p), "w", encoding="utf-8", newline="\n") as h:
        h.write(t)


def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:90])
    return t.replace(a, b)


def fill(fn, marks):
    t = re.sub(r"@([A-Z_]+)@", lambda g: marks[g.group(1)], rd(FUEL, fn))
    assert not re.search(r"@[A-Z_]+@", t), fn
    return t


def tune_rows(m):
    t = rd(FUEL, "master_tune.toml").replace("@PART_LOWER@", m["part"].lower())
    for k, v in m["tune"].items():
        def row(g):
            top = 1000 * m.get("unit", 1) if k == "tank_l" else max(float(g.group(3)), v)
            assert v <= top, (k, v, top)
            return "%s%s%s%s" % (g.group(1), v, g.group(2), top if k == "tank_l" else g.group(3) if v <= float(g.group(3)) else v)
        t, n = re.subn(r"^(%s = \{ value = )[\d.]+(, min = [\d.]+, max = )([\d.]+)" % k, row, t, flags=re.M)
        assert n == 1, k
    return t


def build(mid, m, root):
    base, out = os.path.join(ROOT, *m["base"].split("/")), os.path.join(root, mid)
    shutil.copytree(base, out, ignore=shutil.ignore_patterns("*.jpg", "workshop.toml"))
    for w in glob.glob(os.path.join(FUEL, "*.wav")):
        shutil.copy2(w, out)
    marks = dict(UNIT=str(m.get("unit", 1)), LABEL=m["label"], SHORT=m["label"].replace("Big Dig ", "") if m["power"] else m["label"],
                 PART=m["part"], BODY=m["body"], KEY=m["key"], RAMS=", ".join('"%s"' % r for r in m["rams"]),
                 POWER=str(m["power"]).lower(), PUMP_LOAD="machine.pump_load()" if m.get("pump", True) else "0", DASH=DASH if m.get("dash") else "")
    lock = (BRAKE if m["brake"] else NO_BRAKE) + m.get("empty", "")
    step = fill("master_step.luau", dict(marks, WORK=m.get("work", WORK) + m.get("locals", ""), LOCK=lock))
    if "keep_fuel" in m:                                 # its item id: sent back, it keeps its fuel (fuel/keep_fuel.luau)
        step = once(step, "\n    local start_before = start\n", fill("keep_fuel.luau", dict(ITEM=m["keep_fuel"])) + "\n    local start_before = start\n")
        step = once(step, "            value:set(l :: number)\n        end\n    end\n", "            value:set(l :: number)\n            if how == \"stood\" then back_s = 5 end\n        end\n    end\n")
        step = once(step, "        local fuel, tank = l :: number, tune.tank_l\n", "        keep_fuel(dt)\n        local fuel, tank = l :: number, tune.tank_l\n")
    render = fill("master_render.luau", marks)
    cab = fill("master_cab.luau", dict(marks, WORK=m.get("work", WORK)))
    controls = fill("master_controls.toml", marks)

    items = tomllib.loads(rd(base, "mod.toml"))["item"]
    done = set()
    for it in items:
        fn = it["file"]
        t = rd(out, fn)
        data = tomllib.loads(t)
        if "hooks" in data or "s_pins" in data:          # a bucket: nothing to fuel
            continue
        scripts = data.get("scripts", {})
        for kind, stub in (("render", "function render(dt) end\n"), ("cab", "function cab(dt, fresh) end\n")):
            if kind not in scripts:
                scripts[kind] = "fuel_%s.luau" % kind
                wr("-- The fuel system only: this machine has no %s script of its own.\n%s" % (kind, stub), out, scripts[kind])
                t = once(t, "\n[scripts]\n", '\n[scripts]\n%s = "fuel_%s.luau"\n' % (kind, kind))
        for kind, code in (("step", step), ("render", render), ("cab", cab)):
            sf = scripts[kind]
            if sf in done:
                continue
            done.add(sf)
            s = rd(out, sf).rstrip("\n") + "\n"
            for a, b in m.get("replace", []) if kind == "step" else []:
                s = once(s, a, b)
            if kind == "cab" and m.get("dash"):
                assert re.search(r"^local fuel\b", s, re.M), sf
            if kind == "step" and "step_before" in m:
                at = s.index("\n" + RULE + "\n-- " + m["step_before"])
                s = s[:at].rstrip("\n") + "\n" + code + s[at:]
            else:
                s += code
            if len(s.encode()) > 65000:                  # the game reads 65536 bytes of a script: its comment lines stay out
                s = re.sub(r"^[ \t]*--(?![!\[])[^\n]*\n", "", s, flags=re.M)
            if len(s.encode()) > 65000:                  # then the ones behind code too, on lines with nothing in quotes
                s = re.sub(r"^([^\n\"'`]*?\S)[ \t]+--(?!\[)[^\n]*$", r"\1", s, flags=re.M)
            wr(s, out, sf)
        assert "refuel" not in [c.get("name") for c in data.get("control", [])], fn
        assert not [c for c in data.get("control", []) if m["key"] in (c.get("key"), c.get("key_up"), c.get("key_down"))], (fn, m["key"])
        t = t.rstrip("\n") + "\n"
        if "tune" in data:
            t = once(t, "\n[tune]\n", "\n[tune]\n" + tune_rows(m) + "# ---- the machine's own ----\n")
        else:
            t += "\n[tune]\n" + tune_rows(m)
        t += controls
        if m["brake"]:
            key = "ask" if '\nask = "brake.value"' in t else "brake"          # a [[brake]] row, or a drive's key
            t = once(t, '\n%s = "brake.value"' % key, '\n' + key + ' = "fuel_lock.value"       # the Brake control, or an empty tank\'s or a failed turbo\'s (step script)')
        t = once(t, 'name = "%s"\n' % data["name"], 'name = "%s%s"\n' % (data["name"], m.get("item_suffix", " (fuel)")))
        wr(t, out, fn)
    rows = "\n".join('[[item]]\nid = "%s_fuel"\nfile = "%s"\n' % (i["id"], i["file"]) for i in items)
    for i in items:
        pic = os.path.join(FUEL, "pictures", i["id"] + "_fuel.jpg")
        if os.path.exists(pic):
            shutil.copy2(pic, out)
    for k in ("name", "author"):
        assert len(m[k].encode()) <= 64, "%s: %s is over the game's 64 bytes" % (mid, k)
    wr('format = 2\nid = "%s"\nname = "%s"\nauthor = "%s"\nversion = %d\n\n%s' % (mid, m["name"], m["author"], m["version"], rows), out, "mod.toml")


# ---- checks -------------------------------------------------------------------------------------------------------------

def peak_locals(s):
    """The most locals live at once in the main chunk, and in the fuel's own functions (Luau allows 200 in each)."""
    from luau_locals import peak
    parts = [s] + [g.group(1) for g in re.finditer(r"^function rgc\w+\(\)[^\n]*\n(.*?)^end$", s, re.S | re.M)]
    return max(peak(p)[0][0] for p in parts)


def names(out):
    """Every setting, value, ram, body, lever and voice a script asks for by name must be in the item file that runs it."""
    bad = []
    for f in sorted(glob.glob(os.path.join(out, "*.toml"))):
        d = tomllib.loads(rd(f))
        if "tune" not in d or "scripts" not in d:
            continue
        have = {"tune": set(d["tune"])}
        for call, table in (("value", "value"), ("ram", "ram"), ("body", "body"), ("lever", "control"), ("voice", "loop_voice")):
            have[call] = {r["name"] for r in d.get(table, [])}
        have["lever"] |= set(re.findall(r'^(\w+) = "\w+"', rd(f), re.M))
        have["voice"] |= {r["name"] for k, v in d.items() if (k.endswith("_voice") or k == "klonk") and isinstance(v, list) for r in v if "name" in r}
        for sf in set(d["scripts"].values()):
            s = re.sub(r"--[^\n]*", "", rd(out, sf))
            at = s.find("function rgc")                 # the fuel system's part: the machine's own is as it was
            s = s[at:]
            used = [("tune", n) for n in re.findall(r"\btune\.(\w+)\b(?! or)", s)] + re.findall(r'machine\.(value|ram|body|lever|voice)\("(\w+)"\)', s)
            for lst in re.findall(r"for _, n in \{ ([^}]*) \} do table.insert\(rams", s):
                used += [("ram", n) for n in re.findall(r'"(\w+)"', lst)]
            bad += ["%s: %s asks for %s '%s', which is not there" % (os.path.basename(f), sf, k, n) for k, n in sorted(set(used)) if n not in have[k]]
    return bad


def check(mid, out):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "reference", "modloader_sdk_417", "tools", "dt_check.py"), out],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    # the 4.1.7 checker is behind the game in one thing: an engine on a [[motor]] may have a revs signal (the kit's drum roller)
    behind = "an engine on a [[motor]] has no revs"
    lines = [x for x in (r.stdout + r.stderr).splitlines() if "made for game build" not in x]
    if any(behind in x for x in lines):
        lines = [x for x in lines if behind not in x]
        r.returncode = int(any("error" in x for x in lines))
    lost = names(out) + game_limits.faults(out)     # what the game refuses and dt_check lets by
    return mid, r.returncode or len(lost), lines + lost


# ---- the pack ------------------------------------------------------------------------------------------------------------

def pack(root):
    import filecmp, tempfile
    p, machines = tomllib.loads(rd(FUEL, "pack.toml")), tomllib.loads(rd(FUEL, "machines.toml"))
    out = os.path.join(root, p["id"])
    os.makedirs(out)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for mid in p["mods"] + p.get("ready", []):
            if mid in machines:
                build(mid, machines[mid], tmp)
                src = os.path.join(tmp, mid)
            else:
                name = os.path.basename(mid)
                src = shutil.copytree(os.path.join(ROOT, mid), os.path.join(tmp, name))
                files = [i["file"] for i in tomllib.loads(rd(src, "mod.toml"))["item"]]
                for fn in os.listdir(src):              # a sound of its own under a name the pack has already
                    b = os.path.join(out, fn)
                    if os.path.exists(b) and not filecmp.cmp(os.path.join(src, fn), b, False):
                        assert fn.endswith(".wav"), "two different files named " + fn
                        assert sum(rd(src, f).count('"%s"' % fn) for f in files), fn + " is asked for by no item"
                        os.rename(os.path.join(src, fn), os.path.join(src, name + "_" + fn))
                        for f in files:
                            wr(rd(src, f).replace('"%s"' % fn, '"%s_%s"' % (name, fn)), src, f)
            items = tomllib.loads(rd(src, "mod.toml"))["item"]
            rows += items
            for fn in ("fuel_cab.luau", "fuel_render.luau"):        # the added scripts have one name in every mod
                if os.path.exists(os.path.join(src, fn)):
                    os.rename(os.path.join(src, fn), os.path.join(src, mid + fn[4:]))
                    for i in items:
                        wr(rd(src, i["file"]).replace('"%s"' % fn, '"%s"' % (mid + fn[4:])), src, i["file"])
            for fn in os.listdir(src):
                a, b = os.path.join(src, fn), os.path.join(out, fn)
                if fn in ("mod.toml", "workshop.toml"):
                    continue
                assert not os.path.exists(b) or filecmp.cmp(a, b, False), "two different files named " + fn
                shutil.copy2(a, b)
    ids = [i["id"] for i in rows]
    size = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) / 2 ** 20
    assert len(set(ids)) == len(ids) <= 32 and size < 256, (len(ids), size)
    assert all(len(p[k].encode()) <= 64 for k in ("name", "author"))
    wr('format = 2\nid = "%s"\nname = "%s"\nauthor = "%s"\nversion = %d\n\n%s' % (p["id"], p["name"], p["author"], p["version"],
       "\n".join('[[item]]\nid = "%s"\nfile = "%s"\n' % (i["id"], i["file"]) for i in rows)), out, "mod.toml")
    _, code, lines = check(p["id"], out)
    print("%s v%d: %s, %d items, %d files, %.0f MB" % (p["id"], p["version"], "PROBLEM" if code else "ok", len(ids), len(os.listdir(out)), size))
    print("    " + "\n    ".join(lines))
    sys.exit(1 if code else 0)


# ---- Oreo's next version -------------------------------------------------------------------------------------------------

def blocks(folder):
    t = rd(folder, "bigdig_cold_planer.toml")
    cut = lambda fn, title: (lambda s: s[s.index("\n" + RULE + "\n-- " + title):].rstrip("\n") + "\n")(rd(folder, fn))
    rows = "\n".join(re.search(r"^%s = .*$" % k, t, re.M).group(0) for k in ("heat_stop", "crash_wear", "breakdowns", "break_per_h"))
    a = t.index("# ---- RGC service and wear ----")
    return {"step.luau": cut("bigdig_planer_step.luau", "RGC fuel system"), "render.luau": cut("bigdig_planer_render.luau", "RGC fuel system"),
            "cab.luau": cut("bigdig_planer_cab.luau", "RGC DIAGNOSTICS"),
            "tune.toml": rows + "\n" + t[a:t.index("\n", t.index("\ncan_l = ", a) + 1) + 1],
            "controls.toml": t[t.index("\n# ---- RGC fuel system (rgc_tanks_patch v2): Refuel"):]}


def carry(old, new, text, what):
    """The changes from old to new, made in text, each found by the lines round it, once and only once."""
    a, b, c = old.split("\n"), new.split("\n"), text.split("\n")
    at = n = 0
    for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        hits = []
        for before, after in ((3, 3), (2, 2), (1, 1), (3, 0), (0, 3), (2, 0), (0, 2)):
            lo, hi = max(0, i0 - before), min(len(a), i1 + after)
            hits = [k for k in range(at, len(c) - (hi - lo) + 1) if c[k:k + hi - lo] == a[lo:hi]]
            if len(hits) == 1:
                break
        if len(hits) != 1:
            sys.exit("%s: this change needs a hand, nothing written:\n- %s\n+ %s" % (what, "\n- ".join(a[i0:i1]), "\n+ ".join(b[j0:j1])))
        k = hits[0] + i0 - lo
        c[k:k + i1 - i0] = b[j0:j1]
        at, n = k + j1 - j0, n + 1
    print("%s: %d changes" % (what, n))
    return "\n".join(c)


def take(folder):
    new, made = blocks(folder), {}
    for fn, t in new.items():
        made[fn] = carry(rd(FUEL, "oreo", fn), t, rd(FUEL, "master_" + fn), fn)
    for fn, t in new.items():
        wr(made[fn], FUEL, "master_" + fn)
        wr(t, FUEL, "oreo", fn)


def main():
    if sys.argv[1] == "--import":
        return take(sys.argv[2])
    if sys.argv[1] == "--pack":
        return pack(sys.argv[2])
    root = sys.argv[1]
    machines = tomllib.loads(rd(FUEL, "machines.toml"))
    todo = sys.argv[2:] or list(machines)
    os.makedirs(root)
    for mid in todo:
        build(mid, machines[mid], root)
    bad = 0
    with ThreadPoolExecutor(4) as pool:
        for mid, code, lines in pool.map(lambda i: check(i, os.path.join(root, i)), todo):
            peak = max(peak_locals(rd(f)) for f in glob.glob(os.path.join(root, mid, "*.luau")))
            ok = code == 0 and peak <= 195
            bad += not ok
            print("%-28s v%-3d %s, at most %d locals" % (mid, machines[mid]["version"], "ok" if ok else "PROBLEM", peak))
            if not ok or len(lines) > 1:
                print("    " + "\n    ".join(lines))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
