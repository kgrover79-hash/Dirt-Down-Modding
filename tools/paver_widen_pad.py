"""Concrete paver: widening an existing pad (v42 to v43).

  python tools/paver_widen_pad.py <mod folder>          (changes it in place)

- Widen with the whole pan on old slab: it said "Widening" and poured nothing. It now says so and how far to steer to have
  the pan 2 m over the slab's edge, counts nothing as poured and lets cruise go.
- The mould goes 0.25 m lower (-0.60): the grade was often a few centimetres out of its reach.
  Its four barrels are as much longer, and its eight guide posts have sleeves under the frame.
- Widening, the slab's height comes from the old slab, not the pan: no more "out of the mould's reach" there.
- The new width is measured all the time, for the concrete's volume."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import mesh_io

STEP = [
    ("local LIFT_MIN = -0.35 ", "local LIFT_MIN = -0.60 "),
    ("""        found, h = edge(side)
    end
    if not found then
        kit.side = 0
        return
    end
""", """        found, h = edge(side)
    end
    -- v43: all of it on old slab: there is nothing to widen here. A patch crossed while paving is let pass for 4 s
    local all = found
    if all then
        for k = -3, 3 do
            if not kit.slabAt(k * 1.13, 1.0) then all = false break end
        end
    end
    kit.fullFor = if all then (kit.fullFor or 0) + 0.2 else 0
    if all and (kit.full or kit.fullFor > (if kit.side ~= 0 and kit.wasOn then 4 else 0.5)) then
        kit.side = 0
        kit.fullTurn = if kit.fullTurn == 1 then -1 else 1
        local ends = kit.fullEnds or {}
        kit.fullEnds = ends
        local s, off = kit.fullTurn, false
        for k = 0, 20 do
            if not kit.slabAt(s * (3.9 + k * 0.5), 1.0) then
                ends[s], off = k * 0.5 + 5.3, true
                break
            end
        end
        if not off then ends[s] = 99 end
        local l, r = ends[1] or 99, ends[-1] or 99
        kit.full = if ends[1] == nil or ends[-1] == nil then "Pan all on old slab"
            elseif math.min(l, r) > 90 then "Pan all on old slab: drive to its edge to widen"
            else string.format("Pan all on old slab: steer %s %.1f m to widen", if l <= r then "left" else "right", math.min(l, r))
        if machine.occupied() and ends[1] ~= nil and ends[-1] ~= nil then warnEvery("full", 12, kit.full) end
        return
    end
    if not all then kit.full, kit.fullEnds = nil, nil end
    if not found then
        kit.side = 0
        return
    end
"""),
    ("""    kit.err = h - y
    if side ~= kit.side then
        kit.side = side
        local old = 0.8
        while old < 7 do
            if not kit.slabAt(side * (3.6 - old), 1.0) then break end
            old += 0.4
        end
        kit.new = math.max(0, 7.3 - old)
""", """    kit.err = h - y
    local old = 0.8
    while old < 7 do
        if not kit.slabAt(side * (3.6 - old), 1.0) then break end
        old += 0.4
    end
    kit.new = math.max(0, 7.3 - old)
    if side ~= kit.side and not all then
        kit.side = side
"""),
    ("then kit.findSlab(dt) else kit.side = 0 end", "then kit.findSlab(dt) else kit.side, kit.full, kit.fullEnds, kit.fullFor = 0, nil, nil, 0 end"),
    ("""elseif kit.lost > 0.6 then stop = "no old slab under the pan" end""",
     """elseif kit.lost > 0.6 then stop = if kit.full then "pan all on old slab" else "no old slab under the pan" end"""),
    ("""            local text = "Old slab's edge here"
""", """            local text = kit.full or "Old slab's edge here"
"""),
    ("""        if want < LIFT_MIN - 0.02 or want > PAVE_LIFT then
            warnEvery("reach", 8, string.format("%s out of the mould's reach (%+.2f m)", if kit.widen then "Old slab" else "Grade", rise))
""", """        if not kit.widen and (want < LIFT_MIN - 0.02 or want > PAVE_LIFT) then      -- widening, the slab is level with the old one anyway
            warnEvery("reach", 8, string.format("Grade out of the mould's reach (%+.2f m)", rise))
"""),
    ("""        warnEvery("noslab", 6, "Widen: no old slab under either side, not pouring")
""", """        if not kit.full then warnEvery("noslab", 6, "Widen: no old slab under either side, not pouring") end
"""),
]
RENDER = [
    ("""(machine.joint("mould_lift") + 0.35) / 0.90""", """(machine.joint("mould_lift") + 0.60) / 1.15"""),
]


def edit(f, pairs):
    s = open(f, encoding="utf-8").read()
    for a, b in pairs:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
    assert len(s.encode()) < 65536, len(s.encode())
    open(f, "w", encoding="utf-8", newline="\n").write(s)


VERT = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
BARRELS = [(x, z) for x in (-1.195, 1.195) for z in (0.05, 0.70)]


def hang(f):
    """The barrels 0.25 m longer; round each guide post a sleeve from the frame down, a box a little wider than the post."""
    m = mesh_io.read_mesh(f)
    names = [p[0] for p in m["parts"]]
    at = {n: np.array(m["parts"][names.index(n)][2], "<f4") for n in ("frame", "mould")}
    frame, posts, moved = names.index("frame"), [], 0
    for x in (-3.0, -1.0, 1.0, 3.0):
        posts += [(x, 0.30, 0.08, 0.10), (x, 1.65, 0.05, 0.05)]
    for i, (part, slot, area) in enumerate(m["prims"]):
        if part != frame:
            continue
        a = np.frombuffer(m["verts"][i], dtype=VERT).copy()
        w = a["p"] + at["frame"]
        for x, z in BARRELS:
            k = (np.hypot(w[:, 0] - x, w[:, 2] - z) < 0.13) & (w[:, 1] < -0.30) & (w[:, 1] > -0.45)
            a["p"][k, 1] -= DEEPER
            moved += int(k.sum())
        m["verts"][i] = a.tobytes()
    assert moved, "no barrels"
    i = next(i for i, (part, slot, area) in enumerate(m["prims"]) if part == frame and slot == 4)
    a = np.frombuffer(m["verts"][i], dtype=VERT)
    idx, v = list(m["idx"][i]), [a]
    n, colour = len(a), (60, 62, 66, 255)
    for x, z, hx, hz in posts:
        lo = np.array([x - hx - 0.025, -0.33, z - hz - 0.025]) - at["frame"]
        hi = np.array([x + hx + 0.025, 0.02, z + hz + 0.025]) - at["frame"]
        for ax in range(3):
            for side in (0, 1):
                b, c = (ax + 1) % 3, (ax + 2) % 3
                q = np.zeros(4, dtype=VERT)
                for j, (s, t) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
                    p = [0, 0, 0]
                    p[ax], p[b], p[c] = (lo, hi)[side][ax], (lo, hi)[s][b], (lo, hi)[t][c]
                    q["p"][j] = p
                q["n"][:, ax] = 1 if side else -1
                q["c"] = colour
                v.append(q)
                idx += [n + j for j in ((0, 1, 2, 0, 2, 3) if side else (0, 2, 1, 0, 3, 2))]
                n += 4
    m["verts"][i], m["idx"][i] = np.concatenate(v).tobytes(), idx
    assert n < 65536
    mesh_io.write_mesh(f, m)
    return moved


DEEPER = 0.25


def main(d):
    edit(os.path.join(d, "concrete_paver_step.luau"), STEP)
    edit(os.path.join(d, "concrete_paver_render.luau"), RENDER)
    edit(os.path.join(d, "concrete_paver.toml"), [
        ("axis = [0.0, 1.0, 0.0]\nmin = -0.35\nmax = 0.55\n", "axis = [0.0, 1.0, 0.0]\nmin = -0.60          # v43: was -0.35\nmax = 0.55\n"),
        ("down to -0.35 it paves", "at -0.29 (and down to -0.60) it paves")])
    print("barrel corners moved:", hang(os.path.join(d, "concrete_paver.mesh")))
    f = os.path.join(d, "mod.toml")
    s = re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 1), open(f, encoding="utf-8").read(), count=1)
    open(f, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    main(sys.argv[1])
