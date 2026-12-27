"""Concrete Paver: Pave off finishes the slab (the plow stops cutting, the concrete goes on until the hole is full), the host's
script eases off when its game stutters, and the driver is told when no concrete goes down.
Runs after paver_cruise.py. usage: paver_finish.py <mod folder>..."""
import sys
class F:
    def __init__(s, p):
        s.p = p; s.t = open(p, encoding='utf-8', newline='').read(); s.crlf = '\r\n' in s.t; s.t = s.t.replace('\r\n', '\n')
    def one(s, a, b):
        assert s.t.count(a) == 1, (s.p, s.t.count(a), a[:100]); s.t = s.t.replace(a, b)
    def save(s): open(s.p, 'w', encoding='utf-8', newline='').write(s.t.replace('\n', '\r\n') if s.crlf else s.t)

def toml(d):
    f = F(d + '/concrete_paver.toml')
    f.one('[[value]]\nname = "drive_ask" ', '''[[value]]
name = "kit_work"      # 0 not paving, 1 finishing (no more cutting, the hole behind the plow is filled), 2 paving

[[value]]
name = "drive_ask" ''')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('laps = {}, lapLogged = 0 }\n', '''laps = {}, lapLogged = 0,
    work = machine.value("kit_work"), fin = nil :: number?, ended = false, wasOn = false, bare = 0, none = false }
''')
    o('-- Cruise: full ahead in the range picked (X)', '''-- Pave off while the slab is going down: the plow (2.3 m ahead of the pan's trailing edge) stops cutting there, and the
-- concrete goes on until the pan has passed that place, so no hole is left. Returns whether concrete is still wanted.
local FINISH_M = 2.7
function kit.finish(dt: number, paveOn: boolean, transport: boolean, estop: boolean, lift: number): boolean
    kit.ended = false
    if paveOn or estop then
        kit.fin = nil
    elseif kit.wasOn and pour.on and pour.dist > 0.05 and not kit.none and not transport and lift < 0.25 then
        kit.fin = 0
        machine.toast(if kit.cruise then "Finishing: filling the hole, then cruise stops"
            else string.format("Finishing: drive on %.1f m to fill the hole", FINISH_M))
        log("finishing: no more cutting")
    end
    kit.wasOn = paveOn
    if kit.fin ~= nil then
        kit.fin += machine.forward_speed() * dt
        if transport or lift >= 0.25 then
            machine.toast("Mould up: the end of the cut is left open")
            log(string.format("finishing broken off, %.2f m of %.1f done", kit.fin, FINISH_M))
            kit.fin = nil
        elseif kit.fin >= FINISH_M then
            kit.fin = nil
            kit.ended = true
            log("finished: the hole is filled")
        end
    end
    kit.work:set(if paveOn and not transport then 2 elseif kit.fin ~= nil then 1 else 0)
    return paveOn or kit.fin ~= nil
end

-- Is there concrete behind the pan? After 3 m of paving and 1.5 m with none, the host's game is not laying any.
function kit.check(paving: boolean, metres: number)
    if not paving then return end
    local found = false
    for k = -1, 1 do
        if kit.slabAt(if kit.widen then -kit.side * (2 + k) else k * 1.5, LAY_Z - 1.2) then found = true break end
    end
    if found then
        kit.bare, kit.none = 0, false
    elseif pour.dist > 3 then
        kit.bare += metres
        if kit.bare > 1.5 then
            kit.none = true
            warnEvery("bare", 10, "No concrete going down: stop and order a new paver")
        end
    end
end

-- Cruise: full ahead in the range picked (X)''')
    o('function kit.travel(dt: number, paveOn: boolean, estop: boolean)', 'function kit.travel(dt: number, paveOn: boolean, laying: boolean, estop: boolean)')
    o('elseif paveOn and range == 3 then stop = "range 3 is too fast to pave"\n', '''elseif laying and range == 3 then stop = "range 3 is too fast to pave"
    elseif kit.ended then stop = "slab finished"
    elseif kit.none then stop = "no concrete going down"
''')
    o('''    kit.widen = sw.widen
    local rise''', '''    kit.widen = sw.widen
    local laying = kit.finish(dt, paveOn, transport, estop, lift)      -- paving, or finishing the slab's end
    local rise''')
    o('kit.travel(dt, paveOn, estop)', 'kit.travel(dt, paveOn, laying, estop)')
    o('and not estop and (paveOn or (rise', 'and not estop and (laying or (rise')
    o('local paving = paveOn and not transport', 'local paving = laying and not transport')
    o('if paving and kit.widen and kit.side == 0 then', 'if paving and paveOn and kit.widen and kit.side == 0 then')
    o('if paveOn and not wasPaving then\n', 'if laying and not wasPaving then\n        kit.bare, kit.none = 0, false\n')
    o('elseif not paveOn and wasPaving then\n', 'elseif not laying and wasPaving then\n        kit.none = false\n')
    o('    wasPaving = paveOn\n', '    wasPaving = laying\n    if hasTerrain then kit.check(paving, speed * dt) end\n')
    o('local bits = (paveOn and 1 or 0)', 'local bits = (laying and 1 or 0)')
    f.save()

def render(d):
    f = F(d + '/concrete_paver_render.luau'); o = f.one
    o('''        was = {}, wasOld = {}, wasN = 0 }
    local modeValue''', '''        was = {}, wasOld = {}, wasN = 0, work = machine.value("kit_work"), cutTo = nil, gap = nil }
    local modeValue''')
    o('''        local widen = kit.mode == 2
        local seam = nil
''', '''        local widen = kit.mode == 2
        local finish = rear and kit.fin     -- finishing: only what the plow has cut is filled
        local seam = nil
''')
    o('if widen and rear and not block[k] then\n', 'if (widen or finish) and rear and not block[k] then\n')
    o('                mark = markAt(x, z)\n', '                mark = markAt(x, z)\n                if finish and not widen and mark == true then mark = 1 end\n')
    o('''        local st, sb = dialBits("status"), dialBits("switch_b")
        local paveOn = st % 2 == 1
        local transport = math.floor(st / 4) % 2 == 1
        local estop = math.floor(sb / 2) % 2 == 1
        local grooves''', '''        local sb = dialBits("switch_b")
        local work_ = kit.work:get()          -- the driver's: 0 not paving (or transport, e-stop), 1 finishing, 2 paving
        local paveOn = work_ > 1.5
        kit.fin = not paveOn and work_ > 0.5
        local grooves''')
    o('local paving = paveOn and not transport and not estop and machine.running()', 'local paving = (paveOn or kit.fin) and machine.running()')
    o('        if moved or changed then kit.clear() end\n', '''        if moved or changed then kit.clear() kit.cutTo, kit.gap = nil, nil end
        -- cutting again after a stop: first the ground the plow passed over meanwhile
        if wasPaveOn and not paveOn then
            kit.cutTo = kit.s + CUT_Z
        elseif paveOn and not wasPaveOn and kit.cutTo ~= nil then
            local gone = kit.s + CUT_Z - kit.cutTo
            kit.gap = if gone > 0.05 and gone < 3 then CUT_Z - gone else nil
        end
''')
    o('        if paveOn then pcall(calibrate) end ', '        if paveOn or kit.fin then pcall(calibrate) end ')
    o('            if not marked then           -- a groove', '''            if not marked and paveOn and kit.gap ~= nil then
                marked = true
                sample(kit.gap, false)
                kit.gap += 0.2
                if kit.gap >= CUT_Z then kit.gap = nil end
            end
            if not marked then           -- a groove''')
    o('                local f, line = hull:forward()', '                if kit.fin then rearTurn = true end\n                local f, line = hull:forward()')
    # easing off
    o('function render(dt)\n    roleWait', '''-- The game stops a script whose calls take over 150 ms in a second, and a stuttering game makes them slow. After a frame
-- much longer than usual this one rests: a quarter second or 10 cm of road at most, then half a second's work at least.
local ease = { usual = 1 / 60, rest = 0, work = 1, n = 0, said = 0 }
function ease.resting(dt: number): boolean
    local slow = dt > 0.026 and dt > ease.usual * 1.6
    ease.usual += (math.min(dt, 0.1) - ease.usual) * 0.02
    ease.said += dt
    if ease.rest > 0 then
        ease.rest -= math.max(dt, dt * math.abs(machine.speed()) * 2.5)
        if ease.rest > 0 then return true end
        ease.work = 0
        return false
    end
    ease.work += dt
    if not slow or ease.work < 0.5 then return false end
    ease.rest = 0.25
    ease.n += 1
    if ease.said > 30 and tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        ease.said = 0
        pcall(loader.log, string.format("concrete_paver: slow frame (%.0f ms), resting; %d so far", dt * 1000, ease.n))
    end
    return true
end

function render(dt)
    if ease.resting(dt) then
        t += dt
        return
    end
    roleWait''')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: toml(d); step(d); render(d)
