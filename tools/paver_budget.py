"""Slab laying within the game's render budget (2000 a call): python tools/paver_budget.py <concrete_paver_render.luau> ...
Made for concrete_paver v23 / concrete_paver_fuel v14. Edits each file in place; every place must be found exactly once."""
import re, sys


def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:80])
    return t.replace(a, b)


def between(t, a, z, new):
    assert t.count(a) == 1 and t.count(z) == 1, (t.count(a), t.count(z), a[:60])
    i, j = t.index(a), t.index(z)
    assert i < j
    return t[:i] + new + t[j:]


SAMPLE = '''    -- Queues the cells under one line across the kit at lz; the slab's top there is the pan's height (or the lock's),
    -- shaped by the crown (it falls away each side) and the edge lip (it stands up along both edges).
    -- The game allows a render 2000 loops, calls and 64-byte steps of memory, so the frame and the tunes are read once a
    -- line and a cell already done costs no call. The done cells are kept by blocks of 8 x 8: one big table would
    -- spend the whole budget each time it doubled.
    local function sample(lz: number, rear: boolean)
        local c = tune.cell
        local half = tune.slab_width / 2
        local step = math.min(0.2, c * 0.8)
        local wide = 2 * half - 2 * step
        local n = math.max(1, math.ceil(wide / step))
        local ly = panY()
        local x0, y0, z0 = toWorld(-half + step, ly, lz)
        local x1, y1, z1 = toWorld(half - step, ly, lz)
        local crown = tuneOr("crown", 0) / 100
        local lip, lipFrom = 0, half
        if rear then
            lip = tuneOr("edge_lip", 0)
            lipFrom = half - tuneOr("lip_width", 0.30)
        end
        local lower = if rear then 0 else tune.slab_thickness
        local done = if rear then rearDone else frontDone
        for i = 0, n do
            local s = i / n
            local ix, iz = (x0 + (x1 - x0) * s) // c, (z0 + (z1 - z0) * s) // c
            local bk = (ix // 8) * 1000003 + iz // 8
            local block = done[bk]
            if block == nil then
                block = {}
                done[bk] = block
            end
            local k = (ix % 8) * 8 + iz % 8 + 1
            if not block[k] then
                block[k] = true
                doneCount += 1
                local lx = -half + step + wide * s
                if lx < 0 then lx = -lx end
                local top = y0 + (y1 - y0) * s - lx * crown - lower
                if lip > 0.001 and lx >= lipFrom then top += lip end
                local cell = { (ix + 0.5) * c, (iz + 0.5) * c, top }
                if rear then
                    rearTail += 1
                    rearQ[rearTail] = cell
                else
                    frontTail += 1
                    frontQ[frontTail] = cell
                end
            end
        end
    end

'''

MEASURE = '''    -- 1.5 s after a sampled cell was filled (its neighbours filled too), how far did the ground rise per metre asked?
    -- The samples stand in the order they were filled: one a frame, the oldest.
    local function measure()
        local c = samples[1]
        if c == nil or clock - c.at < 90 then return end
        table.remove(samples, 1)
        local h = terrain.height(c.x, c.z)
        if h == nil then return end
        local rose = (h - c.h0) / c.ask
        if rose > 0.2 and rose < 5 then
            gain = math.clamp(gain * 0.85 + rose * 0.15, 0.3, 4)
        end
        if tune.log >= 0.5 then
            local name = materialAt(c.x, h - 0.04, c.z)
            log(string.format("check at (%.2f, %.2f): top %.3f, ground %.3f (%+.3f), %s; rose %.2f of asked, gain now %.2f",
                c.x, c.z, c.top, h, h - c.top, tostring(name), rose, gain))
        end
    end


'''


def patch(t):
    t = once(t, "    local frontHead, rearHead, jointHead = 1, 1, 1\n",
             "    local frontHead, rearHead, jointHead = 1, 1, 1\n"
             "    local frontTail, rearTail, jointTail = 0, 0, 0      -- the last entry: # cannot be trusted once the head is taken\n"
             "    local rearTurn = false                              -- the two lines take turns, one a frame\n")
    t = between(t, "    local function cellOf(", "    local function materialAt(", "")
    t = between(t, "    -- The slab's top at lx across the machine, from the top", "    local function resolve(): boolean\n", "")
    t = between(t, "    -- Queues the cells under one line across the kit at lz;", "    -- Marks a groove across the slab", SAMPLE)
    t = between(t, "    -- 1.5 s after a sampled cell was filled", "    local function isHost(): boolean\n", MEASURE)
    # the grooves: the crown read once
    t = once(t, "        local pts = {}\n        if alongZ then\n",
             '        local crown = tuneOr("crown", 0) / 100\n        local pts = {}\n        if alongZ then\n')
    a = "shapeTop(lx, top, false), 0 })"
    assert t.count(a) == 2
    t = t.replace(a, "top - (if lx < 0 then -lx else lx) * crown, 0 })")
    t = once(t, "                for _, p in line.pts do table.insert(jointQ, p) end\n",
             "                for _, p in line.pts do\n                    jointTail += 1\n                    jointQ[jointTail] = p\n                end\n")
    for q in ("front", "rear", "joint"):
        t = once(t, "while budget >= 1 and %sHead <= #%sQ do" % (q, q), "while budget >= 1 and %sHead <= %sTail do" % (q, q))
        t = once(t, "if %sHead > #%sQ then %sQ, %sHead = {}, 1 end" % (q, q, q, q),
                 "if %sHead > %sTail then %sQ, %sHead, %sTail = {}, 1, 0 end" % (q, q, q, q, q))
    t = once(t, "(#frontQ >= frontHead or #rearQ >= rearHead or #jointQ >= jointHead)",
             "(frontTail >= frontHead or rearTail >= rearHead or jointTail >= jointHead)")
    t = once(t, "#frontQ - frontHead + 1, #rearQ - rearHead + 1, #jointQ - jointHead + 1",
             "frontTail - frontHead + 1, rearTail - rearHead + 1, jointTail - jointHead + 1")
    t = once(t, "            paveDist += speed * dt\n", "            paveDist += speed * dt\n            local marked = false\n")
    t = once(t, "                    markJoint()\n", "                    markJoint()\n                    marked = true\n")
    t = once(t, "            sample(CUT_Z, false)\n            sample(LAY_Z, true)\n",
             "            if not marked then           -- a groove's row has its frame to itself\n"
             "                if rearTurn then sample(LAY_Z, true) else sample(CUT_Z, false) end\n"
             "                rearTurn = not rearTurn\n            end\n")
    t = once(t, "budgetLeft = math.min(budgetLeft + tune.max_edits * dt * 60, tune.max_edits * 4)",
             "budgetLeft = math.min(budgetLeft + tune.max_edits * dt * 60, tune.max_edits * 4, 40)   -- 40 edits a frame at most")
    t = once(t, "if doneCount > 60000 then", "if doneCount > 30000 then       -- some 120 m of road")
    # the normal paver only (the fuel one has it since v11): a toast is for step scripts, it could stop this one
    t = t.replace("            pcall(machine.toast, text)\n            note(text)\n", "            note(text)\n")
    if "local roleSaid = \"\"\n" in t:
        t = once(t, "local roleSaid = \"\"\n", "local roleSaid = \"\"\nlocal roleWait = 0\n")
        t = once(t, "    sayRole()\n", "    roleWait -= dt\n    if roleWait <= 0 then roleWait = 1 sayRole() end\n")
    assert not re.search(r"shapeTop|cellOf|#(front|rear|joint)Q", t)
    return t


if __name__ == "__main__":
    for f in sys.argv[1:]:
        with open(f, encoding="utf-8", newline="") as h:
            t = h.read()
        t = patch(t)
        with open(f, "w", encoding="utf-8", newline="") as h:
            h.write(t)
        print("patched", f)
