"""Concrete Paver: less work a frame in the render script (the host's game stopped it: over 150 ms in a second).
usage: paver_light.py <mod folder>..."""
import sys
def patch(p):
    p += '/concrete_paver_render.luau'
    t = open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t
    def one(a, b):
        nonlocal t
        assert t.count(a) == 1, (t.count(a), a[:90])
        t = t.replace(a, b)
    # 1. a part is turned only when it has somewhere else to go
    one('local function show(list, on: boolean)\n    for _, p in list do p:turn(if on then 0 else 180) end\nend\n',
'''-- A part stays as it was turned until it is turned again, so it is turned only when it has somewhere else to go. The
-- game stops a render script that takes 150 ms in a second, and turning 220 parts every frame was most of this one's.
local put, show
do
    local at = {}
    put = function(p, a: number)
        a = math.round(a * 10) / 10
        if at[p] ~= a then
            at[p] = a
            p:turn(a)
        end
    end
    show = function(list, on: boolean)
        if at[list] == on then return end
        at[list] = on
        for _, p in list do put(p, if on then 0 else 180) end
    end
end
''')
    one('''    for k = 1, BAR_N do
        list[k]:turn(if share >= (k - 0.5) / BAR_N then 0 else 180)
    end
''', '''    local lit = math.floor(share * BAR_N + 0.5)
    if list.lit == lit then return end
    list.lit = lit
    for k = 1, BAR_N do put(list[k], if k <= lit then 0 else 180) end
''')
    one('    dials[name]:turn(-270 * math.clamp(s, 0, 1.02))\n', '    put(dials[name], -270 * math.clamp(s, 0, 1.02))\n')
    one('        pod.part:turn(cur[i])\n', '        put(pod.part, cur[i])\n')
    # the belts and the cart's wheels: every frame at travel speed, every other one at paving speed, never at a stand
    one('''    travel[1] += l * dt
    travel[2] += r * dt
    local share = {''', '''    travel[1] += l * dt
    travel[2] += r * dt
    small.n += 1
    small.dt += dt
    local pace = math.max(math.abs(l), math.abs(r))
    if pace > 0.001 and (pace > 1 or small.n % 2 == 0) then
    local share = {''')
    one('''        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end
''', '''        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end
    local roll = math.deg((travel[1] + travel[2]) / 2 / 0.26) % 360
    cartWheels[1]:turn(roll)
    cartWheels[2]:turn(roll)
    end

    -- 2. all the small things after this, every third frame
    if small.n % 3 ~= 0 then return end
    dt, small.dt = small.dt, 0
''')
    one('''    local roll = math.deg((travel[1] + travel[2]) / 2 / 0.26) % 360
    cartWheels[1]:turn(roll)
    cartWheels[2]:turn(roll)
    local want =''', '    local want =')
    one('local travel = { 0, 0 }\n', 'local travel = { 0, 0 }\nlocal small = { n = 0, dt = 0 }      -- the frames, and the time since the small things were last moved\n')
    for a, b in [
        ('            p:turn(if swBeacon and d < 3 then 0 else 180)', '            put(p, if swBeacon and d < 3 then 0 else 180)'),
        ('        p:turn(if states[i] then 14 else -14)\n        rockerLeds[i]:turn(if states[i] then 0 else 180)', '        put(p, if states[i] then 14 else -14)\n        put(rockerLeds[i], if states[i] then 0 else 180)'),
        ('    keyTurn:turn(if running then -45 else 0)', '    put(keyTurn, if running then -45 else 0)'),
        ('    estopLed:turn(if estop and blinkFast then 0 else 180)', '    put(estopLed, if estop and blinkFast then 0 else 180)'),
        ('    for i, p in warnLeds do p:turn(if warnOn[i] then 0 else 180) end', '    for i, p in warnLeds do put(p, if warnOn[i] then 0 else 180) end'),
        ('    lineLeds[1]:turn(if stringOn and off > tol then 0 else 180)', '    put(lineLeds[1], if stringOn and off > tol then 0 else 180)'),
        ('    lineLeds[2]:turn(if stringOn and math.abs(off) <= tol then 0 else 180)', '    put(lineLeds[2], if stringOn and math.abs(off) <= tol then 0 else 180)'),
        ('    lineLeds[3]:turn(if stringOn and off < -tol then 0 else 180)', '    put(lineLeds[3], if stringOn and off < -tol then 0 else 180)'),
        ('        w:turn(a)\n', '        put(w, a)\n'),
        ('        p:turn(if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)', '        put(p, if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)'),
        ('    tamper:turn(if paving then', '    put(tamper, if paving then'),
        ('    tines:turn((1 - tineDown)', '    put(tines, (1 - tineDown)'),
        ('    rainCap:turn(capOpen +', '    put(rainCap, capOpen +'),
        ('        lamps[n]:turn(lampOn[n] and 0 or 180)', '        put(lamps[n], lampOn[n] and 0 or 180)')]:
        one(a, b)
    if 'tabFuel:turn(' in t:
        one('    tabFuel:turn(-270 * shown)', '    put(tabFuel, -270 * shown)')
        one('    tabFuelLamp:turn(if', '    put(tabFuelLamp, if')
    # 3. fewer ground edits in one frame, and a line looked over only once the machine has moved on a little
    one('tune.max_edits * 4, 40)   -- 40 edits a frame at most', 'EDITS_A_FRAME)')
    one('    local budgetLeft = 0\n', '''    local budgetLeft = 0
    local EDITS_A_FRAME = 12                            -- at most: some 3 m/s of road, and no backlog in one frame
    local lines = { front = { x = 0, z = 0, fx = 0, fz = 0 }, rear = { x = 0, z = 0, fx = 0, fz = 0 } }
''')
    one('                if rearTurn then sample(LAY_Z, true) else sample(CUT_Z, false) end\n', '''                -- 5 cm on since this line's last look, or as much at its ends by turning
                local f, line = hull:forward(), if rearTurn then lines.rear else lines.front
                if math.abs(at.x - line.x) + math.abs(at.z - line.z) + 5 * (math.abs(f.x - line.fx) + math.abs(f.z - line.fz)) >= 0.05 then
                    line.x, line.z, line.fx, line.fz = at.x, at.z, f.x, f.z
                    if rearTurn then sample(LAY_Z, true) else sample(CUT_Z, false) end
                end
''')
    one("        pcall(calibrate)        -- every frame, as the step script did: the site's height under the frame\n",
        "        if paveOn then pcall(calibrate) end     -- every frame it paves: the site's height under the frame\n")
    one('            frontDone, rearDone, doneCount = {}, {}, 0\n            samples = {}\n',
        '            frontDone, rearDone, frontOld, rearOld, doneCount = {}, {}, {}, {}, 0\n            samples = {}\n            lines.front.x, lines.rear.x = 1e9, 1e9\n')
    # 4. the done cells are forgotten by halves, so never those under the machine (a bad row every 130 m)
    one('    local frontDone, rearDone, doneCount = {}, {}, 0\n',
        '    local frontDone, rearDone, doneCount = {}, {}, 0\n    local frontOld, rearOld = {}, {}                    -- the stretch before: see the end of groundWork\n')
    one('        local done = if rear then rearDone else frontDone\n',
        '        local done = if rear then rearDone else frontDone\n        local old = if rear then rearOld else frontOld\n')
    one('            if not block[k] then\n', '            local before = old[bk]\n            if not block[k] and not (before ~= nil and before[k]) then\n')
    one('''        if doneCount > 30000 then       -- some 120 m of road
            frontDone, rearDone, doneCount = {}, {}, 0
''', '''        if doneCount > 12000 then       -- some 50 m of road: only the stretch before this one is forgotten
            frontOld, rearOld = frontDone, rearDone
            frontDone, rearDone, doneCount = {}, {}, 0
''')
    open(p, 'w', encoding='utf-8', newline='\n').write(t)
for m in sys.argv[1:]: patch(m)
